"""Conversation 模块 - 支撑域

职责：会话、消息、任务管理，以及聊天编排

架构：
- domain/: 领域层（Task 聚合根、TaskDomainService、TaskRepository 接口）
- application/: 应用层（ConversationService、MessageBuilder、TaskApplicationService、Orchestrator）
- infrastructure/: 基础设施层（ConversationRepo、MessageRepo、TaskRepositoryImpl）

注：
- Task 是 Conversation 的一部分，一个会话可以包含多个任务
- Orchestrator 是聊天编排器，负责编排 Agent 执行
"""

# Domain exports
from .domain import (
    StateTransitionResult,
    Task,
    TaskCreationRequest,
    TaskDomainService,
    TaskExtra,
    TaskRepository,
    TaskStatus,
)

# Application exports
from .application import (
    ChatService,
    ConversationService,
    MessageBuilder,
    Orchestrator,
    TaskApplicationService,
)

# Infrastructure exports
from .infrastructure import (
    ConversationRepo,
    MessageRepo,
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
    "ConversationService",
    "MessageBuilder",
    "TaskApplicationService",
    "Orchestrator",
    "ChatService",  # 兼容别名
    # Infrastructure
    "ConversationRepo",
    "MessageRepo",
    "TaskRepositoryImpl",
]
