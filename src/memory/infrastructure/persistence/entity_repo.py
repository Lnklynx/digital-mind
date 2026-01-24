"""实体数据仓库"""
from __future__ import annotations

from datetime import datetime
from typing import Sequence

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .models import Entity, MemoryEntity, Memory


class EntityRepo:
    """Entity 数据库操作"""

    def __init__(self, db: AsyncSession):
        self._db = db

    async def create(self, entity: Entity) -> Entity:
        self._db.add(entity)
        await self._db.flush()
        return entity

    async def get_by_uid(self, entity_uid: str) -> Entity | None:
        stmt = select(Entity).where(
            Entity.entity_uid == entity_uid,
            Entity.is_deleted == False
        )
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_name(
            self,
            name: str,
            user_id: int | None = None
    ) -> Entity | None:
        """按名称精确查找（大小写不敏感）"""
        stmt = select(Entity).where(
            func.lower(Entity.name) == func.lower(name),
            Entity.is_deleted == False
        )
        if user_id is not None:
            stmt = stmt.where(Entity.user_id == user_id)
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()

    async def find_or_create(
            self,
            name: str,
            entity_type: str,
            user_id: int | None = None,
            description: str | None = None
    ) -> Entity:
        """查找或创建实体（不提交事务）"""
        existing = await self.get_by_name(name, user_id)
        if existing:
            existing.mention_count += 1
            existing.last_seen_at = datetime.now()
            if description and not existing.description:
                existing.description = description
            return existing

        entity = Entity(
            name=name,
            entity_type=entity_type,
            user_id=user_id,
            description=description,
            mention_count=1,
            first_seen_at=datetime.now(),
            last_seen_at=datetime.now()
        )
        self._db.add(entity)
        await self._db.flush()
        return entity

    async def list_by_user(
            self,
            user_id: int | None = None,
            entity_type: str | None = None,
            limit: int = 100
    ) -> Sequence[Entity]:
        stmt = select(Entity).where(Entity.is_deleted == False)

        if user_id is not None:
            stmt = stmt.where(Entity.user_id == user_id)
        if entity_type:
            stmt = stmt.where(Entity.entity_type == entity_type)

        stmt = stmt.order_by(
            Entity.mention_count.desc(),
            Entity.last_seen_at.desc()
        ).limit(limit)
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def search_by_name(
            self,
            query: str,
            user_id: int | None = None,
            limit: int = 10
    ) -> Sequence[Entity]:
        """模糊搜索实体名称"""
        stmt = select(Entity).where(
            Entity.is_deleted == False,
            Entity.name.ilike(f"%{query}%")
        )
        if user_id is not None:
            stmt = stmt.where(Entity.user_id == user_id)

        stmt = stmt.order_by(Entity.mention_count.desc()).limit(limit)
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def get_related_memories(
            self,
            entity_uid: str,
            limit: int = 20
    ) -> Sequence[Memory]:
        """获取与实体关联的记忆"""
        stmt = (
            select(Memory)
            .join(MemoryEntity, Memory.memory_uid == MemoryEntity.memory_uid)
            .where(
                MemoryEntity.entity_uid == entity_uid,
                Memory.is_deleted == False,
                Memory.superseded_by == None
            )
            .order_by(Memory.importance.desc(), Memory.created_at.desc())
            .limit(limit)
        )
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def update(self, entity: Entity) -> Entity:
        await self._db.flush()
        return entity

    async def soft_delete(self, entity: Entity) -> None:
        entity.is_deleted = True


class MemoryEntityRepo:
    """记忆-实体关联操作"""

    def __init__(self, db: AsyncSession):
        self._db = db

    async def create_link(
            self,
            memory_uid: str,
            entity_uid: str,
            relation_type: str = "context",
            memory_id: int | None = None,
            entity_id: int | None = None
    ) -> MemoryEntity:
        link = MemoryEntity(
            memory_uid=memory_uid,
            entity_uid=entity_uid,
            relation_type=relation_type,
            memory_id=memory_id,
            entity_id=entity_id
        )
        self._db.add(link)
        await self._db.flush()
        return link

    async def get_entities_for_memory(
            self,
            memory_uid: str
    ) -> Sequence[Entity]:
        """获取记忆关联的所有实体"""
        stmt = (
            select(Entity)
            .join(MemoryEntity, Entity.entity_uid == MemoryEntity.entity_uid)
            .where(
                MemoryEntity.memory_uid == memory_uid,
                Entity.is_deleted == False
            )
        )
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def get_memories_for_entity(
            self,
            entity_uid: str,
            limit: int = 50
    ) -> Sequence[Memory]:
        """获取实体关联的所有记忆"""
        stmt = (
            select(Memory)
            .join(MemoryEntity, Memory.memory_uid == MemoryEntity.memory_uid)
            .where(
                MemoryEntity.entity_uid == entity_uid,
                Memory.is_deleted == False,
                Memory.superseded_by == None
            )
            .order_by(Memory.importance.desc())
            .limit(limit)
        )
        result = await self._db.execute(stmt)
        return result.scalars().all()

    async def find_memories_by_entities(
            self,
            entity_uids: list[str],
            user_id: int | None = None,
            limit: int = 20
    ) -> Sequence[tuple[Memory, int]]:
        """查找与给定实体关联的记忆（按关联实体数量排序）"""
        if not entity_uids:
            return []
        entity_count = func.count(MemoryEntity.entity_uid).label('entity_count')

        stmt = (
            select(Memory, entity_count)
            .join(MemoryEntity, Memory.memory_uid == MemoryEntity.memory_uid)
            .where(
                MemoryEntity.entity_uid.in_(entity_uids),
                Memory.is_deleted == False,
                Memory.superseded_by == None
            )
            .group_by(Memory.id)
            .order_by(entity_count.desc(), Memory.importance.desc())
            .limit(limit)
        )

        if user_id is not None:
            stmt = stmt.where(Memory.user_id == user_id)

        result = await self._db.execute(stmt)
        return result.all()

    async def find_memories_by_entity_names(
            self,
            query: str,
            user_id: int | None = None,
            limit: int = 20
    ) -> Sequence[tuple[Memory, int]]:
        """通过实体名称模糊匹配直接查找关联记忆（单次查询）"""
        entity_count = func.count(MemoryEntity.entity_uid).label('entity_count')

        stmt = (
            select(Memory, entity_count)
            .join(MemoryEntity, Memory.memory_uid == MemoryEntity.memory_uid)
            .join(Entity, Entity.entity_uid == MemoryEntity.entity_uid)
            .where(
                Entity.name.ilike(f"%{query}%"),
                Entity.is_deleted == False,
                Memory.is_deleted == False,
                Memory.superseded_by == None
            )
            .group_by(Memory.id)
            .order_by(entity_count.desc(), Memory.importance.desc())
            .limit(limit)
        )

        if user_id is not None:
            stmt = stmt.where(Memory.user_id == user_id)

        result = await self._db.execute(stmt)
        return result.all()

    async def delete_links_for_memory(self, memory_uid: str) -> int:
        """删除记忆的所有实体关联（不提交事务）"""
        stmt = select(MemoryEntity).where(MemoryEntity.memory_uid == memory_uid)
        result = await self._db.execute(stmt)
        links = result.scalars().all()

        for link in links:
            await self._db.delete(link)

        return len(links)
