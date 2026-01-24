"""存储抽象基类"""
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.agent_core.context.types import WarmContent


class WarmStore(ABC):
    @abstractmethod
    async def put(self, key: str, value: "WarmContent", ttl: int | None = None) -> None:
        pass

    @abstractmethod
    async def get(self, key: str) -> "WarmContent | None":
        pass

    @abstractmethod
    async def get_content(self, key: str) -> str | None:
        pass

    @abstractmethod
    async def delete(self, key: str) -> None:
        pass

    @abstractmethod
    async def clear_session(self, session_id: str) -> None:
        pass

    @abstractmethod
    async def list_refs(self, session_id: str) -> list[tuple[str, "WarmContent"]]:
        pass

    @abstractmethod
    async def search(self, session_id: str, keyword: str) -> list[tuple[str, "WarmContent"]]:
        pass
