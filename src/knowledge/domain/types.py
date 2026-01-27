from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from functools import cached_property
from typing import Dict, Any

from ..infrastructure.persistence.models import KnowledgeBase
from ..._infrastructure.embedding.infrastructure import TextEmbedder, VectorStore
from ..._infrastructure.embedding.infrastructure.chunker import DocumentChunker


class RetrievalStrategy(str, Enum):
    SEMANTIC = "semantic"  # 纯向量
    KEYWORD = "keyword"  # 关键词 (BM25)
    HYBRID = "hybrid"  # 混合检索


@dataclass
class EngineConfig:
    """知识库索引引擎配置"""

    # Embedding 配置
    embedding_model: str = "Qwen/Qwen3-Embedding-0.6B"
    embedding_model_dir: str | None = "/Users/yuren/.cache/modelscope/hub/models/Qwen/Qwen3-Embedding-0.6B"

    # 文本分块配置
    chunk_size: int = 1000
    chunk_overlap: int = 200

    # 向量库配置
    collection_name: str | None = None  # None 时使用 kb_id

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "EngineConfig":
        """从字典构造，使用内置默认值填充未提供字段"""
        if not data:
            return cls()

        return cls(
            embedding_model=data.get("embedding_model", cls.embedding_model),
            embedding_model_dir=data.get("embedding_model_dir", cls.embedding_model_dir),
            chunk_size=data.get("chunk_size", cls.chunk_size),
            chunk_overlap=data.get("chunk_overlap", cls.chunk_overlap),
            collection_name=data.get("collection_name"),
        )

    @classmethod
    def from_kb(cls, kb: "KnowledgeBase") -> "EngineConfig":
        """从知识库模型直接构建配置"""
        return cls.from_dict(kb.engine_config)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典，用于持久化"""
        return {
            "embedding_model": self.embedding_model,
            "embedding_model_dir": self.embedding_model_dir,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "collection_name": self.collection_name,
        }


class KBEngineContext:
    """知识库引擎执行上下文
    
    封装 KB 配置 + 基础设施，提供按需创建的组件实例。
    组件在上下文生命周期内缓存，避免重复创建。
    """

    def __init__(self, config: EngineConfig, kb_id: str, vector_store: "VectorStore"):
        self.config = config
        self.kb_id = kb_id
        self.vector_store = vector_store

    @cached_property
    def embedder(self) -> "TextEmbedder":
        return TextEmbedder(
            model_name=self.config.embedding_model,
            model_dir=self.config.embedding_model_dir,
        )

    @cached_property
    def chunker(self) -> "DocumentChunker":
        return DocumentChunker(
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
        )

    @property
    def collection_name(self) -> str:
        if self.config.collection_name:
            return self.config.collection_name
        return f"kb_{self.kb_id}"


@dataclass
class RetrievalResult:
    """标准化的检索结果"""
    content: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)
    document_id: str = ""
    chunk_id: str = ""
    kb_id: str = ""
