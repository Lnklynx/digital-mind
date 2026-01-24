"""知识库 Repository"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from .models import KnowledgeBase, KnowledgeBaseType


class KnowledgeBaseRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_uid(self, kb_uid: str) -> Optional[KnowledgeBase]:
        result = await self.db.execute(
            select(KnowledgeBase).where(KnowledgeBase.kb_uid == kb_uid)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, kb_id: int) -> Optional[KnowledgeBase]:
        result = await self.db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        )
        return result.scalar_one_or_none()

    async def get_by_type_user_and_name(
        self, kb_type: KnowledgeBaseType, user_id: int, name: str
    ) -> Optional[KnowledgeBase]:
        """按类型、用户和名称获取知识库"""
        result = await self.db.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.kb_type == kb_type,
                KnowledgeBase.user_id == user_id,
                KnowledgeBase.name == name,
            )
        )
        return result.scalar_one_or_none()

    async def create(self, kb: KnowledgeBase) -> KnowledgeBase:
        self.db.add(kb)
        await self.db.flush()
        await self.db.refresh(kb)
        return kb

    async def update(self, kb: KnowledgeBase) -> KnowledgeBase:
        self.db.add(kb)
        await self.db.flush()
        await self.db.refresh(kb)
        return kb

    async def delete(self, kb: KnowledgeBase) -> None:
        await self.db.delete(kb)
        await self.db.flush()

    async def list_all(
        self, user_id: Optional[int] = None, limit: int = 100, offset: int = 0
    ) -> List[KnowledgeBase]:
        query = select(KnowledgeBase)
        if user_id:
            query = query.where(KnowledgeBase.user_id == user_id)
        query = query.order_by(desc(KnowledgeBase.created_at)).offset(offset).limit(limit)
        result = await self.db.execute(query)
        return list(result.scalars().all())

