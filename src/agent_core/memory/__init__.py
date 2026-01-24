"""Memory 子模块 - Agent 长期记忆能力

提供 Agent 的长期记忆能力（仿生记忆系统）：
- Retain: 记忆提取和保存
- Recall: 记忆检索（三路融合）
- Reflect: 记忆反思（衰减和整理）

公开接口：
- MemoryApplicationService: 记忆应用服务
- MemoryType: 记忆类型枚举（world/experience/opinion/observation）
- EntityType: 实体类型枚举
- EmbeddingStore: 向量存储抽象接口
- MemoryRetriever: 检索器抽象接口
"""

from .application import MemoryApplicationService
from .domain.ports import EmbeddingStore, MemoryRetriever
from .infrastructure.persistence.models import Entity, Memory, MemoryEntity
from .types import EntityType, MemoryItem, MemoryType, RetrievalResult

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
