"""Task模块

职责：任务生命周期管理（创建、状态变更、持久化）

架构：
- domain/: 领域层（Task聚合根、TaskDomainService、TaskRepository接口）
- application/: 应用层（TaskApplicationService）
- _infrastructure/: 基础设施层（TaskRepositoryImpl）
"""

# Domain exports
from .domain import (
    Task,
    TaskDomainService,
    TaskStatus,
    StateTransitionResult,
    TaskCreationRequest,
    TaskExtra,
    TaskRepository,
)

# Application exports
from .application import (
    TaskApplicationService,
)

# Infrastructure exports
from .infrastructure import (
    TaskRepositoryImpl,
)

__all__ = [
    # Domain
    "Task",
    "TaskDomainService",
    "TaskStatus",
    "StateTransitionResult",
    "TaskCreationRequest",
    "TaskExtra",
    "TaskRepository",
    # Application
    "TaskApplicationService",
    # Infrastructure
    "TaskRepositoryImpl",
]
