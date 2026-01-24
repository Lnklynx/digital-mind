"""实体检索器"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from src._shared.utils.logger import get_logger
from .base import BaseRetriever, RetrieverConfig
from ...types import RetrievalResult
from ..persistence.entity_repo import MemoryEntityRepo

logger = get_logger(__name__)


class EntityRetriever(BaseRetriever):
    """基于实体关联的检索器"""

    def __init__(
            self,
            db: AsyncSession,
            config: RetrieverConfig | None = None
    ):
        super().__init__(config)
        self._db = db

    @property
    def name(self) -> str:
        return "entity"

    async def search(
            self,
            query: str,
            user_id: int | None = None,
            top_k: int | None = None,
            **kwargs
    ) -> list[RetrievalResult]:
        top_k = top_k or self.top_k
        link_repo = MemoryEntityRepo(self._db)

        try:
            rows = await link_repo.find_memories_by_entity_names(
                query=query,
                user_id=user_id,
                limit=top_k
            )

            if not rows:
                return []

            results = []
            max_count = max((count for _, count in rows), default=1)

            for memory, entity_count in rows:
                score = entity_count / max_count
                results.append(RetrievalResult(
                    memory_uid=memory.memory_uid,
                    content=memory.content,
                    memory_type=memory.memory_type,
                    score=score,
                    confidence=memory.confidence,
                    importance=memory.importance,
                    source=self.name,
                    metadata={"entity_count": entity_count}
                ))

            logger.debug(f"[EntityRetriever] 检索到 {len(results)} 条结果")
            return results

        except Exception as e:
            logger.error(f"[EntityRetriever] 检索失败: {e}")
            return []
