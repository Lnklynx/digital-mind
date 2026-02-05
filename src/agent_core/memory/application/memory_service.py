"""记忆应用服务 - DDD优化版

应用服务负责：
1. 编排领域对象和服务
2. 管理事务边界
3. 协调基础设施服务（向量存储、LLM等）
4. 发布领域事件
"""
from typing import TYPE_CHECKING

import asyncio

from src._infrastructure.database import async_session
from src._shared.utils.logger import get_logger
from src.agent_core.memory.domain.memory import Memory as DomainMemory
from src.agent_core.memory.domain.value_objects import EntityLink
from src.agent_core.memory.domain.entity_info import EntityInfo
from src.agent_core.memory.infrastructure import MemoryRepositoryImpl
from src.agent_core.memory.infrastructure.extraction import MemoryExtractor
from src.agent_core.memory.infrastructure.reflection import MemoryReflector
from src.agent_core.memory.infrastructure.retrieval import (
    EntityRetriever,
    KeywordRetriever,
    RetrieverConfig,
    VectorRetriever,
    reciprocal_rank_fusion,
)
from src.agent_core.memory.types import MemoryItem, RetrievalResult

if TYPE_CHECKING:
    from src.agent_core.memory.domain.ports import EmbeddingStore

logger = get_logger(__name__)

MEMORY_NAMESPACE = "__memory__"


