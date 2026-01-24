"""
EventPersistenceSubscriber: 事件持久化订阅者

职责：
- 订阅所有事件并持久化到数据库
- 通过 EventService 执行实际的持久化操作
"""
from __future__ import annotations

from src._infrastructure.event.domain import EventSubscriber, TaskEvent
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class EventPersistenceSubscriber(EventSubscriber):
    """事件持久化订阅者：订阅所有事件并持久化"""

    def __init__(self):
        logger.info("EventPersistenceSubscriber 初始化")

    async def handle_event(self, event: TaskEvent) -> None:
        """处理事件：持久化到数据库"""
        from src._infrastructure.event.application.event_service import event_service
        await event_service.persist_event(event)

    def shutdown(self) -> None:
        """关闭订阅者"""
        logger.info("EventPersistenceSubscriber 已关闭")


# 全局单例
persistence_subscriber = EventPersistenceSubscriber()
