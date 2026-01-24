"""Conversation模块

职责：会话和消息管理（创建、查询、持久化）

架构：
- application/: 应用层（ConversationService、MessageBuilder）
- _infrastructure/: 基础设施层（ConversationRepo、MessageRepo）

注：Conversation 模块主要是 CRUD 操作，暂无复杂领域逻辑，故无 domain/ 层
"""

# Application exports
from .application import (
    ConversationService,
    MessageBuilder,
)

# Infrastructure exports
from .infrastructure import (
    ConversationRepo,
    MessageRepo,
)

__all__ = [
    # Application
    "ConversationService",
    "MessageBuilder",
    # Infrastructure
    "ConversationRepo",
    "MessageRepo",
]
