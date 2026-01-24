"""EventBus 到 WebSocket 的桥接器"""

from typing import TYPE_CHECKING, Dict, Callable, Awaitable
import asyncio

from src.event import event_bus, TaskEvent
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.websocket.infrastructure.ws_manager import WebSocketManager

logger = get_logger(__name__)


class EventBridge:
    """EventBus 与 WebSocket 的桥接器
    
    负责将EventBus中的TaskEvent转发到WebSocket订阅者。
    为每个任务建立桥接，任务完成后自动清理。
    """
    
    def __init__(self, ws_manager: "WebSocketManager"):
        self._ws_manager = ws_manager
        # 已建立桥接的任务：task_id -> conversation_uid
        self._task_bridges: Dict[str, str] = {}
    
    def setup_task_bridge(self, task_id: str, conversation_uid: str) -> None:
        """为任务建立事件桥接
        
        Args:
            task_id: 任务ID
            conversation_uid: 会话UID
        """
        if task_id in self._task_bridges:
            logger.warning(f"任务桥接已存在 | task_id: {task_id}")
            return
        
        self._task_bridges[task_id] = conversation_uid
        
        async def forward_to_websocket(event: TaskEvent) -> None:
            """将TaskEvent转发到WebSocket"""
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
                
                logger.debug(
                    f"事件转发 | task_id: {task_id}, "
                    f"event_type: {event.event_type}, "
                    f"recipients: {count}"
                )
                
                # 检查是否为结束事件，自动清理桥接
                if event.event_type in ("status.task.completed", "status.task.failed"):
                    self._cleanup_bridge(task_id)
                    
            except Exception as e:
                logger.error(f"事件转发失败 | task_id: {task_id}, error: {e}")
        
        # 订阅EventBus
        event_bus.subscribe(task_id, forward_to_websocket)
        
        logger.info(f"建立事件桥接 | task_id: {task_id}, conversation: {conversation_uid}")
    
    def _cleanup_bridge(self, task_id: str) -> None:
        """清理任务桥接"""
        if task_id in self._task_bridges:
            del self._task_bridges[task_id]
            event_bus.unsubscribe(task_id)
            logger.debug(f"清理事件桥接 | task_id: {task_id}")
    
    def get_task_conversation(self, task_id: str) -> str | None:
        """获取任务对应的会话UID"""
        return self._task_bridges.get(task_id)
    
    @property
    def active_bridges_count(self) -> int:
        """活跃桥接数"""
        return len(self._task_bridges)
