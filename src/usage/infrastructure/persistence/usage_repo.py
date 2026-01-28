"""UsageRepository 实现

实现 UsageRepository 接口，提供数据库访问功能。

注意：此实现基于现有的 UsageRepo，保持向后兼容。
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src._infrastructure.database import async_session
from src.usage.infrastructure.persistence.models import LLMUsage
from src.conversation.infrastructure.persistence.models import Conversation
from src.usage.domain import UsageRepository, LLMUsageEntity
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class UsageRepositoryImpl(UsageRepository):
    """Usage仓储实现 - SQLModel/PostgreSQL

    职责：
    - 实现 UsageRepository 接口
    - LLMUsageEntity <-> LLMUsage Model 转换
    - 数据库访问逻辑（统计查询）
    """

    def __init__(self, db: AsyncSession | None = None):
        """初始化仓储

        Args:
            db: 数据库会话 (可选)
        """
        self._db = db

    async def create(self, usage: LLMUsageEntity) -> LLMUsageEntity:
        """创建使用记录"""
        usage_model = LLMUsage(
            conversation_id=usage.conversation_id,
            task_id=usage.task_id,
            model=usage.model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cached_tokens=usage.cached_tokens,
            cache_creation_tokens=usage.cache_creation_tokens,
            iteration=usage.iteration,
            scene=usage.scene,
        )

        if self._db:
            self._db.add(usage_model)
            await self._db.flush()
            usage.id = usage_model.id
            usage.created_at = usage_model.created_at
            return usage

        async with async_session() as session:
            session.add(usage_model)
            await session.commit()
            await session.refresh(usage_model)
            usage.id = usage_model.id
            usage.created_at = usage_model.created_at

        logger.info(
            f"记录LLM使用 | conversation_id: {usage.conversation_id}, "
            f"model: {usage.model}, tokens: {usage.total_tokens}"
        )

        return usage

    async def get_session_total(self, conversation_id: str) -> int:
        """获取会话累计token用量"""
        stmt = select(func.coalesce(func.sum(LLMUsage.total_tokens), 0)) \
            .where(LLMUsage.conversation_id == conversation_id)
            
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar() or 0
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar() or 0

    @staticmethod
    def _strip_tz(dt: Optional[datetime]) -> Optional[datetime]:
        if dt is None:
            return None
        return dt.replace(tzinfo=None) if dt.tzinfo else dt

    async def get_global_summary(
            self,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> dict:
        """获取全局用量汇总"""
        start_time = self._strip_tz(start_time)
        end_time = self._strip_tz(end_time)

        query = select(
            func.coalesce(func.sum(LLMUsage.prompt_tokens), 0).label("prompt_tokens"),
            func.coalesce(func.sum(LLMUsage.completion_tokens), 0).label("completion_tokens"),
            func.coalesce(func.sum(LLMUsage.total_tokens), 0).label("total_tokens"),
            func.coalesce(func.sum(LLMUsage.cached_tokens), 0).label("cached_tokens"),
            func.coalesce(func.sum(LLMUsage.cache_creation_tokens), 0).label("cache_creation_tokens"),
            func.count(LLMUsage.id).label("call_count"),
        ).where(LLMUsage.is_deleted == False)

        if start_time:
            query = query.where(LLMUsage.created_at >= start_time)
        if end_time:
            query = query.where(LLMUsage.created_at <= end_time)

        if self._db:
            result = await self._db.execute(query)
            row = result.one()
        else:
            async with async_session() as session:
                result = await session.execute(query)
                row = result.one()
                
        return {
            "prompt_tokens": row.prompt_tokens,
            "completion_tokens": row.completion_tokens,
            "total_tokens": row.total_tokens,
            "cached_tokens": row.cached_tokens,
            "cache_creation_tokens": row.cache_creation_tokens,
            "call_count": row.call_count,
        }

    async def get_usage_by_model(
            self,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> list[dict]:
        """按模型分组统计用量"""
        start_time = self._strip_tz(start_time)
        end_time = self._strip_tz(end_time)

        query = select(
            LLMUsage.model,
            func.sum(LLMUsage.prompt_tokens).label("prompt_tokens"),
            func.sum(LLMUsage.completion_tokens).label("completion_tokens"),
            func.sum(LLMUsage.total_tokens).label("total_tokens"),
            func.coalesce(func.sum(LLMUsage.cached_tokens), 0).label("cached_tokens"),
            func.coalesce(func.sum(LLMUsage.cache_creation_tokens), 0).label("cache_creation_tokens"),
            func.count(LLMUsage.id).label("call_count"),
        ).where(LLMUsage.is_deleted == False).group_by(LLMUsage.model)

        if start_time:
            query = query.where(LLMUsage.created_at >= start_time)
        if end_time:
            query = query.where(LLMUsage.created_at <= end_time)

        query = query.order_by(desc("total_tokens"))
        
        if self._db:
            result = await self._db.execute(query)
            rows = result.all()
        else:
            async with async_session() as session:
                result = await session.execute(query)
                rows = result.all()
                
        return [
            {
                "model": row.model,
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "total_tokens": row.total_tokens,
                "cached_tokens": row.cached_tokens,
                "cache_creation_tokens": row.cache_creation_tokens,
                "call_count": row.call_count,
            }
            for row in rows
        ]

    async def get_usage_by_scene(
            self,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> list[dict]:
        """按场景分组统计用量"""
        start_time = self._strip_tz(start_time)
        end_time = self._strip_tz(end_time)

        scene_col = func.coalesce(LLMUsage.scene, "unknown").label("scene")
        query = select(
            scene_col,
            func.sum(LLMUsage.prompt_tokens).label("prompt_tokens"),
            func.sum(LLMUsage.completion_tokens).label("completion_tokens"),
            func.sum(LLMUsage.total_tokens).label("total_tokens"),
            func.coalesce(func.sum(LLMUsage.cached_tokens), 0).label("cached_tokens"),
            func.coalesce(func.sum(LLMUsage.cache_creation_tokens), 0).label("cache_creation_tokens"),
            func.count(LLMUsage.id).label("call_count"),
        ).where(LLMUsage.is_deleted == False).group_by(scene_col)

        if start_time:
            query = query.where(LLMUsage.created_at >= start_time)
        if end_time:
            query = query.where(LLMUsage.created_at <= end_time)

        if self._db:
            result = await self._db.execute(query)
            rows = result.all()
        else:
            async with async_session() as session:
                result = await session.execute(query)
                rows = result.all()
                
        return [
            {
                "scene": row.scene,
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "total_tokens": row.total_tokens,
                "cached_tokens": row.cached_tokens,
                "cache_creation_tokens": row.cache_creation_tokens,
                "call_count": row.call_count,
            }
            for row in rows
        ]

    async def get_conversation_usage_list(
            self,
            limit: int = 20,
            offset: int = 0,
    ) -> list[dict]:
        """获取会话用量排行"""
        subquery = (
            select(
                LLMUsage.conversation_id,
                func.sum(LLMUsage.prompt_tokens).label("prompt_tokens"),
                func.sum(LLMUsage.completion_tokens).label("completion_tokens"),
                func.sum(LLMUsage.total_tokens).label("total_tokens"),
                func.coalesce(func.sum(LLMUsage.cached_tokens), 0).label("cached_tokens"),
                func.coalesce(func.sum(LLMUsage.cache_creation_tokens), 0).label("cache_creation_tokens"),
                func.count(LLMUsage.id).label("call_count"),
                func.max(LLMUsage.created_at).label("last_used_at"),
            )
            .where(LLMUsage.is_deleted == False)
            .group_by(LLMUsage.conversation_id)
            .subquery()
        )

        query = (
            select(
                subquery.c.conversation_id,
                subquery.c.prompt_tokens,
                subquery.c.completion_tokens,
                subquery.c.total_tokens,
                subquery.c.cached_tokens,
                subquery.c.cache_creation_tokens,
                subquery.c.call_count,
                subquery.c.last_used_at,
                Conversation.title,
                Conversation.created_at.label("conversation_created_at"),
            )
            .outerjoin(Conversation, Conversation.conversation_id == subquery.c.conversation_id)
            .order_by(desc(Conversation.created_at))
            .limit(limit)
            .offset(offset)
        )

        if self._db:
            result = await self._db.execute(query)
            rows = result.all()
        else:
            async with async_session() as session:
                result = await session.execute(query)
                rows = result.all()
                
        return [
            {
                "conversation_id": row.conversation_id,
                "title": row.title,
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "total_tokens": row.total_tokens,
                "cached_tokens": row.cached_tokens,
                "cache_creation_tokens": row.cache_creation_tokens,
                "call_count": row.call_count,
                "last_used_at": row.last_used_at,
            }
            for row in rows
        ]

    async def get_conversation_usage_detail(
            self,
            conversation_id: str,
    ) -> list[dict]:
        """获取会话内每次调用详情"""
        query = select(LLMUsage).where(
            LLMUsage.conversation_id == conversation_id,
            LLMUsage.is_deleted == False,
        ).order_by(LLMUsage.created_at)

        if self._db:
            result = await self._db.execute(query)
            rows = result.scalars().all()
        else:
            async with async_session() as session:
                result = await session.execute(query)
                rows = result.scalars().all()
                
        return [
            {
                "id": row.id,
                "task_id": row.task_id,
                "model": row.model,
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "total_tokens": row.total_tokens,
                "cached_tokens": row.cached_tokens,
                "cache_creation_tokens": row.cache_creation_tokens,
                "iteration": row.iteration,
                "scene": row.scene,
                "created_at": row.created_at,
            }
            for row in rows
        ]

    async def get_daily_trend(
            self,
            days: int = 30,
    ) -> list[dict]:
        """获取每日用量趋势"""
        query = select(
            func.date(LLMUsage.created_at).label("date"),
            func.sum(LLMUsage.prompt_tokens).label("prompt_tokens"),
            func.sum(LLMUsage.completion_tokens).label("completion_tokens"),
            func.sum(LLMUsage.total_tokens).label("total_tokens"),
            func.coalesce(func.sum(LLMUsage.cached_tokens), 0).label("cached_tokens"),
            func.coalesce(func.sum(LLMUsage.cache_creation_tokens), 0).label("cache_creation_tokens"),
            func.count(LLMUsage.id).label("call_count"),
        ).where(LLMUsage.is_deleted == False).group_by(func.date(LLMUsage.created_at))

        query = query.order_by(desc("date")).limit(days)

        if self._db:
            result = await self._db.execute(query)
            rows = result.all()
        else:
            async with async_session() as session:
                result = await session.execute(query)
                rows = result.all()

        return [
            {
                "date": str(row.date),
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "total_tokens": row.total_tokens,
                "cached_tokens": row.cached_tokens,
                "cache_creation_tokens": row.cache_creation_tokens,
                "call_count": row.call_count,
            }
            for row in rows
        ]

    async def get_last_prompt_tokens(self, conversation_id: str) -> int:
        """获取最后一次 LLM 调用的 prompt_tokens（当前上下文占用）"""
        stmt = select(LLMUsage.prompt_tokens) \
            .where(LLMUsage.conversation_id == conversation_id) \
            .where(LLMUsage.scene == "agent_core") \
            .order_by(desc(LLMUsage.created_at)) \
            .limit(1)

        if self._db:
            result = await self._db.execute(stmt)
            value = result.scalar()
            return value or 0

        async with async_session() as session:
            result = await session.execute(stmt)
            value = result.scalar()
            return value or 0


# 全局单例
usage_repo = UsageRepositoryImpl()
