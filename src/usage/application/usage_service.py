"""Token 消耗统计服务"""
from datetime import datetime
from typing import Optional

from src._infrastructure.database import async_session
from src.usage.infrastructure.persistence.models import LLMUsage
from src._shared.domain import TokenUsage
from src.usage.infrastructure import UsageRepo
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class UsageService:
    """Token 消耗统计服务"""

    @staticmethod
    async def record(
            conversation_uid: str,
            model: str,
            usage: TokenUsage,
            task_id: str | None = None,
            iteration: int | None = None,
            scene: str = "agent_core"
    ) -> None:
        """记录 LLM token 消耗
        
        Args:
            scene: 调用场景 - agent_core(主循环), summary(摘要/压缩)
        """
        try:
            async with async_session() as db:
                repo = UsageRepo(db)
                await repo.create(LLMUsage(
                    conversation_uid=conversation_uid,
                    task_id=task_id,
                    model=model,
                    prompt_tokens=usage.prompt_tokens,
                    completion_tokens=usage.completion_tokens,
                    total_tokens=usage.total_tokens,
                    cached_tokens=usage.cached_tokens,
                    cache_creation_tokens=usage.cache_creation_tokens,
                    iteration=iteration,
                    scene=scene
                ))
                await db.commit()
        except Exception as e:
            logger.error(f"记录 token 消耗失败 | error: {e}", exc_info=True)

    @staticmethod
    async def get_session_total(conversation_uid: str) -> int:
        """获取会话累计 token 用量（仅返回总数）"""
        try:
            async with async_session() as db:
                repo = UsageRepo(db)
                return await repo.get_session_total(conversation_uid)
        except Exception as e:
            logger.error(f"获取会话用量失败 | error: {e}", exc_info=True)
            return 0

    @staticmethod
    async def get_global_summary(
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> dict:
        """获取全局用量汇总"""
        async with async_session() as db:
            repo = UsageRepo(db)
            return await repo.get_global_summary(start_time, end_time)

    @staticmethod
    async def get_usage_by_model(
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> list[dict]:
        """按模型分组统计用量"""
        async with async_session() as db:
            repo = UsageRepo(db)
            return await repo.get_usage_by_model(start_time, end_time)

    @staticmethod
    async def get_usage_by_scene(
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> list[dict]:
        """按场景分组统计用量"""
        async with async_session() as db:
            repo = UsageRepo(db)
            return await repo.get_usage_by_scene(start_time, end_time)

    @staticmethod
    async def get_conversation_usage_list(
            limit: int = 20,
            offset: int = 0,
    ) -> list[dict]:
        """获取会话用量排行"""
        async with async_session() as db:
            repo = UsageRepo(db)
            return await repo.get_conversation_usage_list(limit, offset)

    @staticmethod
    async def get_conversation_usage_detail(conversation_uid: str) -> list[dict]:
        """获取会话内每次调用详情"""
        async with async_session() as db:
            repo = UsageRepo(db)
            return await repo.get_conversation_usage_detail(conversation_uid)

    @staticmethod
    async def get_daily_trend(days: int = 30) -> list[dict]:
        """获取每日用量趋势"""
        async with async_session() as db:
            repo = UsageRepo(db)
            return await repo.get_daily_trend(days)