class MemoryApplicationService:
    """记忆应用服务 - 完整功能版

    职责：
    1. 记忆提取和保存（Retain）
    2. 记忆检索（Recall）- 支持三路融合检索
    3. 记忆反思（Reflect）- 衰减和整理
    4. 协调向量存储和数据库
    """

    def __init__(
            self,
            embedding_store: "EmbeddingStore",
            llm_model: str | None = None,
            enable_reflection: bool = True,
            retriever_weights: dict[str, float] | None = None
    ):
        self._store = embedding_store
        self._llm_model = llm_model
        self._enable_reflection = enable_reflection

        self._extractor = MemoryExtractor(llm_model)
        self._reflector = MemoryReflector(llm_model)

        self._retriever_weights = retriever_weights or {
            "vector": 1.0,
            "keyword": 0.8,
            "entity": 0.6
        }

    async def retain(
            self,
            messages: list[dict],
            user_id: str | None = None,
            conversation_id: int | None = None,
    ) -> list[DomainMemory]:
        """从对话中提取并保存记忆（Retain 操作）"""
        # 1. 提取记忆
        extracted = await self._extractor.extract(messages)
        if not extracted:
            return []

        # 2. 保存记忆
        saved = []
        async with async_session() as db:
            repo = MemoryRepositoryImpl(db)
            for item in extracted:
                # 冲突检测
                if self._enable_reflection:
                    conflict_result = await self._reflector.check_and_handle_conflict(
                        new_content=item.content,
                        new_memory_type=item.memory_type,
                        user_id=user_id,
                        db=db
                    )
                    if conflict_result.get("action") == "skip":
                        logger.info(f"[Retain] 跳过重复记忆")
                        continue
                    supersede_id = conflict_result.get("supersede_id")
                else:
                    supersede_id = None

                # 构建元数据
                metadata = {
                    "conversation_id": conversation_id,
                    "source_type": "conversation",
                }

                # 转换实体信息
                entity_infos = [
                    EntityInfo(
                        name=e.name,
                        entity_type=e.entity_type,
                        description=e.description,  # 传递 description
                        relation_type="context",  # 默认为 context
                    )
                    for e in item.entities
                ]

                # 创建领域对象
                memory = DomainMemory.create(
                    user_id=user_id,
                    content=item.content,
                    memory_type=item.memory_type,
                    confidence=item.confidence,
                    importance=item.importance,
                    entity_infos=entity_infos,  # 传递 EntityInfo
                    metadata=metadata
                )

                # 处理替代关系
                if supersede_id:
                    old_memory = await repo.find_by_id(supersede_id)
                    if old_memory:
                        memory.version = old_memory.version + 1
                        memory.metadata["parent_id"] = supersede_id
                        old_memory.supersede_by(memory)
                        await repo.save(old_memory)

                # 保存记忆
                saved_memory = await repo.save(memory)
                saved.append(saved_memory)

                # 异步存储向量
                await self._store_vector(saved_memory)

        logger.info(f"[Retain] 提取并保存 {len(saved)} 条记忆")
        return saved

    async def recall(
            self,
            query: str,
            user_id: str | None = None,
            top_k: int = 5,
            use_fusion: bool = True,
    ) -> list[MemoryItem]:
        """检索相关记忆（Recall 操作）"""
        if use_fusion:
            results = await self._recall_with_fusion(query, user_id, top_k)
        else:
            results = await self._recall_vector_only(query, user_id, top_k)

        # 更新访问统计
        await self._update_access(results)

        return [
            MemoryItem(
                memory_id=r.memory_id,
                content=r.content,
                memory_type=r.memory_type,
                score=r.score,
                confidence=r.confidence,
                importance=r.importance,
                metadata=r.metadata
            )
            for r in results
        ]

    async def _recall_with_fusion(
            self,
            query: str,
            user_id: str | None,
            top_k: int,
    ) -> list[RetrievalResult]:
        """多路检索融合（并发执行）"""

        async def _vector_search():
            retriever = VectorRetriever(
                self._store,
                RetrieverConfig(weight=self._retriever_weights.get("vector", 1.0))
            )
            return await retriever.search(
                query=query,
                user_id=user_id,
                top_k=top_k * 2
            )

        async def _keyword_search():
            async with async_session() as db:
                retriever = KeywordRetriever(
                    db,
                    RetrieverConfig(weight=self._retriever_weights.get("keyword", 0.8))
                )
                return await retriever.search(
                    query=query,
                    user_id=user_id,
                    top_k=top_k * 2
                )

        async def _entity_search():
            async with async_session() as db:
                retriever = EntityRetriever(
                    db,
                    RetrieverConfig(weight=self._retriever_weights.get("entity", 0.6))
                )
                return await retriever.search(
                    query=query,
                    user_id=user_id,
                    top_k=top_k * 2
                )

        # 并发执行三路检索
        vector_results, keyword_results, entity_results = await asyncio.gather(
            _vector_search(),
            _keyword_search(),
            _entity_search()
        )

        all_results = [vector_results, keyword_results, entity_results]
        weights = [
            self._retriever_weights.get("vector", 1.0),
            self._retriever_weights.get("keyword", 0.8),
            self._retriever_weights.get("entity", 0.6)
        ]

        # RRF融合
        fused = reciprocal_rank_fusion(
            results_list=all_results,
            weights=weights,
            top_k=top_k
        )

        logger.info(f"[Recall] 融合检索返回 {len(fused)} 条结果")
        return fused

    async def _recall_vector_only(
            self,
            query: str,
            user_id: str | None,
            top_k: int
    ) -> list[RetrievalResult]:
        """仅向量检索"""
        retriever = VectorRetriever(self._store)
        return await retriever.search(
            query=query,
            user_id=user_id,
            top_k=top_k
        )

    async def _update_access(self, results: list[RetrievalResult]):
        """批量更新访问记录"""
        if not results:
            return

        memory_ids = [r.memory_id for r in results]
        async with async_session() as db:
            from src.agent_core.memory.infrastructure.persistence import MemoryRepo
            repo = MemoryRepo(db)
            await repo.update_access_batch(memory_ids)

    async def _store_vector(self, memory: DomainMemory) -> bool:
        """异步存储向量"""
        metadata = {
            "namespace": MEMORY_NAMESPACE,
            "memory_type": memory.memory_type,
            "memory_id": memory.memory_id,
            "confidence": memory.confidence.value,
            "importance": memory.importance.value,
        }
        if memory.user_id is not None:
            metadata["user_id"] = memory.user_id

        try:
            await self._store.store(
                id=memory.memory_id,
                text=memory.content,
                metadata=metadata
            )
            return True
        except Exception as e:
            logger.error(f"[StoreVector] 向量存储失败: {memory.memory_id}, error: {e}")
            return False

    async def reflect(self) -> dict:
        """反思操作：衰减、整理记忆"""
        async with async_session() as db:
            decayed_count = await self._reflector.decay_memories(db)

        return {
            "decayed_count": decayed_count
        }

    async def forget(self, memory_id: str) -> bool:
        """删除记忆"""
        async with async_session() as db:
            repo = MemoryRepositoryImpl(db)
            success = await repo.delete(memory_id)

        if success:
            await self._store.delete(memory_id)
            logger.info(f"[Forget] 删除记忆: {memory_id}")

        return success


# ========== 模块级单例 ==========

_memory_service: MemoryApplicationService | None = None


def get_memory_service() -> MemoryApplicationService:
    """获取记忆服务（模块级单例）"""
    global _memory_service
    if _memory_service is None:
        from src._infrastructure.config import get_settings
        from src._infrastructure.embedding.registry import EmbedderRegistry
        from src._infrastructure.embedding.infrastructure.persistence.vector_store import get_vector_store
        from src.agent_core.memory.infrastructure.adapters import KBEmbeddingAdapter

        settings = get_settings()
        MEMORY_COLLECTION = "memory"

        vector_store = get_vector_store(collection_name=MEMORY_COLLECTION)
        embedder = EmbedderRegistry.get(settings.embedding_model)
        adapter = KBEmbeddingAdapter(vector_store=vector_store, embedder=embedder)

        _memory_service = MemoryApplicationService(
            embedding_store=adapter,
            llm_model=settings.llm_model
        )
    return _memory_service
