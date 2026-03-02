"""Redis存储实现

基于Redis实现分布式Warm Context存储，支持多进程/多服务器部署。
"""
import asyncio
import time

from src.agent_core.context.types import WarmContent
from src._shared.utils.logger import get_logger
from .base import WarmStore

logger = get_logger(__name__)

# 全局单例
_warm_store_instance: "RedisWarmStore | None" = None


def get_warm_store() -> "RedisWarmStore":
    """获取全局 WarmStore 单例

    Returns:
        RedisWarmStore 实例
    """
    global _warm_store_instance

    if _warm_store_instance is None:
        from src._infrastructure.config import get_settings
        settings = get_settings()

        _warm_store_instance = RedisWarmStore(
            redis_url=settings.redis.redis_url,
            max_connections=settings.redis.redis_max_connections,
        )
        logger.info("全局 RedisWarmStore 实例已创建")

    return _warm_store_instance


class RedisWarmStore(WarmStore):
    """Redis存储实现

    特性：
    - 使用Redis Hash存储内容
    - 使用Redis Sorted Set实现LRU跟踪
    - 支持TTL自动过期
    - 连接池和重试机制
    - 错误处理和降级
    """

    def __init__(
            self,
            redis_url: str = "redis://localhost:6379/0",
            max_connections: int = 10,
            key_prefix: str = "warm:",
            max_retries: int = 3,
            retry_delay: float = 0.1,
    ):
        """初始化Redis存储

        Args:
            redis_url: Redis连接URL
            max_connections: 最大连接数
            key_prefix: 键前缀
            max_retries: 最大重试次数
            retry_delay: 重试延迟（秒）
        """
        try:
            import redis.asyncio as aioredis
        except ImportError:
            raise ImportError("需要安装redis: pip install redis")

        self._redis = aioredis.from_url(
            redis_url,
            max_connections=max_connections,
            decode_responses=False,
        )
        self._key_prefix = key_prefix
        self._lru_key = f"{key_prefix}lru"
        self._max_retries = max_retries
        self._retry_delay = retry_delay
        self._is_healthy = True

    async def _execute_with_retry(self, operation, *args, **kwargs):
        """执行Redis操作，带重试机制

        Args:
            operation: Redis操作函数
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            操作结果

        Raises:
            Exception: 重试失败后抛出最后一次异常
        """
        last_error = None

        for attempt in range(self._max_retries):
            try:
                result = await operation(*args, **kwargs)
                if not self._is_healthy:
                    self._is_healthy = True
                    logger.info("Redis连接恢复")
                return result
            except Exception as e:
                last_error = e
                if attempt < self._max_retries - 1:
                    delay = self._retry_delay * (2 ** attempt)  # 指数退避
                    logger.warning(
                        f"Redis操作失败，{delay}秒后重试 (尝试 {attempt + 1}/{self._max_retries}): {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    self._is_healthy = False
                    logger.error(f"Redis操作失败，已达最大重试次数: {e}")

        raise last_error

    async def put(self, key: str, value: WarmContent, ttl: int | None = None) -> None:
        """存储内容到Redis

        Args:
            key: 存储键
            value: 内容对象
            ttl: 过期时间（秒）
        """
        try:
            full_key = f"{self._key_prefix}{key}"
            data = value.model_dump_json()

            await self._execute_with_retry(self._redis.set, full_key, data)

            if ttl:
                await self._execute_with_retry(self._redis.expire, full_key, ttl)

            await self._execute_with_retry(
                self._redis.zadd, self._lru_key, {full_key: time.time()}
            )
        except Exception as e:
            logger.error(f"存储到Redis失败: key={key}, error={e}")
            raise

    async def get(self, key: str) -> WarmContent | None:
        """从Redis获取内容

        Args:
            key: 存储键

        Returns:
            内容对象，不存在返回None
        """
        try:
            full_key = f"{self._key_prefix}{key}"

            data = await self._execute_with_retry(self._redis.get, full_key)
            if not data:
                return None

            try:
                content = WarmContent.model_validate_json(data)
            except Exception as e:
                logger.error(f"反序列化WarmContent失败: key={key}, error={e}")
                return None

            # 更新LRU访问时间
            await self._execute_with_retry(
                self._redis.zadd, self._lru_key, {full_key: time.time()}
            )

            return content
        except Exception as e:
            logger.error(f"从Redis获取失败: key={key}, error={e}")
            return None

    async def get_content(self, key: str) -> str | None:
        """获取内容文本

        Args:
            key: 存储键

        Returns:
            内容文本，不存在返回None
        """
        wc = await self.get(key)
        return wc.content if wc else None

    async def delete(self, key: str) -> None:
        """删除内容

        Args:
            key: 存储键
        """
        full_key = f"{self._key_prefix}{key}"
        await self._redis.delete(full_key)
        await self._redis.zrem(self._lru_key, full_key)

    async def clear_session(self, session_id: str) -> None:
        """清除会话的所有内容

        Args:
            session_id: 会话ID
        """
        pattern = f"{self._key_prefix}{session_id}:*"

        # 使用SCAN遍历匹配的键
        cursor = 0
        while True:
            cursor, keys = await self._redis.scan(
                cursor, match=pattern, count=100
            )

            if keys:
                # 批量删除
                await self._redis.delete(*keys)
                await self._redis.zrem(self._lru_key, *keys)

            if cursor == 0:
                break

    async def list_refs(self, session_id: str) -> list[tuple[str, WarmContent]]:
        """列出会话的所有引用

        Args:
            session_id: 会话ID

        Returns:
            (ref_id, content)元组列表
        """
        pattern = f"{self._key_prefix}{session_id}:*"
        results = []

        cursor = 0
        while True:
            cursor, keys = await self._redis.scan(
                cursor, match=pattern, count=100
            )

            for key in keys:
                key_str = key.decode() if isinstance(key, bytes) else key
                data = await self._redis.get(key_str)
                if data:
                    try:
                        content = WarmContent.model_validate_json(data)
                        # 提取ref_id（去掉前缀和session_id）
                        ref_id = key_str.replace(f"{self._key_prefix}{session_id}:", "")
                        results.append((ref_id, content))
                    except Exception:
                        continue

            if cursor == 0:
                break

        return results

    async def search(self, session_id: str, keyword: str) -> list[tuple[str, WarmContent]]:
        """搜索包含关键词的内容

        Args:
            session_id: 会话ID
            keyword: 搜索关键词

        Returns:
            (ref_id, content)元组列表
        """
        all_refs = await self.list_refs(session_id)
        keyword_lower = keyword.lower()

        return [
            (ref_id, content)
            for ref_id, content in all_refs
            if keyword_lower in content.content.lower()
        ]

    async def close(self) -> None:
        """关闭Redis连接"""
        await self._redis.close()
        await self._redis.connection_pool.disconnect()
