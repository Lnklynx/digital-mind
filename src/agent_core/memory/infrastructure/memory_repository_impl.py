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
from src.agent_core.memory.domain.entity_info import EntityInfo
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

        # 处理实体：从 metadata 中获取 entity_infos
        entity_infos = memory.metadata.get("_entity_infos", [])
        if entity_infos:
            entity_links = await self._save_entities_from_infos(
                saved_orm, entity_infos
            )
            # 更新领域对象的 entities
            memory.entities = entity_links

        await self._db.commit()

        # 转换回领域模型
        memory.id = str(saved_orm.id)

        # 清理临时数据
        if "_entity_infos" in memory.metadata:
            del memory.metadata["_entity_infos"]

        return memory

    async def save_batch(self, memories: list[DomainMemory]) -> list[DomainMemory]:
        """批量保存记忆"""
        saved = []
        for memory in memories:
            saved_memory = await self.save(memory)
            saved.append(saved_memory)
        return saved

    async def find_by_id(self, memory_id: str) -> DomainMemory | None:
        """根据 memory_id 查找记忆"""
        orm_memory = await self._memory_repo.get_by_id(memory_id)
        if not orm_memory:
            return None
        return await self._orm_to_domain(orm_memory)

    async def find_by_id(self, memory_id: str) -> DomainMemory | None:
        """根据 UID 查找记忆（委托 find_by_id）"""
        return await self.find_by_id(memory_id)

    async def find_by_user(
            self,
            user_id: str | None,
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
            user_id: str | None,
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
            user_id: str | None,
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

    async def delete(self, memory_id: str) -> bool:
        """删除记忆"""
        orm_memory = await self._memory_repo.get_by_id(memory_id)
        if not orm_memory:
            return False

        await self._memory_repo.soft_delete(orm_memory)
        await self._db.commit()
        return True

    async def delete_superseded(
            self, user_id: str | None, older_than_days: int = 90
    ) -> int:
        """删除已被替代的旧记忆"""
        # 计算截止日期
        cutoff_date = datetime.now() - timedelta(days=older_than_days)

        # 查找需要删除的记忆
        from sqlalchemy import select
        from src.agent_core.memory.infrastructure.persistence.models import Memory as ORMMemory

        stmt = select(ORMMemory).where(
            ORMMemory.superseded_by != None,
            ORMMemory.updated_at < cutoff_date,
            ORMMemory.is_deleted == False
        )
        if user_id is not None:
            stmt = stmt.where(ORMMemory.user_id == user_id)
        result = await self._db.execute(stmt)
        memories = result.scalars().all()

        # 软删除
        for memory in memories:
            await self._memory_repo.soft_delete(memory)

        await self._db.commit()
        return len(memories)

    async def update_access(self, memory_id: str) -> bool:
        """更新访问时间和访问计数"""
        await self._memory_repo.update_access(memory_id)
        await self._db.commit()
        return True

    async def degrade_old_memories(
            self, user_id: str | None, days_threshold: int = 30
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
        parent_id = domain.metadata.get("parent_id")

        return ORMMemory(
            memory_id=domain.memory_id,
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
            parent_id=parent_id,
            superseded_by=domain.superseded_by,
        )

    async def _orm_to_domain(self, orm: ORMMemory) -> DomainMemory:
        """ORM模型转领域模型"""
        # 加载实体关联
        entities = await self._link_repo.get_entities_for_memory(orm.memory_id)
        entity_links = [
            EntityLink(
                entity_id=e.entity_id,
                entity_type=e.entity_type,
                entity_value=e.name,
            )
            for e in entities
        ]

        # 构建metadata
        metadata = {
            "conversation_id": orm.conversation_id,
            "source_type": orm.source_type,
            "source_id": orm.source_id,
            "parent_id": orm.parent_id,
        }

        return DomainMemory(
            id=str(orm.id),
            memory_id=orm.memory_id,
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

    async def _save_entities_from_infos(
            self,
            orm_memory: ORMMemory,
            entity_infos: list
    ) -> list[EntityLink]:
        """从实体信息创建实体和关联关系

        Args:
            orm_memory: ORM 记忆对象
            entity_infos: 实体信息列表（EntityInfo 对象）

        Returns:
            EntityLink 列表（包含已分配的 entity_id）
        """
        entity_links = []

        for info in entity_infos:
            # 1. 查找或创建实体（获得 entity_id）
            entity = await self._entity_repo.find_or_create(
                name=info.name,
                entity_type=info.entity_type,
                user_id=orm_memory.user_id,
                description=info.description  # 使用 LLM 返回的 description
            )

            # 2. 创建关联关系
            await self._link_repo.create_link(
                memory_id=orm_memory.memory_id,
                entity_id=entity.entity_id,
                relation_type=info.relation_type,
            )

            # 3. 创建 EntityLink（包含已分配的 entity_id）
            entity_link = EntityLink(
                entity_id=entity.entity_id,  # 已分配
                entity_type=entity.entity_type,
                entity_value=entity.name,
                relation_type=info.relation_type
            )
            entity_links.append(entity_link)

        return entity_links

    async def _save_entities(
            self,
            orm_memory: ORMMemory,
            entity_links: list[EntityLink]
    ):
        """保存实体并建立关联（旧方法，保留用于兼容）"""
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
                memory_id=orm_memory.memory_id,
                entity_id=entity.entity_id,
                relation_type="context",
            )
