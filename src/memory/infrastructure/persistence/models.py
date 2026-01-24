"""记忆数据模型"""

from datetime import datetime
from typing import TYPE_CHECKING, List, Optional
from uuid import uuid4

from sqlmodel import Field, Relationship

from src._infrastructure.persistence.base import SQLModelBase


class Memory(SQLModelBase, table=True):
    """长期记忆"""

    __tablename__ = "biz_memory"

    memory_uid: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    user_id: Optional[int] = Field(default=None, index=True)
    conversation_id: Optional[int] = Field(default=None, index=True)

    memory_type: str = Field(max_length=50, index=True)
    content: str

    confidence: float = Field(default=1.0)
    importance: float = Field(default=0.5)
    access_count: int = Field(default=0)
    last_accessed_at: Optional[datetime] = Field(default=None)

    source_type: str = Field(default="conversation", max_length=50)
    source_id: Optional[str] = Field(default=None, max_length=100)

    version: int = Field(default=1)
    parent_uid: Optional[str] = Field(default=None, max_length=32, index=True)
    superseded_by: Optional[str] = Field(default=None, max_length=32, index=True)

    entity_links: List["MemoryEntity"] = Relationship(
        back_populates="memory",
        sa_relationship_kwargs={"lazy": "selectin"},
    )


class Entity(SQLModelBase, table=True):
    """实体"""

    __tablename__ = "biz_memory_entity"

    entity_uid: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    user_id: Optional[int] = Field(default=None, index=True)

    name: str = Field(max_length=200, index=True)
    entity_type: str = Field(max_length=50, index=True)
    description: Optional[str] = Field(default=None)

    mention_count: int = Field(default=1)
    first_seen_at: datetime = Field(default_factory=datetime.now)
    last_seen_at: datetime = Field(default_factory=datetime.now)

    memory_links: List["MemoryEntity"] = Relationship(
        back_populates="entity", sa_relationship_kwargs={"lazy": "selectin"}
    )


class MemoryEntity(SQLModelBase, table=True):
    """记忆-实体关联"""

    __tablename__ = "biz_memory_entity_link"

    memory_id: Optional[int] = Field(default=None, foreign_key="biz_memory.id", index=True)
    entity_id: Optional[int] = Field(default=None, foreign_key="biz_memory_entity.id", index=True)

    memory_uid: str = Field(max_length=32, index=True)
    entity_uid: str = Field(max_length=32, index=True)
    relation_type: str = Field(default="context", max_length=50)

    memory: Optional[Memory] = Relationship(back_populates="entity_links")
    entity: Optional[Entity] = Relationship(back_populates="memory_links")
