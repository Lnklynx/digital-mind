"""缓存模块测试"""
import pytest
from src._infrastructure.cache import (
    MemoryCache,
    LLMCache,
    compute_prompt_hash,
)


class TestComputePromptHash:
    def test_same_input_same_hash(self):
        hash1 = compute_prompt_hash("Hello world")
        hash2 = compute_prompt_hash("Hello world")
        assert hash1 == hash2

    def test_different_input_different_hash(self):
        hash1 = compute_prompt_hash("Hello world")
        hash2 = compute_prompt_hash("Hello world!")
        assert hash1 != hash2

    def test_hash_length(self):
        hash_value = compute_prompt_hash("test")
        assert len(hash_value) == 32


class TestMemoryCache:
    @pytest.mark.asyncio
    async def test_set_and_get(self):
        cache = MemoryCache()
        await cache.set("key1", "value1")
        result = await cache.get("key1")
        assert result == "value1"

    @pytest.mark.asyncio
    async def test_get_nonexistent(self):
        cache = MemoryCache()
        result = await cache.get("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete(self):
        cache = MemoryCache()
        await cache.set("key1", "value1")
        await cache.delete("key1")
        result = await cache.get("key1")
        assert result is None

    @pytest.mark.asyncio
    async def test_clear(self):
        cache = MemoryCache()
        await cache.set("key1", "value1")
        await cache.set("key2", "value2")
        await cache.clear()
        assert await cache.get("key1") is None
        assert await cache.get("key2") is None

    @pytest.mark.asyncio
    async def test_expiration(self):
        import asyncio

        cache = MemoryCache(default_ttl=1)
        await cache.set("key1", "value1")
        result = await cache.get("key1")
        assert result == "value1"
        await asyncio.sleep(1.1)
        result = await cache.get("key1")
        assert result is None


class TestLLMCache:
    @pytest.mark.asyncio
    async def test_cache_hit(self):
        cache = MemoryCache()
        llm_cache = LLMCache(cache, ttl=3600)

        model = "gpt-4"
        prompt = "What is AI?"
        response = {"content": "AI is Artificial Intelligence"}

        await llm_cache.set(model, prompt, response)
        cached = await llm_cache.get(model, prompt)

        assert cached == response

    @pytest.mark.asyncio
    async def test_cache_miss(self):
        cache = MemoryCache()
        llm_cache = LLMCache(cache, ttl=3600)

        result = await llm_cache.get("gpt-4", "What is AI?")
        assert result is None

    @pytest.mark.asyncio
    async def test_different_prompt_different_cache(self):
        cache = MemoryCache()
        llm_cache = LLMCache(cache, ttl=3600)

        prompt1 = "What is AI?"
        prompt2 = "What is ML?"

        await llm_cache.set("gpt-4", prompt1, {"content": "AI response"})

        result1 = await llm_cache.get("gpt-4", prompt1)
        result2 = await llm_cache.get("gpt-4", prompt2)

        assert result1 == {"content": "AI response"}
        assert result2 is None

    @pytest.mark.asyncio
    async def test_invalidate(self):
        cache = MemoryCache()
        llm_cache = LLMCache(cache, ttl=3600)

        await llm_cache.set("gpt-4", "test prompt", {"content": "test"})
        await llm_cache.invalidate("gpt-4", "test prompt")

        result = await llm_cache.get("gpt-4", "test prompt")
        assert result is None
