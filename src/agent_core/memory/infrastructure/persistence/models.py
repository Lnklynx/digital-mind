"""记忆数据模型"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlmodel import Field

from src._infrastructure.database.base import SQLModelBase


class Memory(SQLModelBase, table=True):
    """长期记忆"""

    __tablename__ = "apex_memory"

    memory_id: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    user_id: Optional[str] = Field(default=None, index=True)
    conversation_id: Optional[str] = Field(default=None, index=True)

    memory_type: str = Field(max_length=50, index=True)
    content: str = Field()

    confidence: float = Field(default=1.0)
    importance: float = Field(default=0.5)
    access_count: int = Field(default=0)
    last_accessed_at: Optional[datetime] = Field(default=None)

    source_type: str = Field(default="conversation", max_length=50)
    source_id: Optional[str] = Field(default=None, max_length=100)

    version: int = Field(default=1)
    parent_id: Optional[str] = Field(default=None, max_length=32, index=True)
    superseded_by: Optional[str] = Field(default=None, max_length=32, index=True)


class Entity(SQLModelBase, table=True):
    """实体"""

    __tablename__ = "apex_memory_entity"

    entity_id: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    user_id: Optional[str] = Field(default=None, index=True)

    name: str = Field(max_length=200, index=True)
    entity_type: str = Field(max_length=50, index=True)
    description: Optional[str] = Field(default=None)

    mention_count: int = Field(default=1)
    first_seen_at: datetime = Field(default_factory=datetime.now)
    last_seen_at: datetime = Field(default_factory=datetime.now)


class ApexEntityLink(SQLModelBase, table=True):
    """记忆-实体关联（软关联，无 FK）"""

    __tablename__ = "apex_memory_entity_link"

    link_id: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    memory_id: str = Field(max_length=32, index=True)
    entity_id: str = Field(max_length=32, index=True)
    relation_type: str = Field(default="context", max_length=50)


# 兼容旧名称，便于逐步迁移
MemoryEntity = ApexEntityLink
