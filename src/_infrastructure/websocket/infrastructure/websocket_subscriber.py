"""WebSocket 事件订阅者：将事件转发到 WebSocket 连接"""

from typing import TYPE_CHECKING

from src._infrastructure.event.domain import EventSubscriber, TaskEvent
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src._infrastructure.websocket.infrastructure.ws_manager import WebSocketManager

logger = get_logger(__name__)


class WebSocketSubscriber(EventSubscriber):
    """WebSocket 事件订阅者

    负责将 TaskEvent 转发到对应会话的 WebSocket 连接。
    通过 conversation_uid 自动路由到订阅了该会话的客户端。
    """

    def __init__(self, ws_manager: "WebSocketManager"):
        self._ws_manager = ws_manager

    # event_types 返回 None，表示订阅所有事件

    async def handle_event(self, event: TaskEvent) -> None:
        """处理事件：转发到 WebSocket"""
        conversation_uid = event.conversation_uid

        try:
            ws_message = {
                "type": "task.event",
                "payload": {
                    "task_id": event.task_id,
                    "event_type": event.event_type,
                    "timestamp": event.timestamp.isoformat(),
                    "data": event.data.model_dump(exclude_none=True) if hasattr(event.data, 'model_dump') else event.data
                }
            }

            count = await self._ws_manager.broadcast_to_conversation(
                conversation_uid, ws_message
            )

            if count > 0:
                logger.info(
                    f"事件转发 | task_id: {event.task_id}, "
                    f"event_type: {event.event_type}, "
                    f"conversation_uid: {conversation_uid}, "
                    f"recipients: {count}"
                )
        except Exception as e:
            logger.error(
                f"事件转发失败 | task_id: {event.task_id}, "
                f"event_type: {event.event_type}, error: {e}"
            )
