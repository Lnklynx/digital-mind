"""Task聚合根

定义任务的核心实体和值对象。
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .task_domain_service import TaskStatus, TaskExtra


@dataclass
class Task:
    """任务聚合根

    职责：
    - 封装任务的核心状态
    - 保护业务不变性
    - 提供行为方法

    Attributes:
        task_id: 任务唯一标识符
        conversation_uid: 所属会话UID
        status: 任务状态
        extra: 任务额外信息（JSON）
        created_at: 创建时间
        updated_at: 更新时间
        started_at: 开始时间
        completed_at: 完成时间
        paused_state: 暂停状态（JSON）
    """
    task_id: str
    conversation_uid: str
    status: TaskStatus
    extra: TaskExtra
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    paused_state: Optional[dict] = None

    def is_terminal(self) -> bool:
        """判断是否处于终态

        Returns:
            是否处于终态
        """
        from .task_domain_service import TaskDomainService
        return self.status in TaskDomainService.TERMINAL_STATES

    def can_transition_to(self, target_status: TaskStatus) -> bool:
        """判断是否可以转换到目标状态

        Args:
            target_status: 目标状态

        Returns:
            是否可以转换
        """
        from .task_domain_service import TaskDomainService
        validation = TaskDomainService.validate_transition(
            from_status=self.status,
            to_status=target_status,
        )
        return validation.allowed

    def get_agent_id(self) -> str:
        """获取Agent ID

        Returns:
            Agent ID
        """
        return self.extra.agent_id

    def get_resource_ids(self) -> list[str]:
        """获取资源ID列表

        Returns:
            资源ID列表
        """
        return self.extra.resource_ids

    def has_pending_input(self) -> bool:
        """判断是否有待处理的用户输入

        Returns:
            是否有待处理输入
        """
        return self.extra.pending_user_input is not None

    def has_error(self) -> bool:
        """判断是否有错误信息

        Returns:
            是否有错误
        """
        return self.extra.error_message is not None

    def to_dict(self) -> dict:
        """转换为字典（用于序列化）

        Returns:
            字典表示
        """
        return {
            "task_id": self.task_id,
            "conversation_uid": self.conversation_uid,
            "status": self.status.value,
            "extra": self.extra.to_dict(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "paused_state": self.paused_state,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        """从字典创建Task对象

        Args:
            data: 字典数据

        Returns:
            Task对象
        """
        return cls(
            task_id=data["task_id"],
            conversation_uid=data["conversation_uid"],
            status=TaskStatus(data["status"]),
            extra=TaskExtra.from_dict(data.get("extra", {})),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now(),
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else datetime.now(),
            started_at=datetime.fromisoformat(data["started_at"]) if data.get("started_at") else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            paused_state=data.get("paused_state"),
        )
