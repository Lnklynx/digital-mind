"""WebSocket 连接服务"""

from typing import TYPE_CHECKING, Optional
import asyncio

from src.websocket.domain import Connection
from src.websocket.infrastructure import WebSocketManager, EventBridge
from src.websocket.application.protocols import (
    build_connected_message,
    build_subscribed_message,
    build_pong_message,
    build_error_message,
    ErrorCode,
)
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from fastapi import WebSocket

logger = get_logger(__name__)


class ConnectionService:
    """WebSocket连接应用服务
    
    负责连接的完整生命周期管理，包括：
    - 连接建立和认证
    - 心跳处理
    - 连接关闭
    - 定期清理超时连接
    """
    
    # 心跳超时时间（秒）
    HEARTBEAT_TIMEOUT = 45.0
    # 清理任务间隔（秒）
    CLEANUP_INTERVAL = 30.0
    
    def __init__(self, ws_manager: WebSocketManager, event_bridge: EventBridge):
        self._ws_manager = ws_manager
        self._event_bridge = event_bridge
        self._cleanup_task: Optional[asyncio.Task] = None
    
    async def handle_connect(
        self, 
        websocket: "WebSocket", 
        user_id: int = 1,
        device_id: Optional[str] = None
    ) -> Connection:
        """处理新连接
        
        Args:
            websocket: FastAPI WebSocket对象
            user_id: 用户ID（当前默认为1）
            device_id: 设备标识
            
        Returns:
            Connection实体
        """
        conn = await self._ws_manager.connect(websocket, user_id, device_id)
        
        # 发送连接确认
        await self._ws_manager.send(
            conn.connection_id, 
            build_connected_message(conn.connection_id)
        )
        
        logger.info(f"新连接已建立 | conn_id: {conn.connection_id}, user_id: {user_id}")
        
        return conn
    
    async def handle_disconnect(self, connection_id: str) -> None:
        """处理连接断开"""
        await self._ws_manager.disconnect(connection_id)
    
    async def handle_subscribe(self, connection_id: str, conversation_uid: str) -> bool:
        """处理订阅请求
        
        Returns:
            是否订阅成功
        """
        # TODO: 可以在这里添加会话存在性检查
        old_conv = await self._ws_manager.subscribe(connection_id, conversation_uid)
        
        # 发送订阅确认
        await self._ws_manager.send(
            connection_id,
            build_subscribed_message(conversation_uid)
        )
        
        return True
    
    async def handle_unsubscribe(self, connection_id: str) -> Optional[str]:
        """处理取消订阅"""
        return await self._ws_manager.unsubscribe(connection_id)
    
    async def handle_ping(self, connection_id: str) -> None:
        """处理心跳ping"""
        await self._ws_manager.handle_heartbeat(connection_id)
        await self._ws_manager.send(connection_id, build_pong_message())
    
    async def send_error(
        self, 
        connection_id: str, 
        code: ErrorCode, 
        message: str,
        ref_type: Optional[str] = None
    ) -> None:
        """发送错误消息"""
        await self._ws_manager.send(
            connection_id,
            build_error_message(code, message, ref_type)
        )
    
    def get_connection(self, connection_id: str) -> Optional[Connection]:
        """获取连接信息"""
        return self._ws_manager.get_connection(connection_id)
    
    def start_cleanup_task(self) -> None:
        """启动定期清理任务"""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("启动WebSocket连接清理任务")
    
    def stop_cleanup_task(self) -> None:
        """停止定期清理任务"""
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
            logger.info("停止WebSocket连接清理任务")
    
    async def _cleanup_loop(self) -> None:
        """清理超时连接的循环"""
        while True:
            try:
                await asyncio.sleep(self.CLEANUP_INTERVAL)
                count = await self._ws_manager.cleanup_timeout_connections(
                    self.HEARTBEAT_TIMEOUT
                )
                if count > 0:
                    logger.info(f"清理超时连接 | count: {count}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"清理任务异常 | error: {e}")
    
    @property
    def active_connections_count(self) -> int:
        """活跃连接数"""
        return self._ws_manager.active_connections_count
