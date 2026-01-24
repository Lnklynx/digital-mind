"""检索器基类"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...types import RetrievalResult


@dataclass
class RetrieverConfig:
    """检索器配置"""
    weight: float = 1.0
    top_k: int = 10


class BaseRetriever(ABC):
    """检索器基类"""

    def __init__(self, config: RetrieverConfig | None = None):
        self._config = config or RetrieverConfig()

    @property
    def weight(self) -> float:
        return self._config.weight

    @property
    def top_k(self) -> int:
        return self._config.top_k

    @property
    @abstractmethod
    def name(self) -> str:
        """检索器名称"""
        ...

    @abstractmethod
    async def search(
            self,
            query: str,
            user_id: int | None = None,
            top_k: int | None = None,
            **kwargs
    ) -> list[RetrievalResult]:
        """执行检索"""
        ...
