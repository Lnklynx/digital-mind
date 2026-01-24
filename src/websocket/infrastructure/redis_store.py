"""WebSocket 连接状态 Redis 存储"""

from typing import Optional, Set
from redis.asyncio import Redis

from src.websocket.domain import Connection
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class ConnectionStore:
    """连接状态持久化存储
    
    Redis Key 结构：
    - ws:conn:{conn_id}         # Connection详情 (Hash)
    - ws:user:{user_id}:conns   # 用户的所有连接 (Set)
    - ws:conv:{conv_uid}:subs   # 会话的订阅者 (Set)
    """
    
    # Key 前缀
    CONN_KEY_PREFIX = "ws:conn:"
    USER_CONNS_PREFIX = "ws:user:"
    CONV_SUBS_PREFIX = "ws:conv:"
    
    # 过期时间（秒）
    CONN_TTL = 3600  # 1小时
    
    def __init__(self, redis: Redis):
        self._redis = redis
    
    async def save_connection(self, conn: Connection) -> None:
        """保存连接信息"""
        conn_key = f"{self.CONN_KEY_PREFIX}{conn.connection_id}"
        user_key = f"{self.USER_CONNS_PREFIX}{conn.user_id}:conns"
        
        async with self._redis.pipeline() as pipe:
            # 存储连接详情
            pipe.hset(conn_key, mapping=conn.to_dict())
            pipe.expire(conn_key, self.CONN_TTL)
            # 添加到用户连接集合
            pipe.sadd(user_key, conn.connection_id)
            pipe.expire(user_key, self.CONN_TTL)
            await pipe.execute()
        
        logger.debug(f"保存连接 | conn_id: {conn.connection_id}, user_id: {conn.user_id}")
    
    async def get_connection(self, connection_id: str) -> Optional[Connection]:
        """获取连接信息"""
        conn_key = f"{self.CONN_KEY_PREFIX}{connection_id}"
        data = await self._redis.hgetall(conn_key)
        if not data:
            return None
        # Redis返回bytes，需要解码
        decoded = {k.decode() if isinstance(k, bytes) else k: 
                   v.decode() if isinstance(v, bytes) else v 
                   for k, v in data.items()}
        return Connection.from_dict(decoded)
    
    async def remove_connection(self, conn: Connection) -> None:
        """移除连接信息"""
        conn_key = f"{self.CONN_KEY_PREFIX}{conn.connection_id}"
        user_key = f"{self.USER_CONNS_PREFIX}{conn.user_id}:conns"
        
        async with self._redis.pipeline() as pipe:
            pipe.delete(conn_key)
            pipe.srem(user_key, conn.connection_id)
            # 如果有订阅，也移除
            if conn.subscription:
                conv_key = f"{self.CONV_SUBS_PREFIX}{conn.subscription}:subs"
                pipe.srem(conv_key, conn.connection_id)
            await pipe.execute()
        
        logger.debug(f"移除连接 | conn_id: {conn.connection_id}")
    
    async def update_subscription(
        self, 
        connection_id: str, 
        new_conv_uid: Optional[str], 
        old_conv_uid: Optional[str] = None
    ) -> None:
        """更新订阅状态"""
        conn_key = f"{self.CONN_KEY_PREFIX}{connection_id}"
        
        async with self._redis.pipeline() as pipe:
            # 更新连接的订阅字段
            pipe.hset(conn_key, "subscription", new_conv_uid or "")
            
            # 从旧会话移除
            if old_conv_uid:
                old_conv_key = f"{self.CONV_SUBS_PREFIX}{old_conv_uid}:subs"
                pipe.srem(old_conv_key, connection_id)
            
            # 添加到新会话
            if new_conv_uid:
                new_conv_key = f"{self.CONV_SUBS_PREFIX}{new_conv_uid}:subs"
                pipe.sadd(new_conv_key, connection_id)
                pipe.expire(new_conv_key, self.CONN_TTL)
            
            await pipe.execute()
        
        logger.debug(f"更新订阅 | conn_id: {connection_id}, old: {old_conv_uid}, new: {new_conv_uid}")
    
    async def get_conversation_subscribers(self, conversation_uid: str) -> Set[str]:
        """获取会话的所有订阅者连接ID"""
        conv_key = f"{self.CONV_SUBS_PREFIX}{conversation_uid}:subs"
        members = await self._redis.smembers(conv_key)
        return {m.decode() if isinstance(m, bytes) else m for m in members}
    
    async def get_user_connections(self, user_id: int) -> Set[str]:
        """获取用户的所有连接ID"""
        user_key = f"{self.USER_CONNS_PREFIX}{user_id}:conns"
        members = await self._redis.smembers(user_key)
        return {m.decode() if isinstance(m, bytes) else m for m in members}
    
    async def update_heartbeat(self, connection_id: str) -> None:
        """更新心跳时间"""
        import time
        conn_key = f"{self.CONN_KEY_PREFIX}{connection_id}"
        await self._redis.hset(conn_key, "last_heartbeat", str(time.time()))
        await self._redis.expire(conn_key, self.CONN_TTL)
