"""会话 Repository"""
from __future__ import annotations

from typing import Optional, Sequence

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src.conversation.infrastructure.persistence.models import Conversation


class ConversationRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_uid(self, conversation_uid: str) -> Optional[Conversation]:
        result = await self.db.execute(
            select(Conversation).where(
                Conversation.conversation_uid == conversation_uid,
                Conversation.is_deleted == False,
            )
        )
        return result.scalar_one_or_none()

    async def create(self, conversation: Conversation) -> Conversation:
        self.db.add(conversation)
        await self.db.flush()
        await self.db.refresh(conversation)
        return conversation

    async def update(self, conversation: Conversation) -> Conversation:
        self.db.add(conversation)
        await self.db.flush()
        await self.db.refresh(conversation)
        return conversation

    async def list_all(self) -> Sequence[Conversation]:
        result = await self.db.execute(
            select(Conversation)
            .where(Conversation.is_deleted == False)
            .order_by(desc(Conversation.created_at))
        )
        return result.scalars().all()

    async def soft_delete(self, conversation: Conversation) -> None:
        conversation.is_deleted = True
        self.db.add(conversation)
        await self.db.flush()

