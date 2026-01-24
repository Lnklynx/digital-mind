"""Context 子模块 - 上下文管理

负责 Agent 执行过程中的上下文管理：
- Token 预算管理
- 上下文压缩策略
- Warm 存储（工具结果摘要）
- 资源上下文构建
"""

from .application.context_manager import ContextManager
from .infrastructure.summarizer import ToolResultSummarizer
from .resource_builder import (
    ResourceContext,
    ResourceContextBuilder,
    ResourceContextConfig,
    ResourceContextItem,
)
from .types import ContentRef, ContextConfig, ContextTier

__all__ = [
    "ContextTier",
    "ContentRef",
    "ContextConfig",
    "ContextManager",
    "ToolResultSummarizer",
    # Resource Context
    "ResourceContextBuilder",
    "ResourceContextConfig",
    "ResourceContext",
    "ResourceContextItem",
]

