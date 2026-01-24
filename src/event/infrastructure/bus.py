"""
EventBus: 事件总线

职责（事件领域）：
- 事件发布/订阅机制
- 事件队列管理（供 SSE 等异步消费）
- 解耦事件发送者和接收者
"""
from __future__ import annotations
from typing import Dict, List, Callable, Optional, Awaitable
from collections import defaultdict
import asyncio

from src.event.domain import TaskEvent
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class EventBus:
    """事件总线：解耦事件发送者和接收者，管理事件队列"""

    def __init__(self):
        # task_id -> [handlers]
        self._subscribers: Dict[str, List[Callable[[TaskEvent], Awaitable[None]]]] = defaultdict(list)
        # task_id -> asyncio.Queue (用于 SSE 等异步消费)
        self._event_queues: Dict[str, asyncio.Queue] = {}
        self._initialized = True

    async def emit(self, event: TaskEvent):
        """异步发送事件到所有订阅者和事件队列"""
        task_id = event.task_id
        handlers = self._subscribers.get(task_id, [])

        # 发送到订阅的处理器（异步执行，不阻塞）
        for handler in handlers:
            try:
                await self._safe_async_handler(handler, event, task_id)
            except Exception as e:
                logger.error(f"事件处理器调度失败 | task_id: {task_id}, event_type: {event.event_type}, error: {str(e)}", exc_info=True)

        # 发送到事件队列（自动创建，确保消息不丢失）
        queue = self.get_or_create_queue(task_id)
        try:
            await queue.put(event)
        except Exception as e:
            logger.warning(f"事件队列操作失败 | task_id: {task_id}, error: {str(e)}")

    async def _safe_async_handler(self, handler: Callable, event: TaskEvent, task_id: str):
        """安全执行异步 handler"""
        try:
            await handler(event)
        except Exception as e:
            logger.error(f"事件处理器执行失败 | task_id: {task_id}, event_type: {event.event_type}, error: {str(e)}", exc_info=True)

    def subscribe(self, task_id: str, handler: Callable[[TaskEvent], Awaitable[None]]):
        """订阅特定任务的事件（仅支持异步 handler）"""
        if handler not in self._subscribers[task_id]:
            self._subscribers[task_id].append(handler)
            logger.debug(f"订阅事件 | task_id: {task_id}, handlers_count: {len(self._subscribers[task_id])}")

    def unsubscribe(self, task_id: str):
        """取消订阅特定任务的所有事件"""
        if task_id in self._subscribers:
            del self._subscribers[task_id]
            logger.debug(f"取消订阅事件 | task_id: {task_id}")

    def has_subscribers(self, task_id: str) -> bool:
        """检查是否有订阅者"""
        return len(self._subscribers.get(task_id, [])) > 0

    def get_or_create_queue(self, task_id: str) -> asyncio.Queue:
        """获取或创建事件队列（供 SSE 等异步消费）"""
        if task_id not in self._event_queues:
            queue = asyncio.Queue()
            self._event_queues[task_id] = queue
            logger.debug(f"创建事件队列 | task_id: {task_id}")
        return self._event_queues[task_id]

    def get_queue(self, task_id: str) -> Optional[asyncio.Queue]:
        """获取事件队列"""
        return self._event_queues.get(task_id)

    def remove_queue(self, task_id: str) -> None:
        """移除事件队列"""
        if task_id in self._event_queues:
            del self._event_queues[task_id]
            logger.debug(f"移除事件队列 | task_id: {task_id}")


event_bus = EventBus()
