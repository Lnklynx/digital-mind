"""
沙箱应用服务

协调领域服务和基础设施，提供统一的应用接口
"""

import asyncio
from typing import Dict, Optional

from src._shared.utils.logger import get_logger
from src.sandbox.domain import (
    ExecutionContext,
    ExecutionResult,
    SandboxMode,
    Container,
    ContainerPoolDomainService,
    WorkspaceManagementDomainService,
    ExecutionDomainService,
    IContainerRepository,
    IWorkspaceRepository,
    IResourceMonitor,
    ResourceLimits,
)

logger = get_logger(__name__)


class SandboxApplicationService:
    """
    沙箱应用服务

    提供统一的沙箱执行接口，协调各个领域服务
    """

    def __init__(
            self,
            container_pool_service: ContainerPoolDomainService,
            workspace_service: WorkspaceManagementDomainService,
            execution_service: ExecutionDomainService,
            container_repo: IContainerRepository,
            workspace_repo: IWorkspaceRepository,
            resource_monitor: IResourceMonitor,
            resource_limits: ResourceLimits,
    ):
        self.container_pool_service = container_pool_service
        self.workspace_service = workspace_service
        self.execution_service = execution_service
        self.container_repo = container_repo
        self.workspace_repo = workspace_repo
        self.resource_monitor = resource_monitor
        self.resource_limits = resource_limits

        # 状态
        self._running = False
        self._containers: Dict[str, Container] = {}
        self._available_container_ids: set[str] = set()
        self._in_use_container_ids: set[str] = set()

        # 后台任务
        self._health_check_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None

    async def start(self):
        """启动服务"""
        if self._running:
            logger.warning("沙箱服务已在运行")
            return

        logger.info("启动沙箱服务...")
        self._running = True

        # 预热容器池
        await self._warm_up_pool()

        # 启动后台任务
        self._health_check_task = asyncio.create_task(self._health_check_loop())
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

        logger.info("✅ 沙箱服务已启动")

    async def stop(self):
        """停止服务"""
        if not self._running:
            return

        logger.info("停止沙箱服务...")
        self._running = False

        # 取消后台任务
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

        # 清理所有容器
        for container_id in list(self._containers.keys()):
            await self.container_repo.destroy_container(container_id)

        self._containers.clear()
        self._available_container_ids.clear()
        self._in_use_container_ids.clear()

        logger.info("✅ 沙箱服务已停止")

    async def execute_command(
            self,
            command: str,
            session_id: str,
            work_dir: str,
            mode: SandboxMode = SandboxMode.SERVER_SIDE,
            timeout: int = 300,
            allow_network: bool = False,
            user_id: Optional[str] = None,
    ) -> ExecutionResult:
        """
        执行命令

        Args:
            command: 要执行的命令
            session_id: 会话ID
            work_dir: 工作目录
            mode: 沙箱模式
            timeout: 超时时间（秒）
            allow_network: 是否允许网络访问
            user_id: 用户ID

        Returns:
            ExecutionResult: 执行结果
        """
        if not self._running:
            return ExecutionResult(
                returncode=1,
                error="沙箱服务未运行",
            )

        # 检查资源限制
        available, reason = await self.resource_monitor.check_available(self.resource_limits)
        if not available:
            logger.warning(f"资源不足: {reason}")
            return ExecutionResult(
                returncode=1,
                error=f"资源不足: {reason}",
            )

        # 检查限流
        allowed, reason = await self.resource_monitor.check_rate_limit(session_id)
        if not allowed:
            logger.warning(f"限流: {reason}")
            return ExecutionResult(
                returncode=1,
                error=f"限流: {reason}",
            )

        # 创建执行上下文
        context = ExecutionContext(
            work_dir=work_dir,
            session_id=session_id,
            mode=mode,
            timeout=timeout,
            allow_network=allow_network,
            user_id=user_id,
        )

        # 执行命令
        result = await self.execution_service.execute_command_safely(command, context)

        return result

    async def read_file(
            self,
            path: str,
            session_id: str,
            work_dir: str,
            mode: SandboxMode = SandboxMode.SERVER_SIDE,
    ) -> str:
        """
        读取文件

        Args:
            path: 文件路径
            session_id: 会话ID
            work_dir: 工作目录
            mode: 沙箱模式

        Returns:
            str: 文件内容
        """
        context = ExecutionContext(
            work_dir=work_dir,
            session_id=session_id,
            mode=mode,
        )

        return await self.execution_service.read_file_safely(path, context)

    async def write_file(
            self,
            path: str,
            content: str,
            session_id: str,
            work_dir: str,
            mode: SandboxMode = SandboxMode.SERVER_SIDE,
    ) -> bool:
        """
        写入文件

        Args:
            path: 文件路径
            content: 文件内容
            session_id: 会话ID
            work_dir: 工作目录
            mode: 沙箱模式

        Returns:
            bool: 是否成功
        """
        context = ExecutionContext(
            work_dir=work_dir,
            session_id=session_id,
            mode=mode,
        )

        return await self.execution_service.write_file_safely(path, content, context)

    async def get_stats(self) -> Dict:
        """
        获取统计信息

        Returns:
            Dict: 统计信息
        """
        return {
            "running": self._running,
            "containers": {
                "total": len(self._containers),
                "available": len(self._available_container_ids),
                "in_use": len(self._in_use_container_ids),
            },
            "resource_usage": await self.resource_monitor.get_current_usage(),
        }

    async def health_check(self) -> Dict:
        """
        健康检查

        Returns:
            Dict: 健康状态
        """
        return {
            "healthy": self._running,
            "containers_available": len(self._available_container_ids) > 0,
        }

    # 内部方法

    async def _warm_up_pool(self):
        """预热容器池"""
        logger.info(f"预热容器池到 {self.container_pool_service.min_size} 个容器...")

        tasks = []
        for _ in range(self.container_pool_service.min_size):
            tasks.append(self._create_container())

        results = await asyncio.gather(*tasks, return_exceptions=True)

        created_count = sum(1 for r in results if isinstance(r, Container))
        logger.info(f"容器池预热完成，创建了 {created_count} 个容器")

    async def _create_container(self) -> Optional[Container]:
        """创建容器"""
        try:
            container = await self.container_repo.create_container({})
            self._containers[container.container_id] = container
            self._available_container_ids.add(container.container_id)
            return container
        except Exception as e:
            logger.error(f"创建容器失败: {e}")
            return None

    async def _health_check_loop(self):
        """健康检查循环"""
        logger.info("健康检查循环已启动")

        while self._running:
            try:
                await asyncio.sleep(30)  # 每30秒检查一次

                for container_id in list(self._containers.keys()):
                    is_healthy = await self.container_repo.health_check_container(container_id)

                    if not is_healthy:
                        logger.warning(f"容器 {container_id[:12]} 不健康，销毁")
                        await self._destroy_container(container_id)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"健康检查出错: {e}")

        logger.info("健康检查循环已停止")

    async def _cleanup_loop(self):
        """清理循环"""
        logger.info("清理循环已启动")

        while self._running:
            try:
                await asyncio.sleep(60)  # 每分钟清理一次

                # 清理过期工作区
                workspaces = await self.workspace_service.find_workspaces_to_cleanup()
                for workspace in workspaces:
                    logger.info(f"清理工作区: {workspace.session_id}")
                    await self.workspace_repo.delete_workspace(workspace.session_id)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"清理出错: {e}")

        logger.info("清理循环已停止")

    async def _destroy_container(self, container_id: str):
        """销毁容器"""
        try:
            await self.container_repo.destroy_container(container_id)
            self._containers.pop(container_id, None)
            self._available_container_ids.discard(container_id)
            self._in_use_container_ids.discard(container_id)
        except Exception as e:
            logger.error(f"销毁容器失败: {e}")
