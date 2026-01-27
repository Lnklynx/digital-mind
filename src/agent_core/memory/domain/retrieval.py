"""检索策略 - 领域服务

定义记忆检索的策略接口和实现。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.agent_core.memory.types import MemoryItem

logger = get_logger(__name__)


@dataclass
class RetrievalResult:
    """检索结果"""
    memories: list["MemoryItem"]
    retrieved_count: int
    metadata: dict | None = None


class RetrievalStrategy(ABC):
    """检索策略接口（领域服务）"""

    @abstractmethod
    async def search(
        self,
        query: str,
        user_id: str,
        top_k: int = 5,
    ) -> list["MemoryItem"]:
        """检索记忆

        Args:
            query: 查询文本
            user_id: 用户ID
            top_k: 返回数量

        Returns:
            检索到的记忆列表
        """
        pass


class NoRetrievalStrategy(RetrievalStrategy):
    """无检索策略 - 不检索记忆"""

    async def search(
        self,
        query: str,
        user_id: str,
        top_k: int = 5,
    ) -> list["MemoryItem"]:
        """不检索记忆，返回空列表"""
        return []
