"""向量存储适配器"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger
from ...types import MemoryItem

if TYPE_CHECKING:
    from src._infrastructure.embedding.infrastructure.embedder_impl import BaseEmbedder
    from src._infrastructure.embedding.infrastructure.persistence.vector_store import (
        VectorStore,
    )

logger = get_logger(__name__)

_executor = ThreadPoolExecutor(max_workers=4)


class KBEmbeddingAdapter:
    """基于知识库模块的向量存储适配器（异步）"""

    DEFAULT_COLLECTION = "memory"

    def __init__(
        self,
        vector_store: "VectorStore",
        embedder: "BaseEmbedder",
        collection_name: str | None = None,
    ):
        self._store = vector_store
        self._embedder = embedder
        self._collection_name = collection_name or self.DEFAULT_COLLECTION

    async def store(self, id: str, text: str, metadata: dict) -> None:
        loop = asyncio.get_event_loop()
        embedding = await loop.run_in_executor(
            _executor, self._embedder.embed_text, text
        )
        collection_name = self._collection_name
        await loop.run_in_executor(
            _executor,
            lambda: self._store.add_documents(
                ids=[id],
                embeddings=[embedding],
                documents=[text],
                metadatas=[metadata],
                collection_name=collection_name,
            )
        )
        logger.info(f"[KBEmbeddingAdapter] 存储向量: {id}")

    async def store_batch(self, items: list[tuple[str, str, dict]]) -> None:
        if not items:
            return
        loop = asyncio.get_event_loop()
        ids, texts, metadatas = zip(*items)
        embeddings = await loop.run_in_executor(
            _executor, self._embedder.embed_batch, list(texts)
        )
        collection_name = self._collection_name
        await loop.run_in_executor(
            _executor,
            lambda: self._store.add_documents(
                ids=list(ids),
                embeddings=embeddings,
                documents=list(texts),
                metadatas=list(metadatas),
                collection_name=collection_name,
            )
        )
        logger.info(f"[KBEmbeddingAdapter] 批量存储 {len(items)} 个向量")

    async def search(
            self,
            query: str,
            top_k: int = 5,
            where: dict | None = None,
    ) -> list[MemoryItem]:
        loop = asyncio.get_event_loop()
        query_embedding = await loop.run_in_executor(
            _executor, self._embedder.embed_text, query
        )
        collection_name = self._collection_name
        results = await loop.run_in_executor(
            _executor,
            lambda: self._store.search(
                query_embedding=query_embedding,
                collection_name=collection_name,
                top_k=top_k,
                where=where,
            )
        )

        items = []
        ids = results.get("ids", [[]])[0]
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for i in range(len(ids)):
            score = 1.0 - distances[i] if i < len(distances) else 0.0
            meta = metadatas[i] if i < len(metadatas) else {}

            items.append(MemoryItem(
                memory_id=meta.get("memory_id", ids[i]),
                content=documents[i] if i < len(documents) else "",
                memory_type=meta.get("memory_type", "world"),
                score=score,
                confidence=float(meta.get("confidence", 1.0)),
                importance=float(meta.get("importance", 0.5)),
                metadata=meta,
            ))

        return items

    async def delete(self, id: str) -> bool:
        try:
            loop = asyncio.get_event_loop()
            collection_name = self._collection_name
            await loop.run_in_executor(
                _executor, lambda: self._store.delete_by_ids([id], collection_name=collection_name)
            )
            logger.info(f"[KBEmbeddingAdapter] 删除向量: {id}")
            return True
        except Exception as e:
            logger.error(f"[KBEmbeddingAdapter] 删除失败: {e}")
            return False

    async def delete_batch(self, ids: list[str]) -> bool:
        if not ids:
            return True
        try:
            loop = asyncio.get_event_loop()
            collection_name = self._collection_name
            await loop.run_in_executor(
                _executor, lambda: self._store.delete_by_ids(ids, collection_name=collection_name)
            )
            logger.info(f"[KBEmbeddingAdapter] 批量删除 {len(ids)} 个向量")
            return True
        except Exception as e:
            logger.error(f"[KBEmbeddingAdapter] 批量删除失败: {e}")
            return False
