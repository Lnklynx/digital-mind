"""Task领域层

封装任务状态管理的业务规则。
"""

from .task_domain_service import (
    TaskDomainService,
    TaskStatus,
    StateTransitionResult,
    TaskCreationRequest,
    TaskExtra,
)
from .task import Task
from .task_repo import TaskRepository

__all__ = [
    "TaskDomainService",
    "TaskStatus",
    "StateTransitionResult",
    "TaskCreationRequest",
    "TaskExtra",
    "Task",
    "TaskRepository",
]
