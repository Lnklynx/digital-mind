from __future__ import annotations

from datetime import datetime
from typing import List, Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select, update

from src._infrastructure.database import async_session
from src.conversation.infrastructure.persistence.models import Message


class MessageRepo:
    def __init__(self, db: AsyncSession | None = None):
        self._db = db

    async def create(self, message: Message) -> Message:
        if self._db:
            self._db.add(message)
            await self._db.flush()
            await self._db.refresh(message)
            return message

        async with async_session() as session:
            session.add(message)
            await session.commit()
            await session.refresh(message)
            return message

    async def create_batch(self, messages: List[Message]) -> List[Message]:
        if self._db:
            for msg in messages:
                self._db.add(msg)
            await self._db.flush()
            for msg in messages:
                await self._db.refresh(msg)
            return messages

        async with async_session() as session:
            for msg in messages:
                session.add(msg)
            await session.commit()
            for msg in messages:
                await session.refresh(msg)
            return messages

    async def list_by_conversation(
            self,
            conversation_id: str,
            include_compressed: bool = True,
    ) -> Sequence[Message]:
        query = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.is_deleted == False,
        )
        if not include_compressed:
            query = query.where(Message.compressed == False)
        query = query.order_by(Message.created_at)

        if self._db:
            result = await self._db.execute(query)
            return result.scalars().all()

        async with async_session() as session:
            result = await session.execute(query)
            return result.scalars().all()

    async def mark_compressed(self, message_ids: List[int]) -> int:
        if not message_ids:
            return 0
        stmt = update(Message) \
            .where(Message.id.in_(message_ids)) \
            .values(compressed=True)

        if self._db:
            result = await self._db.execute(stmt)
            return result.rowcount

        async with async_session() as session:
            result = await session.execute(stmt)
            return result.rowcount

    async def list_since(
            self,
            conversation_id: str,
            since: datetime,
    ) -> Sequence[Message]:
        """获取指定时间之后的消息

        Args:
            conversation_id: 会话ID
            since: 起始时间（不包含）
        """
        query = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.is_deleted == False,
            Message.created_at > since,
        ).order_by(Message.created_at)

        if self._db:
            result = await self._db.execute(query)
            return result.scalars().all()

        async with async_session() as session:
            result = await session.execute(query)
            return result.scalars().all()

    async def list_by_task(self, task_id: str) -> Sequence[Message]:
        """获取指定任务的所有消息

        Args:
            task_id: 任务ID
        """
        query = select(Message).where(
            Message.task_id == task_id,
            Message.is_deleted == False,
        ).order_by(Message.created_at)

        if self._db:
            result = await self._db.execute(query)
            return result.scalars().all()

        async with async_session() as session:
            result = await session.execute(query)
            return result.scalars().all()


# 全局单例
message_repo = MessageRepo()
