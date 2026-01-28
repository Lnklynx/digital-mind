"""UsageRepository 接口

定义LLM使用记录数据访问的抽象接口。
"""
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from .usage_entity import LLMUsageEntity


class UsageRepository(ABC):
    """LLM使用记录仓储接口

    职责：定义使用记录持久化和统计查询的契约

    注意：Usage主要用于统计分析，业务逻辑简单，
    Repository主要提供数据访问接口。
    """

    @abstractmethod
    async def create(self, usage: LLMUsageEntity) -> LLMUsageEntity:
        """创建使用记录

        Args:
            usage: LLMUsageEntity对象

        Returns:
            保存后的LLMUsageEntity对象
        """
        pass

    @abstractmethod
    async def get_session_total(self, conversation_id: str) -> int:
        """获取会话累计token用量

        Args:
            conversation_id: 会话UID

        Returns:
            总token数
        """
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
    async def get_conversation_usage_detail(
        self,
        conversation_id: str,
    ) -> list[dict]:
        """获取会话内每次调用详情

        Args:
            conversation_id: 会话UID

        Returns:
            调用详情列表
        """
        pass

    @abstractmethod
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
        pass

    @abstractmethod
    async def get_last_prompt_tokens(self, conversation_id: str) -> int:
        """获取最后一次 LLM 调用的 prompt_tokens（当前上下文占用）

        Args:
            conversation_id: 会话UID

        Returns:
            最后一次调用的 prompt_tokens，如果没有记录则返回 0
        """
        pass
