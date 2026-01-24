"""WebSocket 消息路由器"""

from typing import TYPE_CHECKING, Any, Optional, Callable, Awaitable
import json

from src.websocket.application.protocols import (
    ClientMessageType,
    ErrorCode,
    build_error_message,
)
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.websocket.application.connection_service import ConnectionService
    from src.chat import ChatService

logger = get_logger(__name__)

# 消息处理器类型
MessageHandler = Callable[[str, dict], Awaitable[None]]


class MessageRouter:
    """WebSocket消息路由器
    
    负责解析和路由客户端发送的消息到对应的处理器。
    """

    def __init__(
            self,
            connection_service: "ConnectionService",
            chat_service: Optional["ChatService"] = None,
    ):
        self._connection_service = connection_service
        self._chat_service = chat_service
        self._ws_manager = connection_service._ws_manager
        self._event_bridge = connection_service._event_bridge

    async def route_message(self, connection_id: str, raw_message: str) -> None:
        """路由消息到对应处理器
        
        Args:
            connection_id: 连接ID
            raw_message: 原始JSON消息字符串
        """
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

    async def _handle_subscribe(self, connection_id: str, payload: dict) -> None:
        """处理订阅请求"""
        conversation_uid = payload.get("conversation_uid")
        if not conversation_uid:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing conversation_uid",
                ref_type=ClientMessageType.SUBSCRIBE.value
            )
            return

        await self._connection_service.handle_subscribe(connection_id, conversation_uid)

    async def _handle_ping(self, connection_id: str) -> None:
        """处理心跳"""
        await self._connection_service.handle_ping(connection_id)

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

        conversation_uid = payload.get("conversation_uid")
        message = payload.get("message")

        if not conversation_uid or not message:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing conversation_uid or message",
                ref_type=ClientMessageType.CHAT_SEND.value
            )
            return

        # 检查是否订阅了该会话
        conn = self._connection_service.get_connection(connection_id)
        if not conn or conn.subscription != conversation_uid:
            await self._send_error(
                connection_id,
                ErrorCode.NOT_SUBSCRIBED,
                f"Not subscribed to conversation: {conversation_uid}",
                ref_type=ClientMessageType.CHAT_SEND.value
            )
            return

        # 构建ChatRequest并执行
        from src._interfaces.api.schemas.request import ChatRequest, ResourceScope

        # 构建请求参数，只传递非空值，让 Pydantic 使用默认值
        request_data: dict = {
            "conversation_uid": conversation_uid,
            "message": message,
        }
        if payload.get("agent_id"):
            request_data["agent_id"] = "4"  # ToDo 先写死
        if payload.get("resource_ids"):
            request_data["resource_ids"] = payload["resource_ids"]
        if payload.get("scope"):
            # scope 可以是 dict，需要转换为 ResourceScope
            request_data["scope"] = ResourceScope(**payload["scope"]) if isinstance(payload["scope"], dict) else payload["scope"]

        chat_request = ChatRequest(**request_data)

        try:
            # 执行聊天任务（会通过EventBridge推送事件）
            task_id = await self._chat_service.execute_chat_task(chat_request)

            # 建立事件桥接
            self._event_bridge.setup_task_bridge(task_id, conversation_uid)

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

        conversation_uid = payload.get("conversation_uid")
        message = payload.get("message")

        if not conversation_uid or not message:
            await self._send_error(
                connection_id,
                ErrorCode.INVALID_MESSAGE,
                "Missing conversation_uid or message",
                ref_type=ClientMessageType.CHAT_RESUME.value
            )
            return

        # 检查订阅状态
        conn = self._connection_service.get_connection(connection_id)
        if not conn or conn.subscription != conversation_uid:
            await self._send_error(
                connection_id,
                ErrorCode.NOT_SUBSCRIBED,
                f"Not subscribed to conversation: {conversation_uid}",
                ref_type=ClientMessageType.CHAT_RESUME.value
            )
            return

        try:
            # 查找等待中的任务
            from src.task import TaskApplicationService
            # 注意：这里需要通过依赖注入获取task_service
            # 暂时通过chat_service内部的task_service访问
            task_service = self._chat_service._task_service

            waiting_task = await task_service.get_waiting_task(conversation_uid)
            if not waiting_task:
                await self._send_error(
                    connection_id,
                    ErrorCode.INVALID_MESSAGE,
                    "No waiting task found for this conversation",
                    ref_type=ClientMessageType.CHAT_RESUME.value
                )
                return

            task_id = waiting_task.task_id

            # 恢复任务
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
