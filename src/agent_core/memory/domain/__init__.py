"""Memory领域层

领域层包含：
- 聚合根（Memory）
- 值对象（Confidence、Importance、EntityLink）
- 领域服务（ConflictDetectionService）
- 领域事件（MemoryRetained、MemorySuperseded等）
- Repository接口（MemoryRepository）
"""

# 聚合根
from .memory import Memory, InvalidOperationError

# 值对象
from .value_objects import Confidence, Importance, EntityLink
from .entity_info import EntityInfo

# 领域服务
from .conflict_detection import (
    ConflictDetectionService,
    ConflictType,
    MemoryConflict,
    ConflictResolution,
    ResolutionAction,
)

# 领域事件
from .events import (
    DomainEvent,
    MemoryRetained,
    MemorySuperseded,
    MemoryDegraded,
    MemoryUpdated,
    MemoryAccessed,
)

# Repository接口
from .repositories import MemoryRepository, MemoryQueryService

# 策略接口（保持兼容）
from .extraction import ExtractionStrategy, NoExtractionStrategy, ExtractionResult
from .retrieval import RetrievalStrategy, NoRetrievalStrategy, RetrievalResult

__all__ = [
    # 聚合根
    "Memory",
    "InvalidOperationError",
    # 值对象
    "Confidence",
    "Importance",
    "EntityLink",
    "EntityInfo",
    # 领域服务
    "ConflictDetectionService",
    "ConflictType",
    "MemoryConflict",
    "ConflictResolution",
    "ResolutionAction",
    # 领域事件
    "DomainEvent",
    "MemoryRetained",
    "MemorySuperseded",
    "MemoryDegraded",
    "MemoryUpdated",
    "MemoryAccessed",
    # Repository接口
    "MemoryRepository",
    "MemoryQueryService",
    # 策略接口
    "ExtractionStrategy",
    "NoExtractionStrategy",
    "ExtractionResult",
    "RetrievalStrategy",
    "NoRetrievalStrategy",
    "RetrievalResult",
]
