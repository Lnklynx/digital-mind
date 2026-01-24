"""
EventService: 事件服务

职责（事件领域）：
- 事件持久化
- 事件查询
- 事件相关的业务操作

注意：订阅逻辑由独立的 EventSubscriber 实现处理
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from src._infrastructure.database import async_session
from src._infrastructure.event.domain import TaskEvent
from src._shared.utils.datetime_utils import format_datetime_iso
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class EventService:
    """事件服务：持久化与查询"""

    # ========== 持久化方法 ==========

    async def persist_event(self, event: TaskEvent) -> None:
        """持久化单个事件到数据库

        Args:
            event: 要持久化的事件
        """
        from src._infrastructure.event.infrastructure.persistence.models import TaskEventModel

        try:
            async with async_session() as db:
                event_log = TaskEventModel(
                    task_id=event.task_id,
                    conversation_uid=event.conversation_uid,
                    event_type=event.event_type,
                    event_data=event.data.model_dump(exclude_none=True),
                    event_timestamp=event.timestamp,
                )

                db.add(event_log)
                await db.flush()
                logger.info(
                    f"持久化事件 | task_id: {event.task_id}, "
                    f"event_type: {event.event_type}, "
                    f"conversation_uid: {event.conversation_uid}"
                )
        except Exception as e:
            logger.error(
                f"持久化事件失败 | task_id: {event.task_id}, "
                f"event_type: {event.event_type}, error: {str(e)}",
                exc_info=True,
            )

    # ========== 查询方法 ==========

    async def get_events_by_task(
            self, db: AsyncSession, task_id: str, limit: int = 1000
    ) -> List[Dict]:
        """获取任务的所有事件，按时间戳排序

        Args:
            db: 数据库会话
            task_id: 任务ID
            limit: 返回数量限制

        Returns:
            事件列表
        """
        from src._infrastructure.event.infrastructure.persistence.models import TaskEventModel

        result = await db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.task_id == task_id,
                TaskEventModel.is_deleted == False,  # noqa: E712
            )
            .order_by(desc(TaskEventModel.event_timestamp))
            .limit(limit)
        )
        rows = result.scalars().all()
        return self._format_events(rows)

    async def get_events_by_conversation(
            self, db: AsyncSession, conversation_uid: str, limit: int = 1000
    ) -> List[Dict]:
        """获取会话的所有事件，按时间戳升序排序（最早的在前）

        Args:
            db: 数据库会话
            conversation_uid: 会话UID
            limit: 返回数量限制

        Returns:
            事件列表
        """
        from src._infrastructure.event.infrastructure.persistence.models import TaskEventModel

        result = await db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.conversation_uid == conversation_uid,
                TaskEventModel.is_deleted == False,  # noqa: E712
            )
            .order_by(TaskEventModel.event_timestamp)
            .limit(limit)
        )
        rows = result.scalars().all()
        return self._format_events(rows)

    async def get_events_by_type(
            self, db: AsyncSession, event_type: str, limit: int = 100
    ) -> List[Dict]:
        """按事件类型查询事件

        Args:
            db: 数据库会话
            event_type: 事件类型
            limit: 返回数量限制

        Returns:
            事件列表
        """
        from src._infrastructure.event.infrastructure.persistence.models import TaskEventModel

        result = await db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.event_type == event_type,
                TaskEventModel.is_deleted == False,  # noqa: E712
            )
            .order_by(desc(TaskEventModel.event_timestamp))
            .limit(limit)
        )
        rows = result.scalars().all()
        return self._format_events(rows)

    async def get_recent_events(
            self, db: AsyncSession, hours: int = 24, limit: int = 1000
    ) -> List[Dict]:
        """获取最近N小时的事件

        Args:
            db: 数据库会话
            hours: 小时数
            limit: 返回数量限制

        Returns:
            事件列表
        """
        from src._infrastructure.event.infrastructure.persistence.models import TaskEventModel

        cutoff_time = datetime.now() - timedelta(hours=hours)
        result = await db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.event_timestamp >= cutoff_time,
                TaskEventModel.is_deleted == False,  # noqa: E712
            )
            .order_by(desc(TaskEventModel.event_timestamp))
            .limit(limit)
        )
        rows = result.scalars().all()
        return self._format_events(rows)

    # ========== 私有方法 ==========

    def _format_events(self, rows: List[Any]) -> List[Dict]:
        """格式化事件列表"""
        return [
            {
                "event_uid": row.event_uid,
                "task_id": row.task_id,
                "conversation_uid": row.conversation_uid,
                "event_type": row.event_type,
                "event_data": row.event_data,
                "event_timestamp": format_datetime_iso(row.event_timestamp),
                "created_at": format_datetime_iso(row.created_at),
            }
            for row in rows
        ]


# 全局单例
event_service = EventService()
