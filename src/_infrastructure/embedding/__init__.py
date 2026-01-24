"""Embedding 模块 - 向量化基础设施

职责：文本向量化、向量存储

定位：向量化基础设施，被 memory 和 knowledge 模块使用。
提供统一的向量化接口和向量存储能力。

架构：
- domain/: 领域层（BaseEmbedder 接口）
- infrastructure/: 基础设施层
  - embedder_impl/: TextEmbedder 实现
  - database/: VectorStore 向量存储
- registry.py: EmbedderRegistry 注册表

使用方：
- memory: 记忆向量化和检索
- knowledge: 文档向量化和检索
"""

from .infrastructure.embedder_impl import TextEmbedder
from .infrastructure.persistence.vector_store import VectorStore
from .registry import EmbedderRegistry

__all__ = ["TextEmbedder", "EmbedderRegistry", "VectorStore"]
