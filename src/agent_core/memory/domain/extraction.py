"""提取策略 - 领域服务

定义记忆提取的策略接口和实现。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.agent_core.memory.types import Memory

logger = get_logger(__name__)


@dataclass
class ExtractionResult:
    """提取结果"""
    memories: list["Memory"]
    extracted_count: int
    metadata: dict | None = None


class ExtractionStrategy(ABC):
    """提取策略接口（领域服务）"""

    @abstractmethod
    async def extract(
        self,
        messages: list[dict],
        conversation_id: int | None = None,
    ) -> list["Memory"]:
        """从消息中提取记忆

        Args:
            messages: 消息列表
            conversation_id: 会话ID（可选）

        Returns:
            提取的记忆列表
        """
        pass


class NoExtractionStrategy(ExtractionStrategy):
    """无提取策略 - 不提取记忆"""

    async def extract(
        self,
        messages: list[dict],
        conversation_id: int | None = None,
    ) -> list["Memory"]:
        """不提取记忆，返回空列表"""
        return []
