"""Token 消耗统计服务"""
from datetime import datetime
from typing import Optional

from src._shared.domain import TokenUsage
from src.usage.infrastructure.persistence.usage_repo import usage_repo
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class UsageService:
    """Token 消耗统计服务"""

    def __init__(self, repo=None):
        self._repo = repo or usage_repo

    async def record(
            self,
            conversation_id: str,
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
            from src.usage.domain import LLMUsageEntity
            await self._repo.create(LLMUsageEntity(
                conversation_id=conversation_id,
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
        except Exception as e:
            logger.error(f"记录 token 消耗失败 | error: {e}", exc_info=True)

    async def get_session_total(self, conversation_id: str) -> int:
        """获取会话累计 token 用量（仅返回总数）"""
        try:
            return await self._repo.get_session_total(conversation_id)
        except Exception as e:
            logger.error(f"获取会话用量失败 | error: {e}", exc_info=True)
            return 0

    async def get_global_summary(
            self,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> dict:
        """获取全局用量汇总"""
        return await self._repo.get_global_summary(start_time, end_time)

    async def get_usage_by_model(
            self,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> list[dict]:
        """按模型分组统计用量"""
        return await self._repo.get_usage_by_model(start_time, end_time)

    async def get_usage_by_scene(
            self,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None,
    ) -> list[dict]:
        """按场景分组统计用量"""
        return await self._repo.get_usage_by_scene(start_time, end_time)

    async def get_conversation_usage_list(
            self,
            limit: int = 20,
            offset: int = 0,
    ) -> list[dict]:
        """获取会话用量排行"""
        return await self._repo.get_conversation_usage_list(limit, offset)

    async def get_conversation_usage_detail(self, conversation_id: str) -> list[dict]:
        """获取会话内每次调用详情"""
        return await self._repo.get_conversation_usage_detail(conversation_id)

    async def get_daily_trend(self, days: int = 30) -> list[dict]:
        """获取每日用量趋势"""
        return await self._repo.get_daily_trend(days)

    async def get_context_usage(self, conversation_id: str) -> int:
        """获取当前上下文用量（最后一次 LLM 调用的 prompt_tokens）"""
        try:
            return await self._repo.get_last_prompt_tokens(conversation_id)
        except Exception as e:
            logger.error(f"获取上下文用量失败 | error: {e}", exc_info=True)
            return 0


# 全局单例
usage_service = UsageService()
