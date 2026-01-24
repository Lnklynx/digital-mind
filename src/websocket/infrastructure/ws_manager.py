"""WebSocket 连接管理器"""

import asyncio
import json
import uuid
from typing import Dict, Optional, Set, Any
from fastapi import WebSocket, WebSocketDisconnect

from src.websocket.domain import Connection, ConnectionState
from src.websocket.infrastructure.redis_store import ConnectionStore
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class WebSocketManager:
    """WebSocket连接管理器
    
    负责：
    1. 管理所有活跃的WebSocket连接
    2. 处理连接的订阅/取消订阅
    3. 向指定会话或用户广播消息
    4. 心跳检测和超时清理
    """

    def __init__(self, store: ConnectionStore):
        self._store = store
        # 内存中的活跃连接：connection_id -> (WebSocket, Connection)
        self._connections: Dict[str, tuple[WebSocket, Connection]] = {}
        # 会话订阅索引：conversation_uid -> Set[connection_id]
        self._subscriptions: Dict[str, Set[str]] = {}
        # 用户连接索引：user_id -> Set[connection_id]
        self._user_connections: Dict[int, Set[str]] = {}

    async def connect(self, websocket: WebSocket, user_id: int, device_id: Optional[str] = None) -> Connection:
        """建立WebSocket连接
        
        Args:
            websocket: FastAPI WebSocket对象
            user_id: 用户ID
            device_id: 设备标识（可选）
            
        Returns:
            Connection实体
        """
        await websocket.accept()

        connection_id = str(uuid.uuid4())
        conn = Connection(
            connection_id=connection_id,
            user_id=user_id,
            device_id=device_id,
        )
        conn.connect()

        # 存储到内存
        self._connections[connection_id] = (websocket, conn)

        # 更新用户连接索引
        if user_id not in self._user_connections:
            self._user_connections[user_id] = set()
        self._user_connections[user_id].add(connection_id)

        # 持久化到Redis
        await self._store.save_connection(conn)

        logger.info(f"WebSocket连接建立 | conn_id: {connection_id}, user_id: {user_id}")

        return conn

    async def disconnect(self, connection_id: str) -> None:
        """断开WebSocket连接"""
        if connection_id not in self._connections:
            return

        websocket, conn = self._connections[connection_id]

        # 清理订阅
        if conn.subscription:
            await self._remove_subscription(connection_id, conn.subscription)

        # 从用户连接索引移除
        if conn.user_id in self._user_connections:
            self._user_connections[conn.user_id].discard(connection_id)
            if not self._user_connections[conn.user_id]:
                del self._user_connections[conn.user_id]

        # 更新状态
        conn.disconnect()

        # 从内存移除
        del self._connections[connection_id]

        # 从Redis移除
        await self._store.remove_connection(conn)

        logger.info(f"WebSocket连接断开 | conn_id: {connection_id}")

    async def subscribe(self, connection_id: str, conversation_uid: str) -> Optional[str]:
        """订阅会话
        
        Args:
            connection_id: 连接ID
            conversation_uid: 要订阅的会话UID
            
        Returns:
            之前订阅的会话UID（如果有）
        """
        if connection_id not in self._connections:
            return None

        _, conn = self._connections[connection_id]
        old_subscription = conn.subscribe(conversation_uid)

        # 更新内存索引
        if old_subscription:
            await self._remove_subscription(connection_id, old_subscription)
        await self._add_subscription(connection_id, conversation_uid)

        # 更新Redis
        await self._store.update_subscription(connection_id, conversation_uid, old_subscription)

        logger.info(f"订阅会话 | conn_id: {connection_id}, conv: {conversation_uid}, old: {old_subscription}")

        return old_subscription

    async def unsubscribe(self, connection_id: str) -> Optional[str]:
        """取消订阅"""
        if connection_id not in self._connections:
            return None

        _, conn = self._connections[connection_id]
        old_subscription = conn.unsubscribe()

        if old_subscription:
            await self._remove_subscription(connection_id, old_subscription)
            await self._store.update_subscription(connection_id, None, old_subscription)

        return old_subscription

    async def _add_subscription(self, connection_id: str, conversation_uid: str) -> None:
        """添加订阅到内存索引"""
        if conversation_uid not in self._subscriptions:
            self._subscriptions[conversation_uid] = set()
        self._subscriptions[conversation_uid].add(connection_id)

    async def _remove_subscription(self, connection_id: str, conversation_uid: str) -> None:
        """从内存索引移除订阅"""
        if conversation_uid in self._subscriptions:
            self._subscriptions[conversation_uid].discard(connection_id)
            if not self._subscriptions[conversation_uid]:
                del self._subscriptions[conversation_uid]

    async def send(self, connection_id: str, message: dict) -> bool:
        """发送消息到指定连接
        
        Returns:
            是否发送成功
        """
        if connection_id not in self._connections:
            return False

        websocket, _ = self._connections[connection_id]
        try:
            await websocket.send_json(message)
            return True
        except Exception as e:
            logger.warning(f"发送消息失败 | conn_id: {connection_id}, error: {e}")
            return False

    async def broadcast_to_conversation(self, conversation_uid: str, message: dict) -> int:
        """广播消息到会话的所有订阅者
        
        Returns:
            成功发送的连接数
        """
        conn_ids = self._subscriptions.get(conversation_uid, set())
        if not conn_ids:
            return 0

        success_count = 0
        failed_ids = []

        for conn_id in conn_ids:
            if await self.send(conn_id, message):
                success_count += 1
            else:
                failed_ids.append(conn_id)

        # 清理失败的连接
        for conn_id in failed_ids:
            await self.disconnect(conn_id)

        return success_count

    async def broadcast_to_user(self, user_id: int, message: dict) -> int:
        """广播消息到用户的所有连接
        
        Returns:
            成功发送的连接数
        """
        conn_ids = self._user_connections.get(user_id, set())
        success_count = 0

        for conn_id in list(conn_ids):
            if await self.send(conn_id, message):
                success_count += 1

        return success_count

    def get_connection(self, connection_id: str) -> Optional[Connection]:
        """获取连接信息"""
        if connection_id not in self._connections:
            return None
        _, conn = self._connections[connection_id]
        return conn

    def get_conversation_subscribers(self, conversation_uid: str) -> Set[str]:
        """获取会话的订阅者连接ID"""
        return self._subscriptions.get(conversation_uid, set()).copy()

    async def handle_heartbeat(self, connection_id: str) -> None:
        """处理心跳"""
        if connection_id not in self._connections:
            return

        _, conn = self._connections[connection_id]
        conn.update_heartbeat()
        await self._store.update_heartbeat(connection_id)

    async def cleanup_timeout_connections(self, timeout_seconds: float = 45.0) -> int:
        """清理超时连接
        
        Returns:
            清理的连接数
        """
        timeout_ids = []

        for conn_id, (_, conn) in self._connections.items():
            if conn.is_heartbeat_timeout(timeout_seconds):
                timeout_ids.append(conn_id)

        for conn_id in timeout_ids:
            logger.warning(f"连接心跳超时 | conn_id: {conn_id}")
            await self.disconnect(conn_id)

        return len(timeout_ids)

    @property
    def active_connections_count(self) -> int:
        """活跃连接数"""
        return len(self._connections)
