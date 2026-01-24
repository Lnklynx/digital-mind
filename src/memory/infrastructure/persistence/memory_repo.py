"""记忆数据仓库"""
from __future__ import annotations

from datetime import datetime
from typing import Sequence

from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .models import Memory, MemoryEntity


class MemoryRepo:
    """Memory 数据库操作"""

    def __init__(self, db: AsyncSession):
        self._db = db

    async def create(self, memory: Memory) -> Memory:
        self._db.add(memory)
        await self._db.flush()
        return memory

    async def get_by_uid(self, memory_uid: str) -> Memory | None:
        stmt = select(Memory).where(
            Memory.memory_uid == memory_uid,
            Memory.is_deleted == False,
            Memory.superseded_by == None
        ).options(selectinload(Memory.entity_links))
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(self, memory_id: int) -> Memory | None:
        stmt = select(Memory).where(
            Memory.id == memory_id,
            Memory.is_deleted == False
        )
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
            self,
            user_id: int | None = None,
            memory_type: str | None = None,
            limit: int = 100,
            include_superseded: bool = False
    ) -> Sequence[Memory]:
        stmt = select(Memory).where(Memory.is_deleted == False)

        if not include_superseded:
            stmt = stmt.where(Memory.superseded_by == None)
        if user_id is not None:
            stmt = stmt.where(Memory.user_id == user_id)
        if memory_type:
            stmt = stmt.where(Memory.memory_type == memory_type)

        stmt = stmt.order_by(
            Memory.importance.desc(),
            Memory.created_at.desc()
        ).limit(limit)
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def list_active(
            self,
            user_id: int | None = None,
            min_importance: float = 0.0,
            limit: int = 100,
            time_start: datetime | None = None,
            time_end: datetime | None = None
    ) -> Sequence[Memory]:
        """获取活跃记忆（未被取代、重要性高于阈值）"""
        stmt = select(Memory).where(
            Memory.is_deleted == False,
            Memory.superseded_by == None,
            Memory.importance >= min_importance
        )

        if user_id is not None:
            stmt = stmt.where(Memory.user_id == user_id)
        if time_start is not None:
            stmt = stmt.where(Memory.created_at >= time_start)
        if time_end is not None:
            stmt = stmt.where(Memory.created_at <= time_end)

        stmt = stmt.order_by(
            Memory.importance.desc(),
            Memory.last_accessed_at.desc().nullslast(),
            Memory.created_at.desc()
        ).limit(limit)
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def search_fulltext(
            self,
            query: str,
            user_id: int | None = None,
            top_k: int = 10
    ) -> Sequence[tuple[Memory, float]]:
        """PostgreSQL 全文检索"""
        ts_query = func.plainto_tsquery('simple', query)
        ts_vector = func.to_tsvector('simple', Memory.content)
        rank = func.ts_rank(ts_vector, ts_query)

        stmt = select(Memory, rank.label('rank')).where(
            Memory.is_deleted == False,
            Memory.superseded_by == None,
            ts_vector.op('@@')(ts_query)
        )

        if user_id is not None:
            stmt = stmt.where(Memory.user_id == user_id)

        stmt = stmt.order_by(rank.desc()).limit(top_k)
        result = await self._db.execute(stmt)
        return result.all()

    async def find_similar_by_content(
            self,
            content: str,
            user_id: int | None = None,
            limit: int = 5
    ) -> Sequence[Memory]:
        """基于内容的相似记忆查找（用于冲突检测）"""
        ts_query = func.plainto_tsquery('simple', content)
        ts_vector = func.to_tsvector('simple', Memory.content)

        stmt = select(Memory).where(
            Memory.is_deleted == False,
            Memory.superseded_by == None,
            ts_vector.op('@@')(ts_query)
        )

        if user_id is not None:
            stmt = stmt.where(Memory.user_id == user_id)

        stmt = stmt.limit(limit)
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def update(self, memory: Memory) -> Memory:
        await self._db.flush()
        return memory

    async def update_access(self, memory_uid: str) -> None:
        """更新访问计数和时间（不提交事务）"""
        stmt = select(Memory).where(Memory.memory_uid == memory_uid)
        result = await self._db.execute(stmt)
        memory = result.scalar_one_or_none()
        if memory:
            memory.access_count += 1
            memory.last_accessed_at = datetime.now()

    async def update_access_batch(self, memory_uids: list[str]) -> int:
        """批量更新访问计数和时间"""
        if not memory_uids:
            return 0
        now = datetime.now()
        stmt = text("""
            UPDATE notes_memory 
            SET access_count = access_count + 1,
                last_accessed_at = :now,
                updated_at = :now
            WHERE memory_uid = ANY(:uids)
              AND is_deleted = FALSE
        """)
        result = await self._db.execute(stmt, {"uids": memory_uids, "now": now})
        await self._db.commit()
        return result.rowcount

    async def supersede(self, old_uid: str, new_uid: str) -> None:
        """标记旧记忆被新记忆取代（不提交事务）"""
        stmt = select(Memory).where(Memory.memory_uid == old_uid)
        result = await self._db.execute(stmt)
        memory = result.scalar_one_or_none()
        if memory:
            memory.superseded_by = new_uid

    async def decay_importance(
            self,
            days_threshold: int = 30,
            decay_factor: float = 0.9,
            min_importance: float = 0.1
    ) -> int:
        """衰减长期未访问记忆的重要性"""
        threshold_date = datetime.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        stmt = text("""
            UPDATE notes_memory 
            SET importance = GREATEST(:min_importance, importance * :decay_factor),
                updated_at = NOW()
            WHERE is_deleted = FALSE 
              AND superseded_by IS NULL
              AND (last_accessed_at IS NULL OR last_accessed_at < :threshold_date)
              AND importance > :min_importance
        """)

        result = await self._db.execute(stmt, {
            "min_importance": min_importance,
            "decay_factor": decay_factor,
            "threshold_date": threshold_date
        })
        await self._db.commit()
        return result.rowcount

    async def soft_delete(self, memory: Memory) -> None:
        memory.is_deleted = True

    async def degrade_importance(self, memory_uid: str, factor: float = 0.8) -> bool:
        """降低指定记忆的重要性（不提交事务）"""
        stmt = select(Memory).where(Memory.memory_uid == memory_uid)
        result = await self._db.execute(stmt)
        memory = result.scalar_one_or_none()
        if memory:
            memory.importance = max(0.1, memory.importance * factor)
            return True
        return False

    async def count_by_user(self, user_id: int | None = None) -> int:
        stmt = select(func.count(Memory.id)).where(
            Memory.is_deleted == False,
            Memory.superseded_by == None
        )
        if user_id is not None:
            stmt = stmt.where(Memory.user_id == user_id)
        result = await self._db.execute(stmt)
        return result.scalar() or 0
