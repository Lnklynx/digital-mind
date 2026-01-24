"""Event模块

职责：事件总线、事件持久化、事件查询

架构：
- domain/: 领域层（事件定义、EventType枚举）
- application/: 应用层（EventPersistenceService、EventQueryService）
- _infrastructure/: 基础设施层（EventBus）
"""

# Domain exports
from .domain import (
    EventType,
    TaskEvent,
    EventData,
    TaskStatusData,
    LLMStatusData,
    AgentThoughtData,
    ToolStatusData,
    ToolResultData,
    FinalAnswerData,
    UserMessageData,
    UserInputRequestData,
    UserResponseData,
    EventMetadata,
    UsageMeta,
)

# Application exports
from .application import (
    EventPersistenceService,
    EventQueryService,
)

# Infrastructure exports
from .infrastructure import (
    EventBus,
    event_bus,
)

__all__ = [
    # Domain
    "EventType",
    "TaskEvent",
    "EventData",
    "TaskStatusData",
    "LLMStatusData",
    "AgentThoughtData",
    "ToolStatusData",
    "ToolResultData",
    "FinalAnswerData",
    "UserMessageData",
    "UserInputRequestData",
    "UserResponseData",
    "EventMetadata",
    "UsageMeta",
    # Application
    "EventPersistenceService",
    "EventQueryService",
    # Infrastructure
    "EventBus",
    "event_bus",
]
