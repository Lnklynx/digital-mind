"""WebSocket API 端点"""

from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends

from src._infrastructure.websocket.application.handler import websocket_handler
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["websocket"])


@router.websocket("/ws")
async def websocket_endpoint(
        websocket: WebSocket,
        user_id: str = Query(default="1", description="用户ID"),
        device_id: Optional[str] = Query(default=None, description="设备标识"),
):
    """WebSocket 主端点

    连接后自动发送 connected 消息，客户端需要发送 subscribe 订阅会话。

    Query参数：
    - user_id: 用户ID（当前默认为1，无认证）
    - device_id: 设备标识（可选，用于区分同一用户的多个连接）
    """
    conn = None
    try:
        # 建立连接
        conn = await websocket_handler.handle_connect(
            websocket,
            user_id=user_id,
            device_id=device_id
        )

        # 消息循环
        while True:
            raw_message = await websocket.receive_text()
            await websocket_handler.route_message(conn.connection_id, raw_message)

    except WebSocketDisconnect:
        logger.info(f"WebSocket客户端断开 | conn_id: {conn.connection_id if conn else 'unknown'}")
    except Exception as e:
        logger.error(f"WebSocket异常 | error: {e}", exc_info=True)
    finally:
        if conn:
            await websocket_handler.handle_disconnect(conn.connection_id)


@router.get("/ws/status")
async def websocket_status():
    """获取WebSocket服务状态"""
    return {
        "status": "running",
        "connections": websocket_handler.active_connections_count,
    }
