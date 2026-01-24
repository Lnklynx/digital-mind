"""
EventBus: 事件总线

职责（事件领域）：
- 事件发布/订阅机制
- 支持 EventSubscriber 协议（按事件类型过滤）
- 事件队列管理（供 SSE 等异步消费）
- 解耦事件发送者和接收者
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, Optional
import asyncio

from src._infrastructure.event.domain import TaskEvent
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src._infrastructure.event.domain import EventSubscriber

logger = get_logger(__name__)


class EventBus:
    """事件总线：解耦事件发送者和接收者，管理事件队列"""

    def __init__(self):
        # EventSubscriber 订阅者列表
        self._subscribers: List["EventSubscriber"] = []
        # task_id -> asyncio.Queue (用于 SSE 等异步消费)
        self._event_queues: Dict[str, asyncio.Queue] = {}
        self._initialized = True

    async def emit(self, event: TaskEvent):
        """异步发送事件到所有订阅者和事件队列"""
        task_id = event.task_id

        # 1. 发送到所有订阅者（由订阅者自行判断是否处理）
        for subscriber in self._subscribers:
            if subscriber.should_handle(event):
                await self._safe_handle(subscriber, event)

        # 2. 发送到事件队列（自动创建，确保消息不丢失）
        queue = self.get_or_create_queue(task_id)
        try:
            await queue.put(event)
        except Exception as e:
            logger.warning(f"事件队列操作失败 | task_id: {task_id}, error: {str(e)}")

    async def _safe_handle(self, subscriber: "EventSubscriber", event: TaskEvent):
        """安全执行订阅者的事件处理"""
        try:
            await subscriber.handle_event(event)
        except Exception as e:
            subscriber_name = subscriber.__class__.__name__
            logger.error(
                f"订阅者处理事件失败 | subscriber: {subscriber_name}, "
                f"task_id: {event.task_id}, event_type: {event.event_type}, "
                f"error: {str(e)}",
                exc_info=True
            )

    def register_subscriber(self, subscriber: "EventSubscriber") -> None:
        """注册 EventSubscriber 订阅者
        
        Args:
            subscriber: 实现 EventSubscriber 协议的订阅者
        """
        if subscriber not in self._subscribers:
            self._subscribers.append(subscriber)
            subscriber_name = subscriber.__class__.__name__
            event_types = subscriber.event_types
            if event_types:
                logger.info(f"订阅者注册 | subscriber: {subscriber_name}, event_types: {event_types}")
            else:
                logger.info(f"订阅者注册 | subscriber: {subscriber_name}, event_types: ALL")

    def unregister_subscriber(self, subscriber: "EventSubscriber") -> None:
        """注销订阅者
        
        Args:
            subscriber: 要注销的订阅者
        """
        if subscriber in self._subscribers:
            self._subscribers.remove(subscriber)
            subscriber_name = subscriber.__class__.__name__
            logger.info(f"订阅者注销 | subscriber: {subscriber_name}")

    def get_or_create_queue(self, task_id: str) -> asyncio.Queue:
        """获取或创建事件队列（供 SSE 等异步消费）"""
        if task_id not in self._event_queues:
            queue = asyncio.Queue()
            self._event_queues[task_id] = queue
            logger.info(f"创建事件队列 | task_id: {task_id}")
        return self._event_queues[task_id]

    def get_queue(self, task_id: str) -> Optional[asyncio.Queue]:
        """获取事件队列"""
        return self._event_queues.get(task_id)

    def remove_queue(self, task_id: str) -> None:
        """移除事件队列"""
        if task_id in self._event_queues:
            del self._event_queues[task_id]
            logger.info(f"移除事件队列 | task_id: {task_id}")


event_bus = EventBus()
