"""记忆模块类型定义"""
from __future__ import annotations

from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime


class MemoryType(str, Enum):
    """记忆类型（仿生认知分类）"""
    WORLD = "world"
    EXPERIENCE = "experience"
    OPINION = "opinion"
    OBSERVATION = "observation"


class SourceType(str, Enum):
    """记忆来源类型"""
    CONVERSATION = "conversation"
    REFLECTION = "reflection"
    MANUAL = "manual"


class EntityType(str, Enum):
    """实体类型"""
    PERSON = "person"
    PROJECT = "project"
    TECHNOLOGY = "technology"
    CONCEPT = "concept"
    ORGANIZATION = "organization"
    LOCATION = "location"
    OTHER = "other"


class RelationType(str, Enum):
    """记忆-实体关系类型"""
    SUBJECT = "subject"
    OBJECT = "object"
    CONTEXT = "context"


class ConflictType(str, Enum):
    """冲突类型"""
    CONTRADICTION = "contradiction"
    UPDATE = "update"
    DUPLICATE = "duplicate"


@dataclass
class MemoryItem:
    """检索返回的记忆项"""
    memory_uid: str
    content: str
    memory_type: str
    score: float
    confidence: float = 1.0
    importance: float = 0.5
    created_at: datetime | None = None
    metadata: dict | None = None
    entities: list[str] = field(default_factory=list)


@dataclass
class EntityItem:
    """实体项"""
    entity_uid: str
    name: str
    entity_type: str
    description: str | None = None
    mention_count: int = 0


@dataclass
class RetrievalResult:
    """检索结果"""
    memory_uid: str
    content: str
    memory_type: str
    score: float
    confidence: float = 1.0
    importance: float = 0.5
    source: str = "unknown"
    metadata: dict | None = None


@dataclass
class ConflictResult:
    """冲突检测结果"""
    conflict_type: ConflictType
    existing_memory_uid: str
    existing_content: str
    similarity_score: float
    suggestion: str
