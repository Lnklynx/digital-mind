from __future__ import annotations

from typing import List

from src._interfaces.api.dependencies import get_vector_store
from ...domain.types import RetrievalResult, EngineConfig
from ..persistence.models import KnowledgeBase
from src._infrastructure.embedding.infrastructure.persistence.vector_store import VectorStore
from src._infrastructure.embedding.registry import EmbedderRegistry
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class KnowledgeRetrievalService:
    """知识库检索服务"""

    def __init__(self, vector_store: VectorStore):
        self.vector_store = vector_store

    async def search(
            self,
            query: str,
            kb_uids: List[str] | None = None,
            doc_uids: List[str] | None = None,
            top_k: int = 5,
            score_threshold: float = 0.0
    ) -> List[RetrievalResult]:
        """通用检索方法"""

        # 按文档检索：需要先找到文档所属 KB
        if doc_uids:
            return await self._search_by_docs(query, doc_uids, top_k, score_threshold)

        # 按 KB 检索或全局检索
        target_kbs = await self._resolve_target_kbs(kb_uids)
        if not target_kbs:
            logger.warning("[Retrieval] No knowledge bases found")
            return []

        return await self._search_across_kbs(query, target_kbs, top_k, score_threshold)

    async def _resolve_target_kbs(self, kb_uids: List[str] | None) -> List[KnowledgeBase]:
        """解析目标 KB 列表"""
        from src._infrastructure.database import async_session
        from src.knowledge.infrastructure.persistence import KnowledgeBaseRepo

        async with async_session() as db:
            repo = KnowledgeBaseRepo(db)
            if kb_uids:
                kbs = []
                for uid in kb_uids:
                    kb = await repo.get_by_uid(uid)
                    if kb:
                        kbs.append(kb)
                return kbs
            else:
                # 全局检索：获取所有 KB
                return await repo.list_all(limit=100)

    async def _search_across_kbs(
            self,
            query: str,
            kbs: List[KnowledgeBase],
            top_k: int,
            score_threshold: float
    ) -> List[RetrievalResult]:
        """跨多个 KB 检索并合并结果"""
        all_results = []

        for kb in kbs:
            config = EngineConfig.from_kb(kb)
            collection_name = config.collection_name or f"kb_{kb.kb_uid}"

            # 检查 collection 是否存在
            try:
                info = self.vector_store.get_collection_info(collection_name)
                if info.get("count", 0) == 0:
                    continue
            except Exception:
                continue

            embedder = EmbedderRegistry.get(config.embedding_model, config.embedding_model_dir)

            try:
                query_embedding = embedder.embed_text(query)
                results = self.vector_store.search(
                    query_embedding=query_embedding,
                    top_k=top_k,
                    collection_name=collection_name
                )
                all_results.extend(self._parse_results(results, score_threshold, top_k))
            except Exception as e:
                logger.warning(f"[Retrieval] Search failed for kb={kb.kb_uid}: {e}")
                continue

        # 合并排序
        all_results.sort(key=lambda x: x.score, reverse=True)
        return all_results[:top_k]

    async def _search_by_docs(
            self,
            query: str,
            doc_uids: List[str],
            top_k: int,
            score_threshold: float
    ) -> List[RetrievalResult]:
        """按文档 UID 检索（需要找到文档所属 KB）"""
        from src._infrastructure.database import async_session
        from src.knowledge.infrastructure.persistence import DocumentRepo
        from src.knowledge.infrastructure.persistence import KnowledgeBaseRepo

        async with async_session() as db:
            doc_repo = DocumentRepo(db)
            kb_repo = KnowledgeBaseRepo(db)

            # 按 KB 分组文档
            kb_docs_map: dict[int, List[str]] = {}
            for doc_uid in doc_uids:
                doc = await doc_repo.get_by_uid(doc_uid)
                if doc and doc.kb_id:
                    kb_docs_map.setdefault(doc.kb_id, []).append(doc_uid)

            all_results = []
            for kb_id, uids in kb_docs_map.items():
                kb = await kb_repo.get_by_id(kb_id)
                if not kb:
                    continue

                config = EngineConfig.from_kb(kb)
                collection_name = config.collection_name or f"kb_{kb.kb_uid}"
                embedder = EmbedderRegistry.get(config.embedding_model, config.embedding_model_dir)

                try:
                    query_embedding = embedder.embed_text(query)
                    where_filter = {"document_uid": uids[0]} if len(uids) == 1 else {"document_uid": {"$in": uids}}

                    results = self.vector_store.search(
                        query_embedding=query_embedding,
                        top_k=top_k,
                        where=where_filter,
                        collection_name=collection_name
                    )
                    all_results.extend(self._parse_results(results, score_threshold, top_k))
                except Exception as e:
                    logger.warning(f"[Retrieval] Search failed for docs in kb={kb.kb_uid}: {e}")
                    continue

            all_results.sort(key=lambda x: x.score, reverse=True)
            return all_results[:top_k]

    def _parse_results(self, results: dict, score_threshold: float, top_k: int) -> List[RetrievalResult]:
        """解析向量检索结果"""
        ids = results.get("ids", [[]])[0]
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        parsed = []
        for i in range(len(ids)):
            score = 1.0 - distances[i]
            if score < score_threshold:
                continue
            meta = metadatas[i] if i < len(metadatas) else {}
            parsed.append(RetrievalResult(
                content=documents[i],
                score=score,
                metadata=meta,
                document_uid=meta.get("document_uid", ""),
                chunk_uid=ids[i],
                kb_uid=meta.get("kb_uid", "")
            ))

        return parsed


_retrieval_service: KnowledgeRetrievalService | None = None


def get_retrieval_service() -> KnowledgeRetrievalService:
    """获取检索服务（进程单例）"""
    global _retrieval_service
    if _retrieval_service is None:
        vs = get_vector_store()
        _retrieval_service = KnowledgeRetrievalService(vector_store=vs)
    return _retrieval_service
