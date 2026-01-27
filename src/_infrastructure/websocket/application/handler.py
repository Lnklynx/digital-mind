"""WebSocket 消息处理和路由"""

import json
from typing import Optional

from src._infrastructure.websocket.application.protocols import (
    ClientMessageType,
    ErrorCode,
    build_error_message,
)
from src._infrastructure.websocket.infrastructure.ws_manager import ws_manager
from src._shared.utils.logger import get_logger
from src.conversation.application.chatorchestrator import chat_orchestrator

logger = get_logger(__name__)


class WebSocketHandler:
    """WebSocket 消息处理器
    
    负责：
    1. 消息解析和路由
    2. 订阅/取消订阅管理
    3. 连接生命周期管理（连接、断开、心跳）
    4. 业务消息处理（聊天、任务恢复等）
    5. 错误处理和转发
    """

    # 心跳超时时间（秒）
    HEARTBEAT_TIMEOUT = 45.0
    # 清理任务间隔（秒）
    CLEANUP_INTERVAL = 30.0

    def __init__(
            self):
        self._ws_manager = ws_manager
        self._chat_service = chat_orchestrator

    # ========== 连接生命周期 ==========

    async def handle_connect(
            self,
            websocket,
            user_id: str = "1",
            device_id: Optional[str] = None
    ):
        """处理新连接"""
        conn = await self._ws_manager.connect(websocket, user_id, device_id)

        # 发送连接确认
        await self._ws_manager.send(
            conn.connection_id,
            {
                "type": "connected",
                "payload": {"connection_id": conn.connection_id}
            }
        )

        logger.info(f"新连接已建立 | conn_id: {conn.connection_id}, user_id: {user_id}")
        return conn

    async def handle_disconnect(self, connection_id: str) -> None:
        """处理连接断开"""
        await self._ws_manager.disconnect(connection_id)

    # ========== 消息路由 ==========

    async def route_message(self, connection_id: str, raw_message: str) -> None:
        """路由消息到对应处理器"""
        # 解析消息
        try:
            message = json.loads(raw_message)
        except json.JSONDecodeError:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Invalid JSON format"
            )
            return

        msg_type = message.get("type")
        payload = message.get("payload", {})

        if not msg_type:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing message type"
            )
            return

        # 路由到对应处理器
        try:
            if msg_type == ClientMessageType.SUBSCRIBE.value:
                await self._handle_subscribe(connection_id, payload)
            elif msg_type == ClientMessageType.PING.value:
                await self._handle_ping(connection_id)
            elif msg_type == ClientMessageType.CHAT_SEND.value:
                await self._handle_chat_send(connection_id, payload)
            elif msg_type == ClientMessageType.CHAT_RESUME.value:
                await self._handle_chat_resume(connection_id, payload)
            elif msg_type == ClientMessageType.CHAT_CANCEL.value:
                await self._handle_chat_cancel(connection_id, payload)
            else:
                await self._send_error(
                    connection_id,
                    ErrorCode.INVALID_MESSAGE_TYPE,
                    f"Unknown message type: {msg_type}",
                    ref_type=msg_type
                )
        except Exception as e:
            logger.error(f"消息处理异常 | conn_id: {connection_id}, type: {msg_type}, error: {e}")
            await self._send_error(
                connection_id,
                ErrorCode.INTERNAL_ERROR,
                str(e),
                ref_type=msg_type
            )

    # ========== 消息处理器 ==========

    async def _handle_subscribe(self, connection_id: str, payload: dict) -> None:
        """处理订阅请求"""
        conversation_id = payload.get("conversation_id")
        if not conversation_id:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing conversation_id",
                ref_type=ClientMessageType.SUBSCRIBE.value
            )
            return

        await self._ws_manager.subscribe(connection_id, conversation_id)

        # 发送订阅确认
        await self._ws_manager.send(
            connection_id,
            {
                "type": "subscribed",
                "payload": {"conversation_id": conversation_id}
            }
        )

    async def _handle_ping(self, connection_id: str) -> None:
        """处理心跳"""
        await self._ws_manager.handle_heartbeat(connection_id)
        await self._ws_manager.send(connection_id, {"type": "pong"})

    async def _handle_chat_send(self, connection_id: str, payload: dict) -> None:
        """处理发送聊天消息"""
        if not self._chat_service:
            await self._send_error(
                connection_id,
                ErrorCode.INTERNAL_ERROR,
                "Chat service not available",
                ref_type=ClientMessageType.CHAT_SEND.value
            )
            return

        conversation_id = payload.get("conversation_id")
        message = payload.get("message")

        if not conversation_id or not message:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing conversation_id or message",
                ref_type=ClientMessageType.CHAT_SEND.value
            )
            return

        # 检查是否订阅了该会话
        conn = self._ws_manager.get_connection(connection_id)
        if not conn or conn.subscription != conversation_id:
            await self._send_error(
                connection_id,
                ErrorCode.NOT_SUBSCRIBED,
                f"Not subscribed to conversation: {conversation_id}",
                ref_type=ClientMessageType.CHAT_SEND.value
            )
            return

        # 构建ChatRequest并执行
        from src._interfaces.api.schemas.request import ChatRequest, ResourceScope

        request_data: dict = {
            "conversation_id": conversation_id,
            "message": message,
        }
        if payload.get("agent_id"):
            request_data["agent_id"] = "f4e9d569f8e945bd8e1725361301d1b5"  # ToDo Agent_ID先写死
        if payload.get("resource_ids"):
            request_data["resource_ids"] = payload["resource_ids"]
        if payload.get("scope"):
            request_data["scope"] = ResourceScope(**payload["scope"]) if isinstance(payload["scope"], dict) else payload["scope"]

        chat_request = ChatRequest(**request_data)

        try:
            task_id = await self._chat_service.execute_chat_task(chat_request)
            logger.info(f"聊天任务已创建 | conn_id: {connection_id}, task_id: {task_id}")
        except Exception as e:
            logger.error(f"创建聊天任务失败 | conn_id: {connection_id}, error: {e}")
            await self._send_error(
                connection_id,
                ErrorCode.INTERNAL_ERROR,
                f"Failed to create chat task: {e}",
                ref_type=ClientMessageType.CHAT_SEND.value
            )

    async def _handle_chat_resume(self, connection_id: str, payload: dict) -> None:
        """处理恢复聊天任务"""
        if not self._chat_service:
            await self._send_error(
                connection_id,
                ErrorCode.INTERNAL_ERROR,
                "Chat service not available",
                ref_type=ClientMessageType.CHAT_RESUME.value
            )
            return

        conversation_id = payload.get("conversation_id")
        message = payload.get("message")

        if not conversation_id or not message:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing conversation_id or message",
                ref_type=ClientMessageType.CHAT_RESUME.value
            )
            return

        # 检查订阅状态
        conn = self._ws_manager.get_connection(connection_id)
        if not conn or conn.subscription != conversation_id:
            await self._send_error(
                connection_id,
                ErrorCode.NOT_SUBSCRIBED,
                f"Not subscribed to conversation: {conversation_id}",
                ref_type=ClientMessageType.CHAT_RESUME.value
            )
            return

        try:
            waiting_task = await self._chat_service._task_service.get_waiting_task(conversation_id)
            if not waiting_task:
                await self._send_error(
                    connection_id,
                    ErrorCode.INVALID_MESSAGE,
                    "No waiting task found for this conversation",
                    ref_type=ClientMessageType.CHAT_RESUME.value
                )
                return

            task_id = waiting_task.task_id
            await self._chat_service.resume_task(task_id, message)
            logger.info(f"聊天任务已恢复 | conn_id: {connection_id}, task_id: {task_id}")

        except Exception as e:
            logger.error(f"恢复聊天任务失败 | conn_id: {connection_id}, error: {e}")
            await self._send_error(
                connection_id,
                ErrorCode.INTERNAL_ERROR,
                f"Failed to resume chat task: {e}",
                ref_type=ClientMessageType.CHAT_RESUME.value
            )

    async def _handle_chat_cancel(self, connection_id: str, payload: dict) -> None:
        """处理取消任务请求"""
        conversation_id = payload.get("conversation_id")
        task_id = payload.get("task_id")

        if not conversation_id or not task_id:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing conversation_id or task_id",
                ref_type=ClientMessageType.CHAT_CANCEL.value
            )
            return

        # 检查订阅状态
        conn = self._ws_manager.get_connection(connection_id)
        if not conn or conn.subscription != conversation_id:
            await self._send_error(
                connection_id,
                ErrorCode.NOT_SUBSCRIBED,
                f"Not subscribed to conversation: {conversation_id}",
                ref_type=ClientMessageType.CHAT_CANCEL.value
            )
            return

        try:
            # 调用任务服务取消任务
            from src.conversation.application.task_service import task_application_service

            reason = payload.get("reason", "用户取消")
            success = await task_application_service.cancel_task(task_id, reason)

            if not success:
                await self._send_error(
                    connection_id,
                    ErrorCode.INTERNAL_ERROR,
                    "Failed to cancel task (task may not exist or already completed)",
                    ref_type=ClientMessageType.CHAT_CANCEL.value
                )
                return

            logger.info(f"任务取消成功 | conn_id: {connection_id}, task_id: {task_id}")

        except Exception as e:
            logger.error(f"取消任务失败 | conn_id: {connection_id}, error: {e}")
            await self._send_error(
                connection_id,
                ErrorCode.INTERNAL_ERROR,
                f"Failed to cancel task: {e}",
                ref_type=ClientMessageType.CHAT_CANCEL.value
            )

    # ========== 工具方法 ==========

    async def _send_error(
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

    def get_connection(self, connection_id: str):
        """获取连接信息"""
        return self._ws_manager.get_connection(connection_id)

    @property
    def active_connections_count(self) -> int:
        """活跃连接数"""
        return self._ws_manager.active_connections_count


# 全局唯一实例
websocket_handler = WebSocketHandler()
