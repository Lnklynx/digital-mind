"""缓存模块

提供统一的缓存接口，支持：
- 内存缓存
- Redis 缓存
- LLM 响应缓存（基于 prompt hash）
"""

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Generic, TypeVar

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


@dataclass
class CacheEntry(Generic[T]):
    """缓存条目"""
    value: T
    expires_at: datetime | None = None
    created_at: datetime = field(default_factory=datetime.now)

    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now() > self.expires_at


class BaseCache(ABC):
    """缓存基类"""

    @abstractmethod
    async def get(self, key: str) -> Any | None:
        """获取缓存值"""
        pass

    @abstractmethod
    async def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """设置缓存值"""
        pass

    @abstractmethod
    async def delete(self, key: str) -> None:
        """删除缓存值"""
        pass

    @abstractmethod
    async def clear(self) -> None:
        """清空缓存"""
        pass


class MemoryCache(BaseCache):
    """内存缓存实现"""

    def __init__(self, default_ttl: int = 3600):
        self._cache: dict[str, CacheEntry] = {}
        self._default_ttl = default_ttl

    async def get(self, key: str) -> Any | None:
        entry = self._cache.get(key)
        if entry is None:
            return None
        if entry.is_expired():
            del self._cache[key]
            return None
        return entry.value

    async def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        ttl = ttl or self._default_ttl
        expires_at = datetime.now() + timedelta(seconds=ttl) if ttl > 0 else None
        self._cache[key] = CacheEntry(value=value, expires_at=expires_at)

    async def delete(self, key: str) -> None:
        self._cache.pop(key, None)

    async def clear(self) -> None:
        self._cache.clear()


class RedisCache(BaseCache):
    """Redis 缓存实现"""

    def __init__(self, redis_url: str, default_ttl: int = 3600):
        self._redis_url = redis_url
        self._default_ttl = default_ttl
        self._redis = None

    async def _get_redis(self):
        """获取 Redis 连接"""
        if self._redis is None:
            import redis.asyncio as redis

            self._redis = redis.from_url(self._redis_url, decode_responses=True)
        return self._redis

    async def get(self, key: str) -> Any | None:
        redis = await self._get_redis()
        value = await redis.get(key)
        if value is None:
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value

    async def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        redis = await self._get_redis()
        ttl = ttl or self._default_ttl
        if isinstance(value, (dict, list)):
            value = json.dumps(value)
        if ttl > 0:
            await redis.setex(key, ttl, value)
        else:
            await redis.set(key, value)

    async def delete(self, key: str) -> None:
        redis = await self._get_redis()
        await redis.delete(key)

    async def clear(self) -> None:
        redis = await self._get_redis()
        await redis.flushdb()


def compute_prompt_hash(prompt: str) -> str:
    """计算 prompt 的哈希值

    Args:
        prompt: LLM prompt

    Returns:
        MD5 哈希值
    """
    return hashlib.md5(prompt.encode()).hexdigest()


class LLMCache:
    """LLM 响应缓存

    基于 prompt hash 缓存 LLM 响应，避免重复调用。
    """

    def __init__(self, cache: BaseCache, ttl: int = 3600):
        self._cache = cache
        self._ttl = ttl
        self._prefix = "llm:cache:"

    def _make_key(self, model: str, prompt: str) -> str:
        """生成缓存键"""
        prompt_hash = compute_prompt_hash(prompt)
        return f"{self._prefix}{model}:{prompt_hash}"

    async def get(self, model: str, prompt: str) -> dict | None:
        """获取缓存的 LLM 响应"""
        key = self._make_key(model, prompt)
        return await self._cache.get(key)

    async def set(self, model: str, prompt: str, response: dict) -> None:
        """缓存 LLM 响应"""
        key = self._make_key(model, prompt)
        await self._cache.set(key, response, self._ttl)
        logger.debug(f"Cached LLM response for model={model}, hash={compute_prompt_hash(prompt)[:8]}")

    async def invalidate(self, model: str, prompt: str) -> None:
        """使缓存失效"""
        key = self._make_key(model, prompt)
        await self._cache.delete(key)

    async def clear(self) -> None:
        """清空所有 LLM 缓存"""
        await self._cache.clear()
