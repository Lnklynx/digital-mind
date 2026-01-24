"""消息 Repository"""
from __future__ import annotations

from typing import List, Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select, update

from src.conversation.infrastructure.persistence.models import Message


class MessageRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, message: Message) -> Message:
        self.db.add(message)
        await self.db.flush()
        await self.db.refresh(message)
        return message

    async def create_batch(self, messages: List[Message]) -> List[Message]:
        for msg in messages:
            self.db.add(msg)
        await self.db.flush()
        for msg in messages:
            await self.db.refresh(msg)
        return messages

    async def list_by_conversation(
            self,
            conversation_id: int,
            include_compressed: bool = True,
    ) -> Sequence[Message]:
        """获取会话消息列表
        
        Args:
            conversation_id: 会话ID
            include_compressed: 是否包含已压缩的消息，默认 True
                - True: 返回所有消息（用于 API 展示完整历史）
                - False: 只返回未压缩的消息（用于 Agent 上下文构建）
        """
        query = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.is_deleted == False,
        )
        if not include_compressed:
            query = query.where(Message.compressed == False)
        query = query.order_by(Message.created_at)
        result = await self.db.execute(query)
        return result.scalars().all()

    async def mark_compressed(self, message_ids: List[int]) -> int:
        """批量标记消息为已压缩
        
        Args:
            message_ids: 要标记的消息ID列表
            
        Returns:
            更新的行数
        """
        if not message_ids:
            return 0
        result = await self.db.execute(
            update(Message)
            .where(Message.id.in_(message_ids))
            .values(compressed=True)
        )
        return result.rowcount

