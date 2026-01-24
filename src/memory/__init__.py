"""记忆模块 - 提供 Agent 长期记忆能力（仿生记忆系统）

公开接口：
- MemoryApplicationService: 记忆应用服务（Retain/Recall/Reflect）
- MemoryType: 记忆类型枚举（world/experience/opinion/observation）
- EntityType: 实体类型枚举
- EmbeddingStore: 向量存储抽象接口
- MemoryRetriever: 检索器抽象接口
"""

from .application import MemoryApplicationService
from .types import MemoryType, EntityType, MemoryItem, RetrievalResult
from .domain.ports import EmbeddingStore, MemoryRetriever
from .infrastructure.persistence.models import Memory, Entity, MemoryEntity

__all__ = [
    "MemoryApplicationService",
    "MemoryType",
    "EntityType",
    "MemoryItem",
    "RetrievalResult",
    "EmbeddingStore",
    "MemoryRetriever",
    "Memory",
    "Entity",
    "MemoryEntity",
]
