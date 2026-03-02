"""Event 模块 - 事件基础设施

职责：事件总线、事件持久化、事件查询

定位：事件基础设施，提供发布/订阅机制，实现模块间解耦通信。
跨界限上下文的事件分发中心。

架构：
- domain/: 领域层（事件定义、EventType 枚举、EventSubscriber 协议）
- application/: 应用层（EventService 事件查询和持久化）
- infrastructure/: 基础设施层（EventBus 事件总线、订阅者实现）

事件类型：
- 状态事件：STATUS_TASK_STARTED、STATUS_TASK_COMPLETED、STATUS_TASK_FAILED 等
- 内容事件：CONTENT_USER_MESSAGE、CONTENT_AGENT_THOUGHT、CONTENT_MESSAGE_FINAL 等

订阅者：
- EventPersistenceSubscriber: 事件持久化
- WebSocketSubscriber: 事件转发到 WebSocket 客户端
"""

# Domain exports
from .domain import (
    AgentThoughtData,
    BrowserFrameData,
    DeliveryFile,
    EventData,
    EventMetadata,
    EventSubscriber,
    EventType,
    FilesDeliveryData,
    FinalAnswerData,
    LLMStatusData,
    StreamChunkData,
    TaskEvent,
    TaskStatusData,
    ToolResultData,
    ToolStatusData,
    UsageMeta,
    UserInputRequestData,
    UserMessageData,
    UserResponseData,
)

# Application exports
from .application import (
    EventService,
    event_service,
)

# Infrastructure exports
from .infrastructure import (
    EventBus,
    EventPersistenceSubscriber,
    event_bus,
    persistence_subscriber,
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
    "StreamChunkData",
    "UserMessageData",
    "UserInputRequestData",
    "UserResponseData",
    "BrowserFrameData",
    "DeliveryFile",
    "FilesDeliveryData",
    "EventMetadata",
    "UsageMeta",
    "EventSubscriber",
    # Application
    "EventService",
    "event_service",
    # Infrastructure
    "EventBus",
    "event_bus",
    "EventPersistenceSubscriber",
    "persistence_subscriber",
]
