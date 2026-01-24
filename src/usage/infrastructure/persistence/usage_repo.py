"""UsageRepository 实现

实现 UsageRepository 接口，提供数据库访问功能。

注意：此实现基于现有的 UsageRepo，保持向后兼容。
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select, desc
from sqlalchemy.ext.asyncio import AsyncSession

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

    def __init__(self, db: AsyncSession):
        """初始化仓储

        Args:
            db: 数据库会话
        """
        self.db = db

    async def create(self, usage: LLMUsageEntity) -> LLMUsageEntity:
        """创建使用记录

        Args:
            usage: LLMUsageEntity对象

        Returns:
            保存后的LLMUsageEntity对象
        """
        usage_model = LLMUsage(
            conversation_uid=usage.conversation_uid,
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

        self.db.add(usage_model)
        await self.db.flush()

        # 更新entity的id
        usage.id = usage_model.id
        usage.created_at = usage_model.created_at

        logger.info(
            f"记录LLM使用 | conversation_uid: {usage.conversation_uid}, "
            f"model: {usage.model}, tokens: {usage.total_tokens}"
        )

        return usage

    async def get_session_total(self, conversation_uid: str) -> int:
        """获取会话累计token用量

        Args:
            conversation_uid: 会话UID

        Returns:
            总token数
        """
        result = await self.db.execute(
            select(func.coalesce(func.sum(LLMUsage.total_tokens), 0))
            .where(LLMUsage.conversation_uid == conversation_uid)
        )
        return result.scalar() or 0

    @staticmethod
    def _strip_tz(dt: Optional[datetime]) -> Optional[datetime]:
        """移除时区信息，转为 naive datetime

        Args:
            dt: 时间对象

        Returns:
            Naive datetime或None
        """
        if dt is None:
            return None
        return dt.replace(tzinfo=None) if dt.tzinfo else dt

    async def get_global_summary(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> dict:
        """获取全局用量汇总

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            汇总数据字典
        """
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

        result = await self.db.execute(query)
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
        """按模型分组统计用量

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            按模型分组的统计列表
        """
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
        result = await self.db.execute(query)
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
            for row in result.all()
        ]

    async def get_usage_by_scene(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> list[dict]:
        """按场景分组统计用量

        Args:
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            按场景分组的统计列表
        """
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

        result = await self.db.execute(query)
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
            for row in result.all()
        ]

    async def get_conversation_usage_list(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        """获取会话用量排行

        Args:
            limit: 返回数量限制
            offset: 偏移量

        Returns:
            会话用量列表
        """
        subquery = (
            select(
                LLMUsage.conversation_uid,
                func.sum(LLMUsage.prompt_tokens).label("prompt_tokens"),
                func.sum(LLMUsage.completion_tokens).label("completion_tokens"),
                func.sum(LLMUsage.total_tokens).label("total_tokens"),
                func.coalesce(func.sum(LLMUsage.cached_tokens), 0).label("cached_tokens"),
                func.coalesce(func.sum(LLMUsage.cache_creation_tokens), 0).label("cache_creation_tokens"),
                func.count(LLMUsage.id).label("call_count"),
                func.max(LLMUsage.created_at).label("last_used_at"),
            )
            .where(LLMUsage.is_deleted == False)
            .group_by(LLMUsage.conversation_uid)
            .subquery()
        )

        query = (
            select(
                subquery.c.conversation_uid,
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
            .outerjoin(Conversation, Conversation.conversation_uid == subquery.c.conversation_uid)
            .order_by(desc(Conversation.created_at))
            .limit(limit)
            .offset(offset)
        )

        result = await self.db.execute(query)
        return [
            {
                "conversation_uid": row.conversation_uid,
                "title": row.title,
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "total_tokens": row.total_tokens,
                "cached_tokens": row.cached_tokens,
                "cache_creation_tokens": row.cache_creation_tokens,
                "call_count": row.call_count,
                "last_used_at": row.last_used_at,
            }
            for row in result.all()
        ]

    async def get_conversation_usage_detail(
        self,
        conversation_uid: str,
    ) -> list[dict]:
        """获取会话内每次调用详情

        Args:
            conversation_uid: 会话UID

        Returns:
            调用详情列表
        """
        query = select(LLMUsage).where(
            LLMUsage.conversation_uid == conversation_uid,
            LLMUsage.is_deleted == False,
        ).order_by(LLMUsage.created_at)

        result = await self.db.execute(query)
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
            for row in result.scalars().all()
        ]

    async def get_daily_trend(
        self,
        days: int = 30,
    ) -> list[dict]:
        """获取每日用量趋势

        Args:
            days: 天数

        Returns:
            每日用量列表
        """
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
        result = await self.db.execute(query)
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
            for row in result.all()
        ]
