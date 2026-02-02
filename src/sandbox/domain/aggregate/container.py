"""容器实体（技术概念）

容器是技术层面的实体，表示一个具体启动的容器实例。
容器可以被沙箱（业务概念）使用。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.sandbox.domain.ports import ISandboxInstance


class ContainerState(str, Enum):
    """容器状态"""
    CREATING = "creating"
    READY = "ready"
    IN_USE = "in_use"
    UNHEALTHY = "unhealthy"
    TERMINATING = "terminating"


@dataclass
class Container:
    """容器实体（技术概念）

    职责：
    - 管理容器生命周期
    - 跟踪容器使用状态
    - 判断容器是否应该退役

    sandbox_instance 是底层容器实例：
    - Docker 容器实例
    - OpenSandbox Sandbox 实例
    - 其他沙箱实现的实例
    """
    container_id: str
    sandbox_instance: Optional[ISandboxInstance] = None
    state: ContainerState = ContainerState.CREATING
    created_at: datetime = field(default_factory=datetime.now)
    last_used_at: Optional[datetime] = None
    use_count: int = 0

    @property
    def age_seconds(self) -> float:
        """容器年龄（秒）"""
        return (datetime.now() - self.created_at).total_seconds()

    def mark_ready(self) -> None:
        """标记容器为就绪状态"""
        if self.state == ContainerState.CREATING:
            self.state = ContainerState.READY

    def mark_in_use(self) -> None:
        """标记容器为使用中"""
        if self.state == ContainerState.READY:
            self.state = ContainerState.IN_USE
            self.use_count += 1
            self.last_used_at = datetime.now()

    def mark_ready_again(self) -> None:
        """使用完毕，标记回就绪状态"""
        if self.state == ContainerState.IN_USE:
            self.state = ContainerState.READY

    def mark_unhealthy(self) -> None:
        """标记容器为不健康"""
        self.state = ContainerState.UNHEALTHY

    def mark_terminating(self) -> None:
        """标记容器为终止中"""
        self.state = ContainerState.TERMINATING

    def should_retire(self, max_use_count: int, max_lifetime: int) -> bool:
        """判断容器是否应该退役

        Args:
            max_use_count: 最大使用次数
            max_lifetime: 最大生命周期（秒）

        Returns:
            bool: 是否应该退役
        """
        # 使用次数超限
        if self.use_count >= max_use_count:
            return True

        # 生命周期超限
        if self.age_seconds >= max_lifetime:
            return True

        return False

    def is_available(self) -> bool:
        """是否可用"""
        return self.state == ContainerState.READY
