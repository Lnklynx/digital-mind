"""沙箱应用服务

管理会话级别的沙箱实例，协调容器池和工作区。

工作区存储策略：
- 执行时：使用容器内文件系统（高性能）
- 挂载模式：将工作区挂载到外部存储（实时持久化）
- 同步模式：任务结束时同步到 MinIO（持久化）
- 会话恢复时：从 MinIO 恢复到新容器
"""

from __future__ import annotations
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, TYPE_CHECKING

from sqlalchemy.exc import IntegrityError

from src._infrastructure.database import async_session
from src._shared.utils.logger import get_logger
from src.sandbox.domain import (
    ExecutionContext,
    ExecutionResult,
    ExecutionDomainService,
    ContainerPoolDomainService,
    SandboxMode,
    Sandbox,
    SandboxStatus,
    ResourceLimits,
)
from src.sandbox.infrastructure.persistence import (
    SessionRepository,
    WorkspaceMetadataRepository,
    ContainerUsageRepository,
)

if TYPE_CHECKING:
    from src.sandbox.infrastructure.workspace_sync import WorkspaceSyncService

logger = get_logger(__name__)


class SandboxApplicationService:
    """沙箱应用服务

    职责：
    - 管理会话级别的沙箱实例
    - 协调容器池和工作区
    - 提供会话级别的执行接口
    - 持久化会话元数据

    设计原则：
    - 会话隔离：每个会话独立工作区
    - 按需创建：首次使用时创建沙箱
    - 容器复用：通过全局容器池复用容器
    """

    def __init__(
            self,
            container_pool: ContainerPoolDomainService,
            execution_service: ExecutionDomainService,
            resource_limits: ResourceLimits,
            workspace_sync_service: Optional["WorkspaceSyncService"] = None,
    ):
        self.container_pool = container_pool
        self.execution_service = execution_service
        self.resource_limits = resource_limits
        self.workspace_base_dir = Path("/home/workspace")
        self._workspace_sync = workspace_sync_service

        # 内存中的会话缓存
        self._sessions: Dict[str, Sandbox] = {}
        # 会话创建锁（防止并发创建同一会话）
        self._session_locks: Dict[str, asyncio.Lock] = {}
        self._locks_lock = asyncio.Lock()

    async def get_or_create_session(
            self,
            conversation_id: str,
            user_id: Optional[str] = None,
    ) -> Sandbox:
        """获取或创建沙箱会话

        Args:
            conversation_id: 会话ID
            user_id: 用户ID

        Returns:
            Sandbox: 沙箱会话实例
        """
        # 快速路径：先从缓存中查找（无锁）
        if conversation_id in self._sessions:
            session = self._sessions[conversation_id]
            if not session.is_terminated:
                return session

        # 获取或创建该 conversation_id 的锁
        async with self._locks_lock:
            if conversation_id not in self._session_locks:
                self._session_locks[conversation_id] = asyncio.Lock()
            lock = self._session_locks[conversation_id]

        # 在锁内执行查询和创建
        async with lock:
            # 双重检查：锁内再次检查缓存
            if conversation_id in self._sessions:
                session = self._sessions[conversation_id]
                if not session.is_terminated:
                    return session

            # 从数据库中查找
            async with async_session() as db_session:
                session_repo = SessionRepository(db_session)
                db_record = await session_repo.get_by_conversation_id(conversation_id)

                if db_record and db_record.status != "terminated":
                    # 从数据库记录恢复会话
                    session = Sandbox(
                        conversation_id=db_record.conversation_id,
                        user_id=db_record.user_id,
                        workspace_path=Path(db_record.workspace_path),
                        status=SandboxStatus(db_record.status),
                        execution_count=db_record.execution_count,
                        created_at=db_record.created_at,
                        last_used_at=db_record.last_used_at,
                        workspace_restored=db_record.workspace_restored,
                        last_sync_at=db_record.last_sync_at,
                        sync_version=db_record.sync_version,
                    )
                    self._sessions[conversation_id] = session
                    return session

            # 创建新会话（带异常兜底）
            try:
                return await self._create_session(conversation_id, user_id)
            except IntegrityError:
                # 兜底：唯一约束冲突说明其他请求已创建，重新查询
                logger.warning(
                    "会话创建冲突，重新查询",
                    extra={"conversation_id": conversation_id}
                )
                async with async_session() as db_session:
                    session_repo = SessionRepository(db_session)
                    db_record = await session_repo.get_by_conversation_id(conversation_id)

                    if db_record:
                        session = Sandbox(
                            conversation_id=db_record.conversation_id,
                            user_id=db_record.user_id,
                            workspace_path=Path(db_record.workspace_path),
                            status=SandboxStatus(db_record.status),
                            execution_count=db_record.execution_count,
                            created_at=db_record.created_at,
                            last_used_at=db_record.last_used_at,
                            workspace_restored=db_record.workspace_restored,
                            last_sync_at=db_record.last_sync_at,
                            sync_version=db_record.sync_version,
                        )
                        self._sessions[conversation_id] = session
                        return session

                    # 极端情况：记录被删除，重新创建
                    return await self._create_session(conversation_id, user_id)

    async def _create_session(
            self,
            conversation_id: str,
            user_id: Optional[str] = None,
    ) -> Sandbox:
        """创建新的沙箱会话"""
        # 使用沙箱内的工作区路径（统一使用 /home/workspace）
        workspace_path = self.workspace_base_dir

        # 创建会话实体
        session = Sandbox(
            conversation_id=conversation_id,
            user_id=user_id,
            workspace_path=workspace_path,
            status=SandboxStatus.IDLE,
        )

        # 持久化到数据库
        async with async_session() as db_session:
            session_repo = SessionRepository(db_session)
            workspace_repo = WorkspaceMetadataRepository(db_session)

            await session_repo.create(
                conversation_id=conversation_id,
                user_id=user_id,
                workspace_path=str(workspace_path),
                status="idle",
            )

            await workspace_repo.create(
                conversation_id=conversation_id,
                base_path=str(workspace_path),
            )

        # 缓存会话
        self._sessions[conversation_id] = session
        logger.info(
            "沙箱会话已创建",
            extra={
                "conversation_id": conversation_id,
                "user_id": user_id,
                "workspace_path": str(workspace_path),
            }
        )

        return session

    async def bind_container_to_session(
            self,
            conversation_id: str,
            user_id: Optional[str] = None,
    ) -> bool:
        """任务开始时绑定容器到会话

        在任务执行期间，会话独占一个容器，避免每次命令执行都要 acquire/release。

        Args:
            conversation_id: 会话ID
            user_id: 用户ID

        Returns:
            bool: 是否成功绑定
        """
        session = await self.get_or_create_session(conversation_id, user_id)

        if session.is_terminated:
            logger.warning(
                "无法绑定容器：会话已终止",
                extra={"conversation_id": conversation_id}
            )
            return False

        if session.has_bound_container:
            logger.debug(
                "会话已有绑定的容器",
                extra={"conversation_id": conversation_id}
            )
            return True

        # 获取容器
        container = await self.container_pool.acquire(conversation_id)
        if container is None:
            logger.error(
                "无法获取容器",
                extra={"conversation_id": conversation_id}
            )
            return False

        # 绑定到会话
        session.bind_container(container.container_id, container.sandbox_instance)

        # 设置执行器的沙箱实例
        if container.sandbox_instance is not None:
            executor = self.execution_service.executor
            if hasattr(executor, 'set_sandbox'):
                executor.set_sandbox(container.sandbox_instance)

            # 创建工作目录
            work_dir = str(session.workspace_path)
            try:
                await container.sandbox_instance.commands.run(f'mkdir -p {work_dir}')
                logger.debug(
                    "工作目录已创建",
                    extra={"workspace_path": work_dir}
                )
            except Exception as e:
                logger.warning(
                    "创建工作目录失败",
                    extra={"workspace_path": work_dir, "error": str(e)}
                )

            # 恢复工作区（如果需要）
            if (
                    not session.workspace_restored
                    and self._workspace_sync is not None
            ):
                try:
                    # 优先使用增量下载
                    restored = await self._workspace_sync.download_workspace_incremental(
                        sandbox=container.sandbox_instance,
                        conversation_id=conversation_id,
                        workspace_path=work_dir,
                    )

                    # 如果增量下载失败,尝试全量下载作为备用
                    if not restored:
                        logger.debug("增量下载失败,尝试全量下载")
                        restored = await self._workspace_sync.download_workspace(
                            sandbox=container.sandbox_instance,
                            conversation_id=conversation_id,
                            workspace_path=work_dir,
                        )

                    if restored:
                        logger.info(
                            "工作区已从存储恢复",
                            extra={\"conversation_id\": conversation_id}
                        )
                        # 更新数据库中的恢复状态
                        async with async_session() as db_session:
                            session_repo = SessionRepository(db_session)
                            await session_repo.update_workspace_restored(
                                conversation_id=conversation_id,
                                restored=True,
                            )
                            await db_session.commit()
                        # 更新内存中的状态
                        session.workspace_restored = True
                        session.last_sync_at = datetime.now()
                except Exception as e:
                    logger.warning(
                        "恢复工作区失败",
                        extra={"conversation_id": conversation_id, "error": str(e)}
                    )

        logger.info(
            "容器已绑定到沙箱",
            extra={
                "conversation_id": conversation_id,
                "container_id": container.container_id[:12],
            }
        )
        return True

    async def unbind_container_from_session(
            self,
            conversation_id: str,
    ) -> None:
        """任务结束时解除容器绑定

        同步工作区到 MinIO，释放容器回池。

        Args:
            conversation_id: 会话ID
        """
        session = self._sessions.get(conversation_id)
        if session is None:
            return

        if not session.has_bound_container:
            logger.debug(
                "会话没有绑定的容器",
                extra={"conversation_id": conversation_id}
            )
            return

        # 同步工作区到 MinIO
        if (
                self._workspace_sync is not None
                and session.bound_sandbox is not None
        ):
            try:
                work_dir = str(session.workspace_path)

                # 优先使用增量同步
                success = await self._workspace_sync.sync_workspace_incremental(
                    sandbox=session.bound_sandbox,
                    conversation_id=conversation_id,
                    workspace_path=work_dir,
                )

                # 如果增量同步失败,尝试全量同步作为备用
                if not success:
                    logger.debug("增量同步失败,尝试全量同步")
                    success = await self._workspace_sync.upload_workspace(
                        sandbox=session.bound_sandbox,
                        conversation_id=conversation_id,
                        workspace_path=work_dir,
                    )

                if success:
                    logger.info(
                        "工作区已同步到存储",
                        extra={"conversation_id": conversation_id}
                    )
            except Exception as e:
                logger.warning(
                    "工作区同步失败",
                    extra={"conversation_id": conversation_id, "error": str(e)}
                )

        # 清除执行器的沙箱引用
        executor = self.execution_service.executor
        if hasattr(executor, 'clear_sandbox'):
            executor.clear_sandbox()

        # 解除绑定并释放容器
        container_id = session.unbind_container()
        if container_id:
            await self.container_pool.release(container_id)

        # 清理恢复标记
        self._restored_sessions.discard(conversation_id)

        logger.info(
            "容器已从沙箱解绑",
            extra={"conversation_id": conversation_id}
        )

    async def execute_in_session(
            self,
            conversation_id: str,
            command: str,
            timeout: int = 300,
            allow_network: bool = False,
            user_id: Optional[str] = None,
    ) -> ExecutionResult:
        """在会话中执行命令

        如果会话已绑定容器，直接使用绑定的容器执行。
        如果没有绑定，自动绑定容器（兼容旧调用方式）。

        Args:
            conversation_id: 会话ID
            command: 要执行的命令
            timeout: 超时时间（秒）
            allow_network: 是否允许网络访问
            user_id: 用户ID

        Returns:
            ExecutionResult: 执行结果
        """
        # 获取或创建会话
        session = await self.get_or_create_session(conversation_id, user_id)

        if session.is_terminated:
            return ExecutionResult(
                returncode=1,
                error="沙箱会话已终止",
            )

        # 检查是否有绑定的容器，如果没有则按需绑定
        if not session.has_bound_container:
            # 懒加载：首次使用沙箱时自动绑定，任务结束时由调用方清理
            if not await self.bind_container_to_session(conversation_id, user_id):
                return ExecutionResult(
                    returncode=1,
                    error="无法获取执行容器",
                )

        started_at = datetime.now()
        usage_id = None

        try:
            # 记录容器使用
            async with async_session() as db_session:
                usage_repo = ContainerUsageRepository(db_session)
                usage_record = await usage_repo.create(
                    container_id=session.bound_container_id,
                    conversation_id=conversation_id,
                    command=command[:1000] if command else None,
                    started_at=started_at,
                )
                usage_id = usage_record.id

            # 创建执行上下文
            context = ExecutionContext(
                work_dir=str(session.workspace_path),
                session_id=conversation_id,
                mode=SandboxMode.SERVER_SIDE,
                timeout=timeout,
                allow_network=allow_network,
                user_id=user_id,
            )

            # 执行命令
            result = await self.execution_service.execute_command_safely(
                command, context
            )

            # 更新执行统计
            session.increment_execution()

            # 更新数据库
            async with async_session() as db_session:
                session_repo = SessionRepository(db_session)
                await session_repo.increment_execution_count(conversation_id)

                if usage_id:
                    usage_repo = ContainerUsageRepository(db_session)
                    execution_time_ms = int(
                        (datetime.now() - started_at).total_seconds() * 1000
                    )
                    await usage_repo.complete(
                        usage_id=usage_id,
                        success=result.returncode == 0,
                        execution_time_ms=execution_time_ms,
                        error_message=result.error if result.returncode != 0 else None,
                    )

            return result

        except Exception as e:
            logger.error(
                "执行命令失败",
                extra={
                    "conversation_id": conversation_id,
                    "command": command[:100] if command else None,
                    "error": str(e)
                }
            )
            # 记录失败
            if usage_id:
                async with async_session() as db_session:
                    usage_repo = ContainerUsageRepository(db_session)
                    execution_time_ms = int(
                        (datetime.now() - started_at).total_seconds() * 1000
                    )
                    await usage_repo.complete(
                        usage_id=usage_id,
                        success=False,
                        execution_time_ms=execution_time_ms,
                        error_message=str(e),
                    )

            return ExecutionResult(
                returncode=1,
                error=str(e),
            )
        # 注意：不在这里解绑容器，由调用方在任务结束时统一清理

    async def cleanup_session(self, conversation_id: str) -> None:
        """清理会话（同步工作区到 MinIO，释放容器）

        这是 unbind_container_from_session 的别名，保持向后兼容。

        Args:
            conversation_id: 会话ID
        """
        await self.unbind_container_from_session(conversation_id)

    async def _sync_workspace_to_minio(
            self,
            conversation_id: str,
            session: Sandbox,
    ) -> None:
        """同步工作区到 MinIO

        Args:
            conversation_id: 会话ID
            session: 沙箱会话实例
        """
        if self._workspace_sync is None:
            return

        # 获取容器用于读取文件
        container = await self.container_pool.acquire(conversation_id)
        if container is None or container.sandbox_instance is None:
            logger.warning(
                "无法获取容器进行工作区同步",
                extra={"conversation_id": conversation_id}
            )
            return

        try:
            work_dir = str(session.workspace_path)
            success = await self._workspace_sync.upload_workspace(
                sandbox=container.sandbox_instance,
                conversation_id=conversation_id,
                workspace_path=work_dir,
            )
            if success:
                logger.info(
                    "工作区已同步到存储",
                    extra={"conversation_id": conversation_id}
                )
            else:
                logger.warning(
                    "工作区同步失败",
                    extra={"conversation_id": conversation_id}
                )
        except Exception as e:
            logger.error(
                "工作区同步异常",
                extra={"conversation_id": conversation_id, "error": str(e)},
                exc_info=True
            )
        finally:
            await self.container_pool.release(container.container_id)

    async def destroy_session(self, conversation_id: str) -> None:
        """销毁会话（释放所有资源，删除 MinIO 工作区）

        Args:
            conversation_id: 会话ID
        """
        # 清理会话（会同步工作区到 MinIO）
        await self.cleanup_session(conversation_id)

        # 标记会话为终止
        if conversation_id in self._sessions:
            session = self._sessions[conversation_id]
            session.terminate()

        # 更新数据库
        async with async_session() as db_session:
            session_repo = SessionRepository(db_session)
            workspace_repo = WorkspaceMetadataRepository(db_session)

            await session_repo.terminate(conversation_id)
            await workspace_repo.mark_for_cleanup(conversation_id)

        # 删除 MinIO 中的工作区（可选，根据需求决定是否保留）
        # 注意：这里选择保留 MinIO 中的工作区，以便后续可能的恢复
        # 如需删除，取消下面的注释：
        # if self._workspace_sync is not None:
        #     self._workspace_sync.delete_workspace(conversation_id)

        # 从缓存中移除
        self._sessions.pop(conversation_id, None)

        logger.info(
            "沙箱已销毁",
            extra={"conversation_id": conversation_id}
        )

    def has_bound_container(self, conversation_id: str) -> bool:
        """检查会话是否有绑定的容器

        Args:
            conversation_id: 会话ID

        Returns:
            bool: 是否有绑定的容器
        """
        session = self._sessions.get(conversation_id)
        return session is not None and session.has_bound_container

    async def get_session_stats(self, conversation_id: str) -> Optional[Dict]:
        """获取会话统计信息

        Args:
            conversation_id: 会话ID

        Returns:
            Optional[Dict]: 会话统计信息
        """
        if conversation_id not in self._sessions:
            return None

        session = self._sessions[conversation_id]
        return {
            "conversation_id": session.conversation_id,
            "status": session.status.value,
            "execution_count": session.execution_count,
            "age_hours": session.age_hours,
            "idle_hours": session.idle_hours,
            "workspace_path": str(session.workspace_path),
        }

    async def read_file_from_session(
            self,
            conversation_id: str,
            path: str,
            user_id: Optional[str] = None,
    ) -> bytes:
        """从沙箱会话中读取二进制文件

        如果会话已绑定容器，直接使用绑定的容器读取。

        Args:
            conversation_id: 会话ID
            path: 文件路径
            user_id: 用户ID

        Returns:
            bytes: 文件内容
        """
        # 获取或创建会话
        session = await self.get_or_create_session(conversation_id, user_id)

        if session.is_terminated:
            raise RuntimeError("沙箱会话已终止")

        # 使用执行器读取文件
        from src.sandbox.infrastructure.executors.opensandbox_executor import OpenSandboxExecutor

        executor = self.execution_service.executor
        if not isinstance(executor, OpenSandboxExecutor):
            raise RuntimeError("当前执行器不支持文件读取")

        # 如果有绑定的容器，直接使用
        if session.has_bound_container:
            content = await executor.read_file_bytes(path)
            return content

        # 否则临时获取容器
        container = await self.container_pool.acquire(conversation_id)
        if container is None:
            raise RuntimeError("无法获取执行容器")

        try:
            session.activate(container.container_id)

            if container.sandbox_instance is not None:
                executor.set_sandbox(container.sandbox_instance)

            content = await executor.read_file_bytes(path)
            return content

        finally:
            executor.clear_sandbox()
            await self.container_pool.release(container.container_id)

    async def preheat_workspace(
            self,
            conversation_id: str,
            user_id: Optional[str] = None,
    ) -> bool:
        """预热沙箱工作区（后台任务）

        提前创建会话并恢复工作区，减少首次执行延迟。
        预热失败不应影响任务创建。

        Args:
            conversation_id: 会话ID
            user_id: 用户ID

        Returns:
            bool: 是否成功预热
        """
        try:
            # 1. 获取或创建会话
            session = await self.get_or_create_session(conversation_id, user_id)

            # 2. 如果工作区已恢复，无需预热
            if session.workspace_restored:
                logger.debug(
                    "工作区已恢复，跳过预热",
                    extra={"conversation_id": conversation_id}
                )
                return True

            # 3. 检查 MinIO 是否存在历史数据
            if self._workspace_sync is None:
                logger.debug("工作区同步服务未配置，跳过预热")
                return False

            if not self._workspace_sync.workspace_exists(conversation_id):
                logger.debug(
                    "MinIO 中无历史数据，跳过预热",
                    extra={"conversation_id": conversation_id}
                )
                return False

            # 4. 获取临时容器用于恢复
            container = await self.container_pool.acquire(conversation_id)
            if container is None:
                logger.warning(
                    "无法获取容器进行预热",
                    extra={"conversation_id": conversation_id}
                )
                return False

            try:
                # 5. 恢复工作区
                work_dir = str(session.workspace_path)
                restored = await self._workspace_sync.download_workspace(
                    sandbox=container.sandbox_instance,
                    conversation_id=conversation_id,
                    workspace_path=work_dir,
                )

                if restored:
                    # 6. 更新数据库中的恢复状态
                    async with async_session() as db_session:
                        session_repo = SessionRepository(db_session)
                        await session_repo.update_workspace_restored(
                            conversation_id=conversation_id,
                            restored=True,
                        )
                        await db_session.commit()

                    # 7. 更新内存中的状态
                    session.workspace_restored = True
                    session.last_sync_at = datetime.now()

                    logger.info(
                        "沙箱工作区预热完成",
                        extra={"conversation_id": conversation_id}
                    )
                    return True
                else:
                    logger.debug(
                        "工作区恢复失败",
                        extra={"conversation_id": conversation_id}
                    )
                    return False

            finally:
                # 8. 释放临时容器
                await self.container_pool.release(container.container_id)

        except Exception as e:
            logger.warning(
                "沙箱工作区预热失败",
                extra={"conversation_id": conversation_id, "error": str(e)}
            )
            return False
            session.deactivate()
