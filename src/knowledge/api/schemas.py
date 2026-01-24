from __future__ import annotations
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from ..infrastructure.persistence.models import KnowledgeBaseType


class EngineConfigSchema(BaseModel):
    """引擎配置 Schema"""
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="向量化模型名称（支持 sentence-transformers 和 Qwen 系列）"
    )
    embedding_model_dir: Optional[str] = Field(
        default=None,
        description="本地模型目录路径（优先级高于自动下载）"
    )
    chunk_size: int = Field(
        default=1000,
        description="文本分块大小"
    )
    chunk_overlap: int = Field(
        default=200,
        description="分块重叠数"
    )
    collection_name: Optional[str] = Field(
        default=None,
        description="向量库 collection 名称（为空时使用 kb_uid）"
    )


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., description="知识库名称")
    description: Optional[str] = None
    kb_type: KnowledgeBaseType = Field(default=KnowledgeBaseType.GENERAL)
    engine_config: Optional[EngineConfigSchema] = Field(
        default=None,
        description="索引引擎配置（为空时使用全局默认值）"
    )


class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    engine_config: Optional[EngineConfigSchema] = None


class KnowledgeBaseResponse(BaseModel):
    kb_uid: str
    name: str
    description: Optional[str]
    kb_type: KnowledgeBaseType
    engine_config: Optional[Dict[str, Any]] = None
    documents_count: int = 0
    created_at: datetime
    updated_at: datetime


class KBSearchRequest(BaseModel):
    """知识库检索请求"""
    query: str
    kb_uids: List[str] = Field(..., description="搜索范围：知识库UID列表")
    top_k: int = 5
    score_threshold: float = 0.5
