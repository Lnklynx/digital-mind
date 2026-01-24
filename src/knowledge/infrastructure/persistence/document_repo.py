"""文档 Repository"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from .models import Document, DocumentChunk


class DocumentRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_uid(self, document_uid: str) -> Optional[Document]:
        result = await self.db.execute(
            select(Document)
            .where(Document.document_uid == document_uid)
            .where(Document.is_deleted == False)
        )
        return result.scalar_one_or_none()

    async def get_by_name_and_kb(self, kb_id: int, name: str) -> Optional[Document]:
        """根据 kb_id 和 name 精确查询（取最新一条）"""
        result = await self.db.execute(
            select(Document)
            .where(Document.kb_id == kb_id)
            .where(Document.name == name)
            .where(Document.is_deleted == False)
            .order_by(desc(Document.id))
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_file_hashes_by_kb(self, kb_id: int) -> dict[str, str]:
        """获取 kb 下所有文件的 hash（只查询必要字段）"""
        result = await self.db.execute(
            select(Document.name, Document.extra)
            .where(Document.kb_id == kb_id)
            .where(Document.is_deleted == False)
            .where(Document.status == "active")
        )
        return {
            row.name: (row.extra or {}).get("file_hash", "")
            for row in result
        }

    async def create(self, doc: Document) -> Document:
        self.db.add(doc)
        await self.db.flush()
        await self.db.refresh(doc)
        return doc

    async def update(self, doc: Document) -> Document:
        self.db.add(doc)
        await self.db.flush()
        await self.db.refresh(doc)
        return doc

    async def soft_delete(self, doc: Document) -> None:
        doc.is_deleted = True
        self.db.add(doc)
        await self.db.flush()

    async def list_by_kb(self, kb_id: int) -> List[Document]:
        result = await self.db.execute(
            select(Document)
            .where(Document.kb_id == kb_id)
            .where(Document.is_deleted == False)
            .order_by(desc(Document.created_at))
        )
        return list(result.scalars().all())

    async def get_chunks(self, document_id: int) -> List[DocumentChunk]:
        result = await self.db.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .where(DocumentChunk.is_deleted == False)
            .order_by(DocumentChunk.chunk_index)
        )
        return list(result.scalars().all())

    async def create_chunk(self, chunk: DocumentChunk) -> DocumentChunk:
        self.db.add(chunk)
        await self.db.flush()
        return chunk

    async def soft_delete_chunks(self, document_id: int) -> None:
        result = await self.db.execute(
            select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        chunks = result.scalars().all()
        for chunk in chunks:
            chunk.is_deleted = True
            self.db.add(chunk)
        await self.db.flush()

