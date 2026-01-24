from __future__ import annotations

from typing import Dict, Any, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from ..domain.types import EngineConfig, KBEngineContext
from ..infrastructure.engine.pipeline import IngestionPipeline
from ..infrastructure.persistence import KnowledgeBaseRepo, DocumentRepo
from ..infrastructure.persistence.models import KnowledgeBase, KnowledgeBaseType, Document, DocumentChunk
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

# 系统内置知识库配置
SYSTEM_KB_NAME = "我的知识库"
SYSTEM_KB_DESCRIPTION = "个人知识库"


class KnowledgeBaseService:
    def __init__(
            self,
            kb_repo: KnowledgeBaseRepo,
            doc_repo: DocumentRepo,
            pipeline: Optional[IngestionPipeline] = None,
    ):
        self.kb_repo = kb_repo
        self.doc_repo = doc_repo
        self.pipeline = pipeline

    async def create_knowledge_base(
            self,
            name: str,
            description: Optional[str] = None,
            kb_type: KnowledgeBaseType = KnowledgeBaseType.GENERAL,
            engine_config: Optional[Dict[str, Any]] = None,
            user_id: Optional[int] = None,
    ) -> KnowledgeBase:
        """创建新的知识库（禁止用户创建 SYSTEM 类型）"""
        if kb_type == KnowledgeBaseType.SYSTEM:
            raise ValueError("SYSTEM 类型知识库仅支持系统创建")

        final_config = engine_config if engine_config else EngineConfig().to_dict()

        kb = KnowledgeBase(
            name=name,
            description=description,
            kb_type=kb_type,
            engine_config=final_config,
            user_id=user_id,
            extra={},
        )
        kb = await self.kb_repo.create(kb)
        logger.info(f"Created knowledge base: {kb.name} ({kb.kb_uid})")
        return kb

    async def get_knowledge_base(self, kb_uid: str) -> Optional[KnowledgeBase]:
        """获取知识库详情"""
        return await self.kb_repo.get_by_uid(kb_uid)

    async def list_knowledge_bases(
            self, user_id: Optional[int] = None, limit: int = 100, offset: int = 0
    ) -> List[KnowledgeBase]:
        """列出知识库"""
        return await self.kb_repo.list_all(user_id=user_id, limit=limit, offset=offset)

    async def get_or_create_system_kb(
            self, user_id: int, name: str = SYSTEM_KB_NAME, description: str = SYSTEM_KB_DESCRIPTION
    ) -> KnowledgeBase:
        """获取或创建用户的系统知识库"""
        kb = await self.kb_repo.get_by_type_user_and_name(KnowledgeBaseType.SYSTEM, user_id, name)
        if kb:
            return kb

        kb = KnowledgeBase(
            name=name,
            description=description,
            kb_type=KnowledgeBaseType.SYSTEM,
            engine_config=EngineConfig().to_dict(),
            user_id=user_id,
            extra={},
        )
        kb = await self.kb_repo.create(kb)
        logger.info(f"Created system knowledge base '{name}' for user {user_id}: {kb.kb_uid}")
        return kb

    async def update_knowledge_base(
            self, kb_uid: str, data: Dict[str, Any]
    ) -> Optional[KnowledgeBase]:
        """更新知识库信息"""
        kb = await self.kb_repo.get_by_uid(kb_uid)
        if not kb:
            return None

        for key, value in data.items():
            if hasattr(kb, key):
                setattr(kb, key, value)

        return await self.kb_repo.update(kb)

    async def delete_knowledge_base(self, kb_uid: str) -> bool:
        """删除知识库"""
        kb = await self.kb_repo.get_by_uid(kb_uid)
        if not kb:
            return False

        # 解除关联文档
        docs = await self.doc_repo.list_by_kb(kb.id)
        for doc in docs:
            doc.kb_id = None
            await self.doc_repo.update(doc)

        await self.kb_repo.delete(kb)
        return True

    async def get_kb_documents(self, kb_uid: str) -> List[Document]:
        """获取知识库下的所有文档"""
        kb = await self.kb_repo.get_by_uid(kb_uid)
        if not kb:
            return []
        return await self.doc_repo.list_by_kb(kb.id)

    async def process_and_add_document(
            self,
            kb_uid: str,
            name: str,
            source_type: str,
            content: str,
            source: Optional[str] = None,
    ) -> Tuple[Optional[Document], int]:
        """处理新文档并添加到知识库"""
        if not self.pipeline:
            raise RuntimeError("IngestionPipeline not initialized")

        kb = await self.kb_repo.get_by_uid(kb_uid)
        if not kb:
            return None, 0

        # 创建文档
        doc = Document(
            name=name,
            source_type=source_type,
            source=source,
            content=content,
            kb_id=kb.id,
            user_id=kb.user_id,
            extra={},
        )
        doc = await self.doc_repo.create(doc)

        # 构建引擎上下文并处理
        config = EngineConfig.from_kb(kb)
        ctx = KBEngineContext(
            config=config, kb_uid=kb.kb_uid, vector_store=self.pipeline.vector_store
        )

        try:
            processed_chunks = self.pipeline.run(
                text=content,
                ctx=ctx,
                document_uid=doc.document_uid,
                doc_name=doc.name,
            )
        except Exception as e:
            logger.error(f"Pipeline execution failed: {e}")
            raise

        # 保存 Chunk 记录
        for pc in processed_chunks:
            chunk = DocumentChunk(
                document_id=doc.id,
                chunk_index=pc.index,
                chunk_uid=pc.uid,
                content=pc.content,
                modality="text",
                extra=pc.metadata,
            )
            await self.doc_repo.create_chunk(chunk)

        return doc, len(processed_chunks)

    async def get_document(self, document_uid: str) -> Optional[Document]:
        """根据 document_uid 获取文档详情"""
        return await self.doc_repo.get_by_uid(document_uid)

    async def get_document_chunks(self, document_id: int) -> List[DocumentChunk]:
        """获取文档的所有分块"""
        return await self.doc_repo.get_chunks(document_id)

    async def update_document(self, doc: Document) -> Document:
        """更新文档"""
        return await self.doc_repo.update(doc)

    async def delete_document(self, document_uid: str) -> bool:
        """删除文档（包括向量数据）"""
        doc = await self.doc_repo.get_by_uid(document_uid)
        if not doc:
            return False

        # 物理删除向量
        if self.pipeline:
            self.pipeline.cleanup(document_uid)

        # 逻辑删除 Chunks 和 Document
        await self.doc_repo.soft_delete_chunks(doc.id)
        await self.doc_repo.soft_delete(doc)
        return True


def create_kb_service(db: AsyncSession, vector_store) -> KnowledgeBaseService:
    """工厂函数：创建 KnowledgeBaseService 实例"""
    kb_repo = KnowledgeBaseRepo(db)
    doc_repo = DocumentRepo(db)
    pipeline = IngestionPipeline(vector_store=vector_store)
    return KnowledgeBaseService(kb_repo=kb_repo, doc_repo=doc_repo, pipeline=pipeline)
