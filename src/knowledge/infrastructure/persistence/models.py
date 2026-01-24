"""知识库模块的数据模型"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.persistence.base import SQLModelBase


class KnowledgeBaseType(str, Enum):
    """知识库类型，决定了其底层的索引和检索策略"""

    GENERAL = "general"  # 通用文本
    CODE = "code"  # 代码库（可能包含 AST 解析）
    MIXED = "mixed"  # 多模态混合
    IMAGE = "image"  # 纯图库
    SYSTEM = "system"  # 系统内置（仅系统可创建）


class KnowledgeBase(SQLModelBase, table=True):
    """
    知识库 (Dataset)
    作为 Document 的容器，定义了数据如何被处理（Processing Pipeline）和检索。
    """

    __tablename__ = "apex_knowledge_base"

    kb_uid: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)

    name: str = Field(index=True)
    description: Optional[str] = None

    kb_type: KnowledgeBaseType = Field(default=KnowledgeBaseType.GENERAL)

    engine_config: Dict[str, Any] = Field(
        default={},
        sa_column=Column(JSONB, nullable=False),
        description="索引引擎配置，如 embedding_model, chunk_size 等",
    )

    extra: Dict[str, Any] = Field(default={}, sa_column=Column(JSONB, nullable=False))

    user_id: Optional[int] = Field(default=None, index=True)


class Document(SQLModelBase, table=True):
    """文档元数据"""

    __tablename__ = "biz_document"

    document_uid: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    user_id: Optional[int] = Field(default=None, index=True)

    kb_id: Optional[int] = Field(default=None, index=True, description="所属知识库ID")

    name: str
    source_type: str = Field(max_length=20)  # url / file / text / api
    source: Optional[str] = None
    content: Optional[str] = None
    version: int = Field(default=1)
    status: str = Field(default="active", max_length=20)  # active / disabled / deleted

    extra: Dict[str, Any] = Field(
        default={},
        sa_column=Column(JSONB, nullable=False),
        description="元数据，支持多模态属性",
    )


class DocumentChunk(SQLModelBase, table=True):
    """文档分块"""

    __tablename__ = "biz_document_chunk"

    chunk_uid: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    document_id: int = Field(index=True)
    chunk_index: int = Field(index=True)
    content: str

    modality: str = Field(default="text", max_length=20, index=True)

    embedding_id: Optional[str] = Field(
        default=None,
        index=True,
        description="在向量库中的主键，可选",
    )
    extra: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="分块附加元信息（JSONB），如页码、标题等",
    )
