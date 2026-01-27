"""抽象接口定义（Ports）"""
from __future__ import annotations

from typing import Protocol

from ..types import MemoryItem, RetrievalResult


class EmbeddingStore(Protocol):
    """向量存储抽象接口（异步）"""

    async def store(self, id: str, text: str, metadata: dict) -> None:
        """存储文本向量"""
        ...

    async def store_batch(self, items: list[tuple[str, str, dict]]) -> None:
        """批量存储"""
        ...

    async def search(
            self,
            query: str,
            top_k: int = 5,
            where: dict | None = None
    ) -> list[MemoryItem]:
        """语义检索"""
        ...

    async def delete(self, id: str) -> bool:
        """删除向量"""
        ...

    async def delete_batch(self, ids: list[str]) -> bool:
        """批量删除"""
        ...


class MemoryRetriever(Protocol):
    """检索器接口"""

    async def search(
            self,
            query: str,
            user_id: str | None = None,
            top_k: int = 10,
            **kwargs
    ) -> list[RetrievalResult]:
        """执行检索"""
        ...

    @property
    def name(self) -> str:
        """检索器名称"""
        ...
