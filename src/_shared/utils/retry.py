"""统一重试机制封装

提供通用的异步重试装饰器，支持：
- 指数退避
- 可重试异常过滤
- 最大重试次数限制
- 回调钩子
"""

import asyncio
import functools
import logging
from typing import Any, Callable, TypeVar, ParamSpec

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

P = ParamSpec("P")
T = TypeVar("T")


def async_retry(
    max_attempts: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_multiplier: float = 2.0,
    retry_on_exceptions: tuple[type[Exception], ...] = (Exception,),
    retry_on_results: list[Any] | None = None,
):
    """异步重试装饰器

    Args:
        max_attempts: 最大尝试次数
        initial_delay: 初始延迟（秒）
        max_delay: 最大延迟（秒）
        backoff_multiplier: 退避倍数
        retry_on_exceptions: 需要重试的异常类型元组
        retry_on_results: 需要重试的结果值列表

    Returns:
        装饰后的函数

    Example:
        @async_retry(max_attempts=3, initial_delay=1.0)
        async def call_api():
            return await api.request()
    """

    def decorator(func: Callable[P, Any]) -> Callable[P, Any]:
        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
            last_exception: Exception | None = None

            for attempt in range(1, max_attempts + 1):
                try:
                    result = await func(*args, **kwargs)

                    if retry_on_results is not None and result in retry_on_results:
                        logger.warning(
                            f"{func.__name__} returned retryable result {result}, attempt {attempt}/{max_attempts}"
                        )
                        if attempt < max_attempts:
                            delay = min(initial_delay * (backoff_multiplier ** (attempt - 1)), max_delay)
                            await asyncio.sleep(delay)
                        continue

                    return result

                except retry_on_exceptions as e:
                    last_exception = e
                    logger.warning(
                        f"{func.__name__} failed with {type(e).__name__}: {str(e)}, "
                        f"attempt {attempt}/{max_attempts}"
                    )

                    if attempt < max_attempts:
                        delay = min(initial_delay * (backoff_multiplier ** (attempt - 1)), max_delay)
                        logger.debug(f"Retrying after {delay:.2f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"{func.__name__} failed after {max_attempts} attempts")

            if last_exception:
                raise last_exception
            raise RuntimeError(f"{func.__name__} failed after {max_attempts} attempts")

        return wrapper

    return decorator


def sync_retry(
    max_attempts: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_multiplier: float = 2.0,
    retry_on_exceptions: tuple[type[Exception], ...] = (Exception,),
):
    """同步重试装饰器

    Args:
        max_attempts: 最大尝试次数
        initial_delay: 初始延迟（秒）
        max_delay: 最大延迟（秒）
        backoff_multiplier: 退避倍数
        retry_on_exceptions: 需要重试的异常类型元组

    Returns:
        装饰后的函数
    """

    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            import time

            last_exception: Exception | None = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except retry_on_exceptions as e:
                    last_exception = e
                    logger.warning(
                        f"{func.__name__} failed with {type(e).__name__}: {str(e)}, "
                        f"attempt {attempt}/{max_attempts}"
                    )

                    if attempt < max_attempts:
                        delay = min(initial_delay * (backoff_multiplier ** (attempt - 1)), max_delay)
                        logger.debug(f"Retrying after {delay:.2f}s...")
                        time.sleep(delay)
                    else:
                        logger.error(f"{func.__name__} failed after {max_attempts} attempts")

            if last_exception:
                raise last_exception
            raise RuntimeError(f"{func.__name__} failed after {max_attempts} attempts")

        return wrapper

    return decorator


class RetryContext:
    """重试上下文管理器，用于更精细的重试控制"""

    def __init__(
        self,
        max_attempts: int = 3,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_multiplier: float = 2.0,
    ):
        self.max_attempts = max_attempts
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.backoff_multiplier = backoff_multiplier
        self.attempt = 0

    async def __aenter__(self) -> "RetryContext":
        self.attempt += 1
        return self

    async def __aexit__(self, exc_type: type[Exception] | None, exc_val: Exception | None, exc_tb: Any) -> bool:
        if exc_val and self.attempt < self.max_attempts:
            delay = min(self.initial_delay * (self.backoff_multiplier ** (self.attempt - 1)), self.max_delay)
            logger.warning(f"Retry after {delay:.2f}s, attempt {self.attempt}/{self.max_attempts}")
            await asyncio.sleep(delay)
            return True
        return False
