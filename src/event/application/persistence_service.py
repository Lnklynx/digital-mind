"""
EventPersistenceService: 事件持久化服务

职责（事件领域）：
- 订阅事件并自动持久化
- 管理异步持久化任务
- 处理持久化错误
"""
from __future__ import annotations

from src.event.infrastructure import event_bus
from src.event.domain import TaskEvent
from src._infrastructure.persistence.models import TaskEvent as TaskEventModel
from src._infrastructure.persistence import async_session
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class EventPersistenceService:
    """事件持久化服务：订阅事件并自动持久化到数据库"""

    def __init__(self, auto_enable: bool = True):
        """初始化事件持久化服务
        
        Args:
            auto_enable: 是否自动启用事件持久化，默认为 True
        """
        self._enabled = False
        if auto_enable:
            self.enable()

    def enable(self) -> None:
        """启用事件持久化"""
        self._enabled = True
        logger.info("EventPersistenceService 已启用事件持久化")

    def shutdown(self) -> None:
        """关闭服务，清理资源"""
        self._enabled = False
        logger.info("EventPersistenceService 已关闭")

    def subscribe_for_persistence(self, task_id: str, conversation_uid: str) -> None:
        """
        订阅事件并自动持久化
        
        在任务创建时调用，为特定任务注册持久化处理器
        """
        if not self._enabled:
            logger.debug(f"事件持久化未启用，跳过订阅 | task_id: {task_id}")
            return

        async def persistence_handler(event: TaskEvent) -> None:
            """异步事件处理器：持久化事件"""
            await self._persist_event(event, conversation_uid)

        event_bus.subscribe(task_id, persistence_handler)
        logger.debug(f"注册事件持久化处理器 | task_id: {task_id}")

    async def _persist_event(self, event: TaskEvent, conversation_uid: str) -> None:
        """持久化单个事件到数据库"""
        try:
            async with async_session() as db:
                event_log = TaskEventModel(
                    task_id=event.task_id,
                    conversation_uid=conversation_uid,
                    event_type=event.event_type,
                    event_data=event.data.model_dump(exclude_none=True),
                    event_timestamp=event.timestamp
                )

                db.add(event_log)
                await db.flush()
                logger.debug(
                    f"持久化事件 | task_id: {event.task_id}, "
                    f"event_type: {event.event_type}, conversation_uid: {conversation_uid}"
                )
        except Exception as e:
            logger.error(
                f"持久化事件失败 | task_id: {event.task_id}, "
                f"event_type: {event.event_type}, conversation_uid: {conversation_uid}, "
                f"error: {str(e)}",
                exc_info=True
            )
