"""限流器测试"""
import asyncio
import pytest
from src._infrastructure.rate_limiter import (
    SemaphoreLimiter,
    TokenBucketLimiter,
    GroupedSemaphoreLimiter,
    RateLimiterRegistry,
)


class TestSemaphoreLimiter:
    @pytest.mark.asyncio
    async def test_basic_acquire_release(self):
        limiter = SemaphoreLimiter(max_concurrent=2)

        await limiter.acquire()
        assert limiter.current_count == 1

        await limiter.release()
        assert limiter.current_count == 0

    @pytest.mark.asyncio
    async def test_concurrent_limit(self):
        limiter = SemaphoreLimiter(max_concurrent=2)
        results = []

        async def task():
            await limiter.acquire()
            results.append("acquired")
            await asyncio.sleep(0.1)
            results.append("released")
            await limiter.release()

        await asyncio.gather(task(), task(), task())

        assert results.count("acquired") == 3
        assert results.count("released") == 3

    @pytest.mark.asyncio
    async def test_try_acquire_success(self):
        limiter = SemaphoreLimiter(max_concurrent=2)
        result = await limiter.try_acquire()
        assert result is True
        await limiter.release()

    @pytest.mark.asyncio
    async def test_try_acquire_fail(self):
        limiter = SemaphoreLimiter(max_concurrent=1)
        await limiter.acquire()
        result = await limiter.try_acquire()
        assert result is False
        await limiter.release()


class TestTokenBucketLimiter:
    @pytest.mark.asyncio
    async def test_basic_acquire(self):
        limiter = TokenBucketLimiter(rate=10, capacity=10, initial_tokens=10)

        result = await limiter.try_acquire()
        assert result is True

    @pytest.mark.asyncio
    async def test_rate_limit(self):
        limiter = TokenBucketLimiter(rate=5, capacity=5, initial_tokens=0)

        results = []
        for _ in range(3):
            acquired = await limiter.try_acquire()
            results.append(acquired)
            await asyncio.sleep(0.1)

        assert any(results)

    @pytest.mark.asyncio
    async def test_capacity_limit(self):
        limiter = TokenBucketLimiter(rate=0, capacity=2, initial_tokens=2)

        result1 = await limiter.try_acquire()
        result2 = await limiter.try_acquire()
        result3 = await limiter.try_acquire()

        assert result1 is True
        assert result2 is True
        assert result3 is False


class TestGroupedSemaphoreLimiter:
    @pytest.mark.asyncio
    async def test_global_limit(self):
        limiter = GroupedSemaphoreLimiter(max_concurrent=2, max_per_group=5)

        await limiter.acquire("model-a")
        await limiter.acquire("model-b")

        result = await limiter.try_acquire("model-c")
        assert result is False

        await limiter.release("model-a")
        await limiter.release("model-b")

    @pytest.mark.asyncio
    async def test_per_group_limit(self):
        limiter = GroupedSemaphoreLimiter(max_concurrent=10, max_per_group=2)

        await limiter.acquire("model-a")
        await limiter.acquire("model-a")

        result = await limiter.try_acquire("model-a")
        assert result is False

        await limiter.release("model-a")

        result = await limiter.try_acquire("model-a")
        assert result is True


class TestRateLimiterRegistry:
    def test_register_and_get(self):
        registry = RateLimiterRegistry()
        limiter = SemaphoreLimiter(10)

        registry.register("test", limiter)
        retrieved = registry.get("test")

        assert retrieved is limiter

    def test_create_semaphore_limiter(self):
        registry = RateLimiterRegistry()
        limiter = registry.create_semaphore_limiter("test", 10)

        assert isinstance(limiter, SemaphoreLimiter)
        assert registry.get("test") is limiter
