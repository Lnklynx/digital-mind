"""沙箱实体（业务聚合根）

表示业务中的沙箱概念，管理沙箱会话的生命周期。
沙箱是业务概念，Container 是技术概念。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.sandbox.domain.ports import ISandboxInstance


class SandboxStatus(str, Enum):
    """沙箱状态"""
    IDLE = "idle"  # 空闲状态，已创建但未使用
    ACTIVE = "active"  # 活跃状态，正在执行任务
    TERMINATED = "terminated"  # 已终止


@dataclass
class Sandbox:
    """沙箱聚合根（业务概念）

    职责：
    - 管理沙箱会话的生命周期
    - 跟踪沙箱使用情况
    - 管理工作区路径
    - 绑定/解绑底层容器（技术资源）
    """
    conversation_id: str
    user_id: Optional[str]
    workspace_path: Path
    status: SandboxStatus = SandboxStatus.IDLE
    container_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    last_used_at: datetime = field(default_factory=datetime.now)
    execution_count: int = 0
    terminated_at: Optional[datetime] = None
    # 任务级别的容器绑定
    bound_container_id: Optional[str] = None
    bound_sandbox: Optional[ISandboxInstance] = None
    # 工作区同步状态
    workspace_restored: bool = False  # 工作区是否已从 MinIO 恢复
    last_sync_at: Optional[datetime] = None  # 最后同步时间
    sync_version: int = 0  # 同步版本号（用于增量同步）

    @property
    def is_active(self) -> bool:
        """是否处于活跃状态"""
        return self.status == SandboxStatus.ACTIVE

    @property
    def is_terminated(self) -> bool:
        """是否已终止"""
        return self.status == SandboxStatus.TERMINATED

    @property
    def has_bound_container(self) -> bool:
        """是否有绑定的容器"""
        return self.bound_container_id is not None

    @property
    def age_hours(self) -> float:
        """会话年龄（小时）"""
        return (datetime.now() - self.created_at).total_seconds() / 3600

    @property
    def idle_hours(self) -> float:
        """空闲时间（小时）"""
        return (datetime.now() - self.last_used_at).total_seconds() / 3600

    def bind_container(self, container_id: str, sandbox_instance: ISandboxInstance) -> None:
        """绑定容器到沙箱（任务开始时调用）

        Args:
            container_id: 容器ID
            sandbox_instance: 底层沙箱实例
        """
        self.bound_container_id = container_id
        self.bound_sandbox = sandbox_instance
        self.activate(container_id)

    def unbind_container(self) -> Optional[str]:
        """解除容器绑定（任务结束时调用）

        Returns:
            解绑的容器ID，用于释放回池
        """
        container_id = self.bound_container_id
        self.bound_container_id = None
        self.bound_sandbox = None
        self.deactivate()
        return container_id

    def activate(self, container_id: Optional[str] = None) -> None:
        """激活沙箱

        Args:
            container_id: 分配的容器ID
        """
        self.status = SandboxStatus.ACTIVE
        self.last_used_at = datetime.now()
        if container_id:
            self.container_id = container_id

    def deactivate(self) -> None:
        """停用沙箱（回到空闲状态）"""
        self.status = SandboxStatus.IDLE
        self.container_id = None

    def terminate(self) -> None:
        """终止沙箱"""
        self.status = SandboxStatus.TERMINATED
        self.terminated_at = datetime.now()
        self.container_id = None
        self.bound_container_id = None
        self.bound_sandbox = None

    def increment_execution(self) -> None:
        """增加执行次数"""
        self.execution_count += 1
        self.last_used_at = datetime.now()

    def should_cleanup(self, ttl_hours: int) -> bool:
        """判断是否应该清理

        Args:
            ttl_hours: 存活时间限制（小时）

        Returns:
            bool: 是否应该清理
        """
        if self.is_terminated:
            return True
        return self.idle_hours >= ttl_hours

    def get_workspace_path(self) -> Path:
        """获取工作区路径

        Returns:
            Path: 工作区路径
        """
        return self.workspace_path
