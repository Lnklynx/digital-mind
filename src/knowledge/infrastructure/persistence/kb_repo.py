"""知识库 Repository"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src._infrastructure.database import async_session
from .models import KnowledgeBase, KnowledgeBaseType


class KnowledgeBaseRepo:
    def __init__(self, db: AsyncSession | None = None):
        self._db = db

    async def get_by_id(self, kb_id: str) -> Optional[KnowledgeBase]:
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.kb_id == kb_id,
            KnowledgeBase.is_deleted == False,
        )
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_by_pk(self, id: int) -> Optional[KnowledgeBase]:
        stmt = select(KnowledgeBase).where(KnowledgeBase.id == id)
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_by_type_user_and_name(
            self, kb_type: KnowledgeBaseType, user_id: str | None, name: str
    ) -> Optional[KnowledgeBase]:
        """按类型、用户和名称获取知识库"""
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.kb_type == kb_type,
            KnowledgeBase.user_id == user_id,
            KnowledgeBase.name == name,
            KnowledgeBase.is_deleted == False,
        )
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def create(self, kb: KnowledgeBase) -> KnowledgeBase:
        if self._db:
            self._db.add(kb)
            await self._db.flush()
            await self._db.refresh(kb)
            return kb
            
        async with async_session() as session:
            session.add(kb)
            await session.commit()
            await session.refresh(kb)
            return kb

    async def update(self, kb: KnowledgeBase) -> KnowledgeBase:
        if self._db:
            self._db.add(kb)
            await self._db.flush()
            await self._db.refresh(kb)
            return kb
            
        async with async_session() as session:
            session.add(kb)
            await session.commit()
            await session.refresh(kb)
            return kb

    async def delete(self, kb: KnowledgeBase) -> None:
        if self._db:
            await self._db.delete(kb)
            await self._db.flush()
            return
            
        async with async_session() as session:
            await session.delete(kb)
            await session.commit()

    async def list_all(
            self, user_id: Optional[str] = None, limit: int = 100, offset: int = 0
    ) -> List[KnowledgeBase]:
        query = select(KnowledgeBase).where(KnowledgeBase.is_deleted == False)
        if user_id:
            query = query.where(KnowledgeBase.user_id == user_id)
        query = query.order_by(desc(KnowledgeBase.created_at)).offset(offset).limit(limit)
        
        if self._db:
            result = await self._db.execute(query)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(query)
            return list(result.scalars().all())


# 全局单例
kb_repo = KnowledgeBaseRepo()
