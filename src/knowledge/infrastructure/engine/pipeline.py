from __future__ import annotations

from typing import List, Dict, Any
from dataclasses import dataclass
from uuid import uuid4

from src._infrastructure.embedding.infrastructure.persistence.vector_store import VectorStore
from ...domain.types import KBEngineContext
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ProcessedChunk:
    """处理后的切片数据"""
    uid: str
    index: int
    content: str
    vector: List[float]
    metadata: Dict[str, Any]


class IngestionPipeline:
    """知识库数据摄入管道"""

    def __init__(self, vector_store: VectorStore):
        self.vector_store = vector_store
        logger.info("[IngestionPipeline] Initialized")

    def run(
            self,
            text: str,
            ctx: KBEngineContext,
            document_uid: str,
            doc_name: str,
            extra_meta: Dict[str, Any] = None
    ) -> List[ProcessedChunk]:
        """执行摄入流程
        
        Args:
            text: 文档内容
            ctx: 知识库引擎上下文
            document_uid: 文档 UID
            doc_name: 文档名称
            extra_meta: 额外元数据
        
        Returns:
            处理后的切片列表
        """
        logger.info(f"[IngestionPipeline] Processing doc={document_uid} for kb={ctx.kb_uid}")

        # 1. 分块
        chunks_text = ctx.chunker.chunk(text)
        if not chunks_text:
            logger.warning("[IngestionPipeline] No chunks generated")
            return []
        logger.info(f"[IngestionPipeline] Generated {len(chunks_text)} chunks")

        # 2. 向量化
        logger.info(f"[IngestionPipeline] Embedding {len(chunks_text)} chunks...")
        embeddings = ctx.embedder.embed_batch(chunks_text)

        # 3. 组装数据
        processed_chunks = []
        ids = []
        documents = []
        metadatas = []
        vectors = []

        for i, (chunk_content, vector) in enumerate(zip(chunks_text, embeddings)):
            chunk_uid = uuid4().hex

            meta = {
                "kb_uid": ctx.kb_uid,
                "document_uid": document_uid,
                "chunk_uid": chunk_uid,
                "chunk_index": i,
                "name": doc_name,
            }
            if extra_meta:
                meta.update(extra_meta)

            processed_chunks.append(ProcessedChunk(
                uid=chunk_uid,
                index=i,
                content=chunk_content,
                vector=vector,
                metadata=meta
            ))

            ids.append(chunk_uid)
            documents.append(chunk_content)
            metadatas.append(meta)
            vectors.append(vector)

        # 4. 写入向量库
        collection_name = ctx.collection_name
        logger.info(f"[IngestionPipeline] Writing to collection '{collection_name}'...")

        try:
            self.vector_store.add_documents(
                ids=ids,
                embeddings=vectors,
                documents=documents,
                metadatas=metadatas,
                collection_name=collection_name
            )
        except Exception as e:
            logger.error(f"[IngestionPipeline] Vector store write failed: {e}")
            raise

        return processed_chunks

    def cleanup(self, document_uid: str):
        """清理文档的向量数据"""
        logger.info(f"[IngestionPipeline] Cleaning up vectors for doc={document_uid}")
        self.vector_store.delete_by_document_uid(document_uid)


_pipeline_instance: IngestionPipeline | None = None


def get_ingestion_pipeline() -> IngestionPipeline:
    """获取摄入管道（进程单例）"""
    global _pipeline_instance
    if _pipeline_instance is None:
        from ...interfaces.api.dependencies import get_vector_store
        _pipeline_instance = IngestionPipeline(vector_store=get_vector_store())
    return _pipeline_instance
