"""向量检索器"""
from __future__ import annotations

from datetime import datetime

from src._shared.utils.logger import get_logger
from .base import BaseRetriever, RetrieverConfig
from ...domain.ports import EmbeddingStore
from ...types import RetrievalResult, MemoryItem

logger = get_logger(__name__)

MEMORY_NAMESPACE = "__memory__"


class VectorRetriever(BaseRetriever):
    """基于向量相似度的检索器"""

    def __init__(self, embedding_store: "EmbeddingStore", config: RetrieverConfig | None = None):
        super().__init__(config)
        self._store = embedding_store

    @property
    def name(self) -> str:
        return "vector"

    async def search(
            self,
            query: str,
            user_id: str | None = None,
            top_k: int | None = None,
            time_start: datetime | None = None,
            time_end: datetime | None = None,
            **kwargs
    ) -> list[RetrievalResult]:
        top_k = top_k or self.top_k

        where_conditions = [{"namespace": {"$eq": MEMORY_NAMESPACE}}]
        if user_id is not None:
            where_conditions.append({"user_id": {"$eq": user_id}})

        where = {"$and": where_conditions} if len(where_conditions) > 1 else where_conditions[0]

        try:
            items: list[MemoryItem] = await self._store.search(
                query=query,
                top_k=top_k,
                where=where
            )

            results = []
            for item in items:
                results.append(RetrievalResult(
                    memory_id=item.memory_id,
                    content=item.content,
                    memory_type=item.memory_type,
                    score=item.score,
                    confidence=item.confidence,
                    importance=item.importance,
                    source=self.name,
                    metadata=item.metadata
                ))

            logger.info(f"[VectorRetriever] 检索到 {len(results)} 条结果")
            return results

        except Exception as e:
            logger.error(f"[VectorRetriever] 检索失败: {e}")
            return []
