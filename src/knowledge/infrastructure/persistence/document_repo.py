"""文档 Repository"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src._infrastructure.database import async_session
from .models import Document, DocumentChunk


class DocumentRepo:
    def __init__(self, db: AsyncSession | None = None):
        self._db = db

    async def get_by_id(self, document_id: str) -> Optional[Document]:
        stmt = select(Document) \
            .where(Document.document_id == document_id) \
            .where(Document.is_deleted == False)
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_by_name_and_kb(self, kb_id: str, name: str) -> Optional[Document]:
        """根据 kb_id 和 name 精确查询（取最新一条）"""
        stmt = select(Document) \
            .where(Document.kb_id == kb_id) \
            .where(Document.name == name) \
            .where(Document.is_deleted == False) \
            .order_by(desc(Document.id)) \
            .limit(1)
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_file_hashes_by_kb(self, kb_id: str) -> dict[str, str]:
        """获取 kb 下所有文件的 hash（只查询必要字段）"""
        stmt = select(Document.name, Document.extra) \
            .where(Document.kb_id == kb_id) \
            .where(Document.is_deleted == False) \
            .where(Document.status == "active")
        if self._db:
            result = await self._db.execute(stmt)
            return {row.name: (row.extra or {}).get("file_hash", "") for row in result}
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return {row.name: (row.extra or {}).get("file_hash", "") for row in result}

    async def create(self, doc: Document) -> Document:
        if self._db:
            self._db.add(doc)
            await self._db.flush()
            await self._db.refresh(doc)
            return doc
            
        async with async_session() as session:
            session.add(doc)
            await session.commit()
            await session.refresh(doc)
            return doc

    async def update(self, doc: Document) -> Document:
        if self._db:
            self._db.add(doc)
            await self._db.flush()
            await self._db.refresh(doc)
            return doc
            
        async with async_session() as session:
            session.add(doc)
            await session.commit()
            await session.refresh(doc)
            return doc

    async def soft_delete(self, doc: Document) -> None:
        doc.is_deleted = True
        if self._db:
            self._db.add(doc)
            await self._db.flush()
            return
            
        async with async_session() as session:
            session.add(doc)
            await session.commit()

    async def list_by_kb(self, kb_id: str) -> List[Document]:
        stmt = select(Document) \
            .where(Document.kb_id == kb_id) \
            .where(Document.is_deleted == False) \
            .order_by(desc(Document.created_at))
        if self._db:
            result = await self._db.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def get_chunks(self, document_id: str) -> List[DocumentChunk]:
        stmt = select(DocumentChunk) \
            .where(DocumentChunk.document_id == document_id) \
            .where(DocumentChunk.is_deleted == False) \
            .order_by(DocumentChunk.chunk_index)
        if self._db:
            result = await self._db.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def create_chunk(self, chunk: DocumentChunk) -> DocumentChunk:
        if self._db:
            self._db.add(chunk)
            await self._db.flush()
            return chunk
            
        async with async_session() as session:
            session.add(chunk)
            await session.commit()
            return chunk

    async def soft_delete_chunks(self, document_id: str) -> None:
        stmt = select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        if self._db:
            result = await self._db.execute(stmt)
            chunks = result.scalars().all()
            for chunk in chunks:
                chunk.is_deleted = True
                self._db.add(chunk)
            await self._db.flush()
            return
            
        async with async_session() as session:
            result = await session.execute(stmt)
            chunks = result.scalars().all()
            for chunk in chunks:
                chunk.is_deleted = True
                session.add(chunk)
            await session.commit()


# 全局单例
doc_repo = DocumentRepo()

