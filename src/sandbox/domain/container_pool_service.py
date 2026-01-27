"""容器池领域服务

负责容器生命周期管理的核心业务逻辑。
"""
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from .container import Container

logger = get_logger(__name__)


class ContainerPoolDomainService:
    """容器池领域服务

    职责：
    - 决策容器创建策略
    - 决策容器销毁策略
    - 容器选择策略
    """

    def __init__(
            self,
            min_size: int = 2,
            max_size: int = 20,
            max_use_count: int = 100,
            max_lifetime: int = 3600,
    ):
        self.min_size = min_size
        self.max_size = max_size
        self.max_use_count = max_use_count
        self.max_lifetime = max_lifetime

    async def should_create_container(
            self, current_count: int, available_count: int
    ) -> bool:
        """判断是否应该创建新容器

        Args:
            current_count: 当前容器总数
            available_count: 可用容器数

        Returns:
            bool: 是否应该创建
        """
        # 低于最小数量，必须创建
        if current_count < self.min_size:
            return True

        # 没有可用容器且未达最大数量
        if available_count == 0 and current_count < self.max_size:
            return True

        return False

    async def should_destroy_container(
            self,
            container: "Container",
            available_count: int,
            total_count: int,
    ) -> bool:
        """判断容器是否应该销毁

        Args:
            container: 容器实体
            available_count: 可用容器数
            total_count: 容器总数

        Returns:
            bool: 是否应该销毁
        """
        from .container import ContainerState

        # 容器不健康
        if container.state == ContainerState.UNHEALTHY:
            return True

        # 容器达到使用限制
        if container.should_retire(self.max_use_count, self.max_lifetime):
            return True

        # 可用容器过多且总数超过最小值
        if available_count > self.min_size and total_count > self.min_size:
            return True

        return False

    async def select_container_for_session(
            self, available_containers: list["Container"]
    ) -> "Container | None":
        """为会话选择最优容器

        策略：选择使用次数最少的容器（负载均衡）

        Args:
            available_containers: 可用容器列表

        Returns:
            Container | None: 选中的容器
        """
        if not available_containers:
            return None

        # 选择使用次数最少的容器（负载均衡）
        return min(available_containers, key=lambda c: c.use_count)
