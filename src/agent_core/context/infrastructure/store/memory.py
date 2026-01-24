"""内存存储实现

基于 OrderedDict 实现 LRU 淘汰 + TTL 过期。
适用于单进程部署，多进程需切换 Redis 实现。
"""
import time
from collections import OrderedDict
from src.agent_core.context.types import WarmContent
from .base import WarmStore


class MemoryWarmStore(WarmStore):
    def __init__(self, max_sessions: int = 100):
        self._data: OrderedDict[str, tuple[WarmContent, float | None]] = OrderedDict()
        self._max_sessions = max_sessions
        self._session_keys: dict[str, set[str]] = {}

    async def put(self, key: str, value: WarmContent, ttl: int | None = None) -> None:
        expire_at = time.time() + ttl if ttl else None
        self._data[key] = (value, expire_at)
        self._data.move_to_end(key)
        session_id = key.split(":")[0] if ":" in key else key
        self._session_keys.setdefault(session_id, set()).add(key)
        self._evict_if_needed()

    async def get(self, key: str) -> WarmContent | None:
        if key not in self._data:
            return None
        value, expire_at = self._data[key]
        if expire_at and time.time() > expire_at:
            await self.delete(key)
            return None
        self._data.move_to_end(key)
        return value

    async def get_content(self, key: str) -> str | None:
        wc = await self.get(key)
        return wc.content if wc else None

    async def delete(self, key: str) -> None:
        if key in self._data:
            del self._data[key]
            session_id = key.split(":")[0] if ":" in key else key
            if session_id in self._session_keys:
                self._session_keys[session_id].discard(key)

    async def clear_session(self, session_id: str) -> None:
        keys = self._session_keys.pop(session_id, set())
        for key in keys:
            self._data.pop(key, None)

    async def list_refs(self, session_id: str) -> list[tuple[str, WarmContent]]:
        keys = self._session_keys.get(session_id, set())
        results = []
        for key in keys:
            value, expire_at = self._data.get(key, (None, None))
            if value and (not expire_at or time.time() <= expire_at):
                ref_id = key.split(":", 1)[1] if ":" in key else key
                results.append((ref_id, value))
        return results

    async def search(self, session_id: str, keyword: str) -> list[tuple[str, WarmContent]]:
        results = []
        keys = self._session_keys.get(session_id, set())
        keyword_lower = keyword.lower()
        for key in keys:
            value, expire_at = self._data.get(key, (None, None))
            if value and (not expire_at or time.time() <= expire_at):
                if keyword_lower in value.content.lower():
                    ref_id = key.split(":", 1)[1] if ":" in key else key
                    results.append((ref_id, value))
        return results

    def _evict_if_needed(self) -> None:
        while len(self._session_keys) > self._max_sessions:
            oldest_key = next(iter(self._data))
            session_id = oldest_key.split(":")[0] if ":" in oldest_key else oldest_key
            keys = self._session_keys.pop(session_id, set())
            for key in keys:
                self._data.pop(key, None)
