"""Chat模块

职责：聊天编排、任务生命周期管理、资源上下文构建

架构：
- domain/: 领域层（ResourceContextBuilder）
- application/: 应用层（ChatService）
"""

# Domain exports
from .domain import (
    ResourceContextBuilder,
    ResourceContextConfig,
    ResourceContext,
    ResourceContextItem,
)

# Application exports
from .application import (
    ChatService,
)

__all__ = [
    "ResourceContextBuilder",
    "ResourceContextConfig",
    "ResourceContext",
    "ResourceContextItem",
    "ChatService",
]
