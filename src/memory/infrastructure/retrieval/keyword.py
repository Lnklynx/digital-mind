"""关键词检索器（PostgreSQL 全文检索）"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from src._shared.utils.logger import get_logger
from .base import BaseRetriever, RetrieverConfig
from ...types import RetrievalResult
from ..persistence.memory_repo import MemoryRepo

logger = get_logger(__name__)


class KeywordRetriever(BaseRetriever):
    """基于 PostgreSQL 全文检索的关键词检索器"""

    def __init__(
            self,
            db: AsyncSession,
            config: RetrieverConfig | None = None
    ):
        super().__init__(config)
        self._db = db

    @property
    def name(self) -> str:
        return "keyword"

    async def search(
            self,
            query: str,
            user_id: int | None = None,
            top_k: int | None = None,
            **kwargs
    ) -> list[RetrievalResult]:
        top_k = top_k or self.top_k
        repo = MemoryRepo(self._db)

        try:
            rows = await repo.search_fulltext(
                query=query,
                user_id=user_id,
                top_k=top_k
            )

            results = []
            for memory, rank in rows:
                normalized_score = min(rank / 0.1, 1.0)
                results.append(RetrievalResult(
                    memory_uid=memory.memory_uid,
                    content=memory.content,
                    memory_type=memory.memory_type,
                    score=normalized_score,
                    confidence=memory.confidence,
                    importance=memory.importance,
                    source=self.name,
                    metadata={
                        "rank": rank,
                        "version": memory.version
                    }
                ))

            logger.debug(f"[KeywordRetriever] 检索到 {len(results)} 条结果")
            return results

        except Exception as e:
            logger.error(f"[KeywordRetriever] 检索失败: {e}")
            return []
