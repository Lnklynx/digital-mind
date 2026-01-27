from __future__ import annotations

from typing import Optional, Sequence

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src._infrastructure.database import async_session
from src.conversation.infrastructure.persistence.models import Conversation


class ConversationRepo:
    def __init__(self, db: AsyncSession | None = None):
        self._db = db

    async def get_by_id(self, conversation_id: str) -> Optional[Conversation]:
        stmt = select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.is_deleted == False,
        )
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()

        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def create(self, conversation: Conversation) -> Conversation:
        if self._db:
            self._db.add(conversation)
            await self._db.flush()
            await self._db.refresh(conversation)
            return conversation

        async with async_session() as session:
            session.add(conversation)
            await session.commit()
            await session.refresh(conversation)
            return conversation

    async def update(self, conversation: Conversation) -> Conversation:
        if self._db:
            self._db.add(conversation)
            await self._db.flush()
            await self._db.refresh(conversation)
            return conversation

        async with async_session() as session:
            session.add(conversation)
            await session.commit()
            await session.refresh(conversation)
            return conversation

    async def list_all(self) -> Sequence[Conversation]:
        stmt = select(Conversation) \
            .where(Conversation.is_deleted == False) \
            .order_by(desc(Conversation.created_at))

        if self._db:
            result = await self._db.execute(stmt)
            return result.scalars().all()

        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalars().all()

    async def soft_delete(self, conversation: Conversation) -> None:
        conversation.is_deleted = True
        if self._db:
            self._db.add(conversation)
            await self._db.flush()
            return

        async with async_session() as session:
            session.add(conversation)
            await session.commit()


# 全局单例
conv_repo = ConversationRepo()
