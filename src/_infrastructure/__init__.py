"""Infrastructure层 - 通用基础设施

基础设施层，包含数据库、外部服务适配器等技术实现。

子模块：
- database/: 数据库持久化（Base, session）
- llm/: LLM 服务（ModelClient、Provider）
- embedding/: 向量化服务
- event/: 事件总线和订阅
- websocket/: WebSocket 通信
- storage/: 对象存储（MinIO、OSS）

注意：业务模型从各自的界限上下文导入：
- conversation: Conversation, Message, Task, TaskEvent
- agent_core: AgentConfigModel
- knowledge: KnowledgeBase, Document, DocumentChunk
- resource: Resource
- usage: LLMUsage
"""

from .database import (
    Base,
    User,
    async_session,
    get_async_session,
    init_db,
)

# Event 子模块导出
from .event import (
    EventService,
    EventSubscriber,
    EventType,
    TaskEvent,
    event_bus,
    event_service,
)

# Storage 子模块导出
from .storage import MinIOStorage, ObjectStorage, OSSStorage

__all__ = [
    # Persistence (only base)
    "init_db",
    "get_async_session",
    "async_session",
    "Base",
    "User",
    # Event
    "event_bus",
    "event_service",
    "EventService",
    "EventType",
    "TaskEvent",
    "EventSubscriber",
    # Storage
    "ObjectStorage",
    "MinIOStorage",
    "OSSStorage",
]
