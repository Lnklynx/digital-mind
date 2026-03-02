"""并发限流器

提供统一的并发控制，支持：
- 信号量限流
- 令牌桶限流
- 按 key 分组的限流
"""

import asyncio
import time
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class RateLimiter(ABC):
    """限流器基类"""

    @abstractmethod
    async def acquire(self, key: str | None = None) -> None:
        """获取限流令牌"""
        pass

    @abstractmethod
    async def release(self, key: str | None = None) -> None:
        """释放限流令牌"""
        pass

    @abstractmethod
    async def try_acquire(self, key: str | None = None) -> bool:
        """尝试获取限流令牌（非阻塞）"""
        pass


class SemaphoreLimiter(RateLimiter):
    """基于信号量的限流器"""

    def __init__(self, max_concurrent: int = 10):
        self._max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._current_count = 0

    async def acquire(self, key: str | None = None) -> None:
        await self._semaphore.acquire()
        self._current_count += 1
        logger.debug(f"Semaphore acquired, current: {self._current_count}/{self._max_concurrent}")

    async def release(self, key: str | None = None) -> None:
        self._semaphore.release()
        self._current_count -= 1
        logger.debug(f"Semaphore released, current: {self._current_count}/{self._max_concurrent}")

    async def try_acquire(self, key: str | None = None) -> bool:
        acquired = self._semaphore.locked() is False
        if acquired:
            await self.acquire(key)
        return acquired

    @property
    def current_count(self) -> int:
        return self._current_count


class TokenBucketLimiter(RateLimiter):
    """基于令牌桶的限流器"""

    def __init__(
            self,
            rate: float,
            capacity: int,
            initial_tokens: int | None = None,
    ):
        self._rate = rate
        self._capacity = capacity
        self._tokens = initial_tokens if initial_tokens is not None else capacity
        self._last_update = time.time()
        self._lock = asyncio.Lock()
        self._buckets: dict[str, float] = defaultdict(lambda: self._capacity)

    def _refill(self) -> None:
        """补充令牌"""
        now = time.time()
        elapsed = now - self._last_update
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        self._last_update = now

    async def acquire(self, key: str | None = None) -> None:
        async with self._lock:
            bucket_key = key or "default"
            bucket = self._buckets[bucket_key]
            self._refill()

            while bucket < 1:
                wait_time = (1 - bucket) / self._rate
                logger.debug(f"Rate limit reached, waiting {wait_time:.2f}s")
                await asyncio.sleep(wait_time)
                self._refill()
                bucket = self._buckets[bucket_key]

            bucket -= 1
            self._buckets[bucket_key] = bucket
            logger.debug(f"Token acquired, bucket {bucket_key}: {bucket}/{self._capacity}")

    async def release(self, key: str | None = None) -> None:
        pass

    async def try_acquire(self, key: str | None = None) -> bool:
        async with self._lock:
            bucket_key = key or "default"
            bucket = self._buckets[bucket_key]
            self._refill()

            if bucket >= 1:
                bucket -= 1
                self._buckets[bucket_key] = bucket
                return True
            return False


class GroupedSemaphoreLimiter(RateLimiter):
    """分组信号量限流器

    支持按 key 分组限制并发数，例如按 model 分组限制每个模型的并发数。
    """

    def __init__(self, max_concurrent: int = 10, max_per_group: int | None = None):
        self._max_concurrent = max_concurrent
        self._max_per_group = max_per_group
        self._global_semaphore = asyncio.Semaphore(max_concurrent)
        self._group_semaphores: dict[str, asyncio.Semaphore] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def _get_group_semaphore(self, key: str) -> asyncio.Semaphore:
        if key not in self._group_semaphores:
            max_per = self._max_per_group or self._max_concurrent
            self._group_semaphores[key] = asyncio.Semaphore(max_per)
            self._locks[key] = asyncio.Lock()
        return self._group_semaphores[key]

    async def acquire(self, key: str | None = None) -> None:
        group_key = key or "default"

        if self._max_per_group:
            group_sem = await self._get_group_semaphore(group_key)
            await group_sem.acquire()

        await self._global_semaphore.acquire()

    async def release(self, key: str | None = None) -> None:
        group_key = key or "default"

        if self._max_per_group and group_key in self._group_semaphores:
            self._group_semaphores[group_key].release()

        self._global_semaphore.release()

    async def try_acquire(self, key: str | None = None) -> bool:
        group_key = key if key else "default"

        if self._max_per_group:
            group_sem = await self._get_group_semaphore(group_key)
            if group_sem.locked():
                return False

        if self._global_semaphore.locked():
            return False

        await self.acquire(key)
        return True


@dataclass
class RateLimitConfig:
    """限流配置"""
    max_concurrent: int = 10
    rate: float = 10.0
    capacity: int = 100


class RateLimiterRegistry:
    """限流器注册表"""

    def __init__(self):
        self._limiters: dict[str, RateLimiter] = {}

    def register(self, name: str, limiter: RateLimiter) -> None:
        self._limiters[name] = limiter

    def get(self, name: str) -> RateLimiter | None:
        return self._limiters.get(name)

    def create_semaphore_limiter(self, name: str, max_concurrent: int) -> SemaphoreLimiter:
        limiter = SemaphoreLimiter(max_concurrent)
        self.register(name, limiter)
        return limiter

    def create_token_bucket_limiter(
            self,
            name: str,
            rate: float,
            capacity: int,
    ) -> TokenBucketLimiter:
        limiter = TokenBucketLimiter(rate, capacity)
        self.register(name, limiter)
        return limiter


rate_limiter_registry = RateLimiterRegistry()
