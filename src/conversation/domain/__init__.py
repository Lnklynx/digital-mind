"""Conversation 领域层

包含会话管理的领域模型：
- Task: 任务聚合根
- TaskDomainService: 任务领域服务
- TaskStatus: 任务状态枚举
"""

from .task import Task
from .task_domain_service import (
    StateTransitionResult,
    TaskCreationRequest,
    TaskDomainService,
    TaskExtra,
    TaskStatus,
)
from .task_repo import TaskRepository

__all__ = [
    "Task",
    "TaskDomainService",
    "TaskStatus",
    "StateTransitionResult",
    "TaskCreationRequest",
    "TaskExtra",
    "TaskRepository",
]
