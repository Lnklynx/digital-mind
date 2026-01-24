"""Memory仓储实现 - 基于三表结构

实现领域层定义的MemoryRepository接口，内部使用旧的repos/实现。
这是一个适配器模式，将ORM模型适配到领域模型。
"""
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession

from src.agent_core.memory.domain.memory import Memory as DomainMemory
from src.agent_core.memory.domain.repositories import MemoryRepository
from src.agent_core.memory.domain.value_objects import Confidence, Importance, EntityLink
from src.agent_core.memory.infrastructure.persistence import (
    EntityRepo,
    MemoryEntityRepo,
    MemoryRepo,
)
from src.agent_core.memory.infrastructure.persistence.models import Memory as ORMMemory
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


class MemoryRepositoryImpl(MemoryRepository):
    """Memory仓储实现 - 适配三表结构到领域模型"""

    def __init__(self, db: AsyncSession):
        self._db = db
        self._memory_repo = MemoryRepo(db)
        self._entity_repo = EntityRepo(db)
        self._link_repo = MemoryEntityRepo(db)

    async def save(self, memory: DomainMemory) -> DomainMemory:
        """保存记忆"""
        # 转换领域模型到ORM模型
        orm_memory = await self._domain_to_orm(memory)

        # 保存记忆
        saved_orm = await self._memory_repo.create(orm_memory)

        # 保存实体关联
        if memory.entities:
            await self._save_entities(saved_orm, memory.entities)

        await self._db.commit()

        # 转换回领域模型
        memory.id = str(saved_orm.id)
        return memory

    async def save_batch(self, memories: list[DomainMemory]) -> list[DomainMemory]:
        """批量保存记忆"""
        saved = []
        for memory in memories:
            saved_memory = await self.save(memory)
            saved.append(saved_memory)
        return saved

    async def find_by_id(self, memory_id: int) -> DomainMemory | None:
        """根据ID查找记忆"""
        orm_memory = await self._memory_repo.get_by_id(memory_id)
        if not orm_memory:
            return None
        return await self._orm_to_domain(orm_memory)

    async def find_by_uid(self, memory_uid: str) -> DomainMemory | None:
        """根据UID查找记忆"""
        orm_memory = await self._memory_repo.get_by_uid(memory_uid)
        if not orm_memory:
            return None
        return await self._orm_to_domain(orm_memory)

    async def find_by_user(
            self,
            user_id: int,
            limit: int = 100,
            offset: int = 0,
            include_superseded: bool = False,
    ) -> list[DomainMemory]:
        """查找用户的所有记忆"""
        orm_memories = await self._memory_repo.list_by_user(
            user_id=user_id,
            limit=limit,
            include_superseded=include_superseded
        )
        return [await self._orm_to_domain(m) for m in orm_memories]

    async def find_similar(
            self,
            content: str,
            user_id: int,
            limit: int = 10,
            similarity_threshold: float = 0.7,
    ) -> list[DomainMemory]:
        """查找相似记忆（基于全文检索）"""
        results = await self._memory_repo.search_fulltext(
            query=content,
            user_id=user_id,
            top_k=limit
        )
        # results是(Memory, rank)元组列表
        return [await self._orm_to_domain(m) for m, rank in results]

    async def search(
            self,
            user_id: int,
            query: str,
            top_k: int = 5,
            memory_types: list[str] | None = None,
            min_confidence: float | None = None,
            min_importance: float | None = None,
    ) -> list[DomainMemory]:
        """搜索记忆"""
        # 使用全文检索
        results = await self._memory_repo.search_fulltext(
            query=query,
            user_id=user_id,
            top_k=top_k
        )

        memories = []
        for orm_memory, rank in results:
            # 应用过滤条件
            if memory_types and orm_memory.memory_type not in memory_types:
                continue
            if min_confidence and orm_memory.confidence < min_confidence:
                continue
            if min_importance and orm_memory.importance < min_importance:
                continue

            domain_memory = await self._orm_to_domain(orm_memory)
            memories.append(domain_memory)

        return memories[:top_k]

    async def delete(self, memory_uid: str) -> bool:
        """删除记忆"""
        orm_memory = await self._memory_repo.get_by_uid(memory_uid)
        if not orm_memory:
            return False

        await self._memory_repo.soft_delete(orm_memory)
        await self._db.commit()
        return True

    async def delete_superseded(
            self, user_id: int, older_than_days: int = 90
    ) -> int:
        """删除已被替代的旧记忆"""
        # 计算截止日期
        cutoff_date = datetime.now() - timedelta(days=older_than_days)

        # 查找需要删除的记忆
        from sqlalchemy import select
        from src.agent_core.memory.infrastructure.persistence.models import Memory as ORMMemory

        stmt = select(ORMMemory).where(
            ORMMemory.user_id == user_id,
            ORMMemory.superseded_by != None,
            ORMMemory.updated_at < cutoff_date,
            ORMMemory.is_deleted == False
        )
        result = await self._db.execute(stmt)
        memories = result.scalars().all()

        # 软删除
        for memory in memories:
            await self._memory_repo.soft_delete(memory)

        await self._db.commit()
        return len(memories)

    async def update_access(self, memory_uid: str) -> bool:
        """更新访问时间和访问计数"""
        await self._memory_repo.update_access(memory_uid)
        await self._db.commit()
        return True

    async def degrade_old_memories(
            self, user_id: int, days_threshold: int = 30
    ) -> int:
        """降低长时间未访问的记忆的置信度"""
        count = await self._memory_repo.decay_importance(
            days_threshold=days_threshold,
            decay_factor=0.9,
            min_importance=0.1
        )
        return count

    # 辅助方法

    async def _domain_to_orm(self, domain: DomainMemory) -> ORMMemory:
        """领域模型转ORM模型"""
        # 从metadata中提取应用层字段
        conversation_id = domain.metadata.get("conversation_id")
        source_type = domain.metadata.get("source_type", "conversation")
        source_id = domain.metadata.get("source_id")
        parent_uid = domain.metadata.get("parent_uid")

        return ORMMemory(
            memory_uid=domain.memory_uid,
            user_id=domain.user_id,
            conversation_id=conversation_id,
            content=domain.content,
            memory_type=domain.memory_type,
            confidence=domain.confidence.value,
            importance=domain.importance.value,
            access_count=domain.access_count,
            last_accessed_at=domain.last_accessed_at,
            source_type=source_type,
            source_id=source_id,
            version=domain.version,
            parent_uid=parent_uid,
            superseded_by=domain.superseded_by,
        )

    async def _orm_to_domain(self, orm: ORMMemory) -> DomainMemory:
        """ORM模型转领域模型"""
        # 加载实体关联
        entities = await self._link_repo.get_entities_for_memory(orm.memory_uid)
        entity_links = [
            EntityLink(
                entity=e.name,
                entity_type=e.entity_type,
                entity_uid=e.entity_uid
            )
            for e in entities
        ]

        # 构建metadata
        metadata = {
            "conversation_id": orm.conversation_id,
            "source_type": orm.source_type,
            "source_id": orm.source_id,
            "parent_uid": orm.parent_uid,
        }

        return DomainMemory(
            id=str(orm.id),
            memory_uid=orm.memory_uid,
            user_id=orm.user_id,
            content=orm.content,
            memory_type=orm.memory_type,
            confidence=Confidence(orm.confidence),
            importance=Importance(orm.importance),
            entities=entity_links,
            version=orm.version,
            superseded_by=orm.superseded_by,
            superseded_at=None,  # ORM模型中没有这个字段
            last_accessed_at=orm.last_accessed_at or orm.created_at,
            access_count=orm.access_count,
            created_at=orm.created_at,
            updated_at=orm.updated_at,
            metadata=metadata,
        )

    async def _save_entities(
            self,
            orm_memory: ORMMemory,
            entity_links: list[EntityLink]
    ):
        """保存实体并建立关联"""
        for link in entity_links:
            # 查找或创建实体
            entity = await self._entity_repo.find_or_create(
                name=link.entity_value,
                entity_type=link.entity_type,
                user_id=orm_memory.user_id,
                description=None
            )

            # 创建关联
            await self._link_repo.create_link(
                memory_uid=orm_memory.memory_uid,
                entity_uid=entity.entity_uid,
                relation_type="context",
                memory_id=orm_memory.id,
                entity_id=entity.id
            )
