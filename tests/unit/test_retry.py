"""重试机制测试"""
import asyncio
import pytest
from src._shared.utils.retry import async_retry, sync_retry, RetryContext


class TestAsyncRetry:
    @pytest.mark.asyncio
    async def test_successful_execution(self):
        call_count = 0

        @async_retry(max_attempts=3)
        async def succeed_on_second():
            nonlocal call_count
            call_count += 1
            return "success"

        result = await succeed_on_second()
        assert result == "success"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retry_on_exception(self):
        call_count = 0

        @async_retry(max_attempts=3, initial_delay=0.01)
        async def fail_twice_then_succeed():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary error")
            return "success"

        result = await fail_twice_then_succeed()
        assert result == "success"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_retry_on_specific_exception(self):
        call_count = 0

        @async_retry(
            max_attempts=3,
            initial_delay=0.01,
            retry_on_exceptions=(ValueError,),
        )
        async def fail_with_value_error():
            nonlocal call_count
            call_count += 1
            raise ValueError("Retry this")

        with pytest.raises(ValueError):
            await fail_with_value_error()
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_no_retry_on_different_exception(self):
        call_count = 0

        @async_retry(
            max_attempts=3,
            initial_delay=0.01,
            retry_on_exceptions=(ValueError,),
        )
        async def fail_with_runtime_error():
            nonlocal call_count
            call_count += 1
            raise RuntimeError("Don't retry this")

        with pytest.raises(RuntimeError):
            await fail_with_runtime_error()
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retry_on_result(self):
        call_count = 0

        @async_retry(
            max_attempts=3,
            initial_delay=0.01,
            retry_on_results=[None, False],
        )
        async def return_retryable_result():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                return None
            return "success"

        result = await return_retryable_result()
        assert result == "success"
        assert call_count == 3


class TestSyncRetry:
    def test_successful_execution(self):
        call_count = 0

        @sync_retry(max_attempts=3)
        def succeed_on_second():
            nonlocal call_count
            call_count += 1
            return "success"

        result = succeed_on_second()
        assert result == "success"
        assert call_count == 1

    def test_retry_on_exception(self):
        call_count = 0

        @sync_retry(max_attempts=3, initial_delay=0.01)
        def fail_twice_then_succeed():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary error")
            return "success"

        result = fail_twice_then_succeed()
        assert result == "success"
        assert call_count == 3


class TestRetryContext:
    @pytest.mark.asyncio
    async def test_retry_context_success(self):
        async with RetryContext(max_attempts=3, initial_delay=0.01) as ctx:
            assert ctx.attempt == 1

    @pytest.mark.asyncio
    async def test_retry_context_auto_retry(self):
        attempt_count = 0

        for i in range(3):
            async with RetryContext(max_attempts=3, initial_delay=0.01) as ctx:
                attempt_count += 1
                if ctx.attempt < 3:
                    raise ValueError("Retry")

        assert attempt_count == 3
