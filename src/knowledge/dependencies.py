"""Knowledge 模块的依赖注入"""
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from .application.knowledge_service import KnowledgeBaseService
from .infrastructure.engine.pipeline import IngestionPipeline
from .infrastructure.persistence import KnowledgeBaseRepo, DocumentRepo
from .._infrastructure.embedding import VectorStore
from .._interfaces.api.dependencies import get_vector_store
from .._infrastructure.database import get_async_session


async def get_kb_service(
        db: AsyncSession = Depends(get_async_session),
        vector_store: VectorStore = Depends(get_vector_store),
) -> KnowledgeBaseService:
    kb_repo = KnowledgeBaseRepo(db)
    doc_repo = DocumentRepo(db)
    pipeline = IngestionPipeline(vector_store=vector_store)
    return KnowledgeBaseService(kb_repo=kb_repo, doc_repo=doc_repo, pipeline=pipeline)
