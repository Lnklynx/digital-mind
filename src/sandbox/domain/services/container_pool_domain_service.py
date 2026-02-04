"""容器池领域服务

管理全局共享的容器池，支持多会话复用。
符合 DDD 领域层命名规范。
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional, Set

from src._shared.utils.logger import get_logger
from src.sandbox.domain.aggregate.container import Container
from src.sandbox.domain.repositories.repositories import IContainerRepository

logger = get_logger(__name__)


@dataclass
class ContainerAllocation:
    """容器分配记录"""
    container_id: str
    conversation_id: str
    allocated_at: datetime = field(default_factory=datetime.now)


class ContainerPoolDomainService:
    """容器池领域服务

    职责：
    - 管理全局共享的容器池
    - 支持容器的按需创建、分配、回收
    - 支持多会话复用容器
    - 提供容器健康检查和自动清理

    设计原则：
    - 按需创建：不再预热，首次使用时创建
    - 全局共享：多会话共享容器池
    - 自动回收：容器使用后自动回收到池中
    """

    def __init__(
            self,
            container_repo: IContainerRepository,
            min_size: int = 0,
            max_size: int = 10,
            max_use_count: int = 100,
            max_lifetime_seconds: int = 3600,
    ):
        self.container_repo = container_repo
        self.min_size = min_size
        self.max_size = max_size
        self.max_use_count = max_use_count
        self.max_lifetime_seconds = max_lifetime_seconds

        # 容器状态
        self._containers: Dict[str, Container] = {}
        self._available_ids: Set[str] = set()
        self._in_use_ids: Set[str] = set()
        self._allocations: Dict[str, ContainerAllocation] = {}

        # 运行状态
        self._running = False
        self._lock = asyncio.Lock()
        self._health_check_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        """启动容器池"""
        if self._running:
            logger.warning("容器池已在运行")
            return

        logger.info("启动全局容器池...")
        self._running = True

        # 启动健康检查任务
        self._health_check_task = asyncio.create_task(self._health_check_loop())

        logger.info("全局容器池已启动（按需创建模式）")

    async def stop(self) -> None:
        """停止容器池"""
        if not self._running:
            return

        logger.info("停止全局容器池...")
        self._running = False

        # 取消健康检查任务
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        # 销毁所有容器
        async with self._lock:
            for container_id in list(self._containers.keys()):
                await self._destroy_container(container_id)

        logger.info("全局容器池已停止")

    async def acquire(self, conversation_id: str) -> Optional[Container]:
        """获取一个容器

        Args:
            conversation_id: 会话ID

        Returns:
            Optional[Container]: 分配的容器，如果无法获取则返回 None
        """
        async with self._lock:
            # 尝试从可用池中获取
            container = await self._get_available_container()

            # 如果没有可用容器，尝试创建新的
            if container is None and len(self._containers) < self.max_size:
                container = await self._create_container()

            if container is None:
                logger.warning(
                    "无法分配容器",
                    extra={"conversation_id": conversation_id}
                )
                return None

            # 标记为使用中
            self._available_ids.discard(container.container_id)
            self._in_use_ids.add(container.container_id)
            self._allocations[container.container_id] = ContainerAllocation(
                container_id=container.container_id,
                conversation_id=conversation_id,
            )

            container.mark_in_use()
            logger.debug(
                "容器已分配",
                extra={
                    "container_id": container.container_id[:12],
                    "conversation_id": conversation_id
                }
            )
            return container

    async def release(self, container_id: str) -> None:
        """释放容器回池

        Args:
            container_id: 容器ID
        """
        async with self._lock:
            if container_id not in self._containers:
                return

            container = self._containers[container_id]

            # 清理工作区（避免数据泄露）
            if container.sandbox_instance:
                try:
                    await container.sandbox_instance.commands.run(
                        "rm -rf /home/workspace/*"
                    )
                    logger.debug(
                        "容器工作区已清理",
                        extra={"container_id": container_id[:12]}
                    )
                except Exception as e:
                    logger.warning(
                        "清理容器工作区失败",
                        extra={"container_id": container_id[:12], "error": str(e)}
                    )

            # 检查是否应该退役
            if container.should_retire(self.max_use_count, self.max_lifetime_seconds):
                logger.info(
                    "容器已达到使用限制，销毁",
                    extra={"container_id": container_id[:12]}
                )
                await self._destroy_container(container_id)
                return

            # 回收到可用池
            self._in_use_ids.discard(container_id)
            self._available_ids.add(container_id)
            self._allocations.pop(container_id, None)

            container.mark_ready_again()
            logger.debug(
                "容器已释放回池",
                extra={"container_id": container_id[:12]}
            )

    async def get_stats(self) -> Dict:
        """获取容器池统计信息"""
        return {
            "running": self._running,
            "total": len(self._containers),
            "available": len(self._available_ids),
            "in_use": len(self._in_use_ids),
            "max_size": self.max_size,
        }

    async def _get_available_container(self) -> Optional[Container]:
        """从可用池中获取容器"""
        if not self._available_ids:
            return None

        # 选择使用次数最少的容器
        available_containers = [
            self._containers[cid]
            for cid in self._available_ids
            if cid in self._containers
        ]

        if not available_containers:
            return None

        return min(available_containers, key=lambda c: c.use_count)

    async def _create_container(self) -> Optional[Container]:
        """创建新容器"""
        try:
            container = await self.container_repo.create_container({})
            self._containers[container.container_id] = container
            logger.info(f"创建新容器: {container.container_id[:12]}")
            return container
        except Exception as e:
            logger.error(f"创建容器失败: {e}")
            return None

    async def _destroy_container(self, container_id: str) -> None:
        """销毁容器"""
        try:
            await self.container_repo.destroy_container(container_id)
            self._containers.pop(container_id, None)
            self._available_ids.discard(container_id)
            self._in_use_ids.discard(container_id)
            self._allocations.pop(container_id, None)
            logger.info(f"容器已销毁: {container_id[:12]}")
        except Exception as e:
            logger.error(f"销毁容器失败: {e}")

    async def _health_check_loop(self) -> None:
        """健康检查循环"""
        logger.info("容器池健康检查循环已启动")
        while self._running:
            try:
                await asyncio.sleep(10)
                async with self._lock:
                    # 收集健康和不健康的容器
                    healthy_containers = []
                    unhealthy_containers = []

                    for container_id in list(self._containers.keys()):
                        is_healthy = await self.container_repo.health_check_container(
                            container_id
                        )
                        if is_healthy:
                            healthy_containers.append(container_id)
                        else:
                            unhealthy_containers.append(container_id)

                    # 计算当前健康容器数量
                    healthy_count = len(healthy_containers)

                    # ToDo 不健康的容器需要清理掉
                    # 如果健康容器数量少于最小值，保留一些不健康容器
                    if healthy_count < self.min_size:
                        # 需要保留的不健康容器数量
                        keep_count = self.min_size - healthy_count
                        containers_to_keep = unhealthy_containers[:keep_count]
                        containers_to_remove = unhealthy_containers[keep_count:]

                        if containers_to_keep:
                            logger.info(
                                f"健康容器不足 ({healthy_count}/{self.min_size})，"
                                f"保留 {len(containers_to_keep)} 个不健康容器"
                            )
                    else:
                        # 健康容器足够，清理所有不健康容器
                        containers_to_remove = unhealthy_containers

                    # 清理不健康容器
                    for container_id in containers_to_remove:
                        logger.warning(f"容器 {container_id[:12]} 不健康，销毁")
                        await self._destroy_container(container_id)

                    # 如果总容器数少于最小值，创建新容器
                    current_total = len(self._containers)
                    if current_total < self.min_size:
                        needed = self.min_size - current_total
                        logger.info(f"容器数量不足 ({current_total}/{self.min_size})，创建 {needed} 个新容器")
                        for _ in range(needed):
                            if len(self._containers) < self.max_size:
                                container = await self._create_container()
                                if container:
                                    self._available_ids.add(container.container_id)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"健康检查出错: {e}")

        logger.info("容器池健康检查循环已停止")
