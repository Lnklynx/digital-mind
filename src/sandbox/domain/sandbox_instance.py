"""沙箱会话实体

表示一个会话的沙箱实例，管理会话级别的沙箱生命周期。
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


class SandboxSessionStatus(str, Enum):
    """沙箱会话状态"""
    IDLE = "idle"  # 空闲状态，已创建但未使用
    ACTIVE = "active"  # 活跃状态，正在执行任务
    TERMINATED = "terminated"  # 已终止


@dataclass
class SandboxSession:
    """沙箱会话实体

    职责：
    - 管理会话级别的沙箱实例
    - 跟踪沙箱使用情况
    - 管理工作区路径
    - 控制沙箱生命周期
    """
    conversation_id: str
    user_id: Optional[str]
    workspace_path: Path
    status: SandboxSessionStatus = SandboxSessionStatus.IDLE
    container_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    last_used_at: datetime = field(default_factory=datetime.now)
    execution_count: int = 0
    terminated_at: Optional[datetime] = None

    @property
    def is_active(self) -> bool:
        """是否处于活跃状态"""
        return self.status == SandboxSessionStatus.ACTIVE

    @property
    def is_terminated(self) -> bool:
        """是否已终止"""
        return self.status == SandboxSessionStatus.TERMINATED

    @property
    def age_hours(self) -> float:
        """会话年龄（小时）"""
        return (datetime.now() - self.created_at).total_seconds() / 3600

    @property
    def idle_hours(self) -> float:
        """空闲时间（小时）"""
        return (datetime.now() - self.last_used_at).total_seconds() / 3600

    def activate(self, container_id: Optional[str] = None) -> None:
        """激活会话

        Args:
            container_id: 分配的容器ID
        """
        self.status = SandboxSessionStatus.ACTIVE
        self.last_used_at = datetime.now()
        if container_id:
            self.container_id = container_id

    def deactivate(self) -> None:
        """停用会话（回到空闲状态）"""
        self.status = SandboxSessionStatus.IDLE
        self.container_id = None

    def terminate(self) -> None:
        """终止会话"""
        self.status = SandboxSessionStatus.TERMINATED
        self.terminated_at = datetime.now()
        self.container_id = None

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
