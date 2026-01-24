"""
EventQueryService: 事件查询服务

职责（事件领域）：
- 查询任务事件
- 查询会话事件
- 按类型查询事件
- 查询最近事件
"""
from __future__ import annotations

from typing import List, Dict
from datetime import datetime, timedelta
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src._infrastructure.persistence.models import TaskEvent as TaskEventModel
from src._shared.utils.logger import get_logger
from src._shared.utils.datetime_utils import format_datetime_iso

logger = get_logger(__name__)


class EventQueryService:
    """事件查询服务"""

    def __init__(self, db: AsyncSession):
        self._db = db

    async def get_events_by_task(self, task_id: str, limit: int = 1000) -> List[Dict]:
        """获取任务的所有事件，按时间戳排序"""
        result = await self._db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.task_id == task_id,
                TaskEventModel.is_deleted == False  # noqa: E712
            )
            .order_by(desc(TaskEventModel.event_timestamp))
            .limit(limit)
        )
        rows = result.scalars().all()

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

    async def get_events_by_conversation(
        self, conversation_uid: str, limit: int = 1000
    ) -> List[Dict]:
        """获取会话的所有事件，按时间戳升序排序（最早的在前）"""
        result = await self._db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.conversation_uid == conversation_uid,
                TaskEventModel.is_deleted == False  # noqa: E712
            )
            .order_by(TaskEventModel.event_timestamp)
            .limit(limit)
        )
        rows = result.scalars().all()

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

    async def get_events_by_type(
        self, event_type: str, limit: int = 100
    ) -> List[Dict]:
        """按事件类型查询事件"""
        result = await self._db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.event_type == event_type,
                TaskEventModel.is_deleted == False  # noqa: E712
            )
            .order_by(desc(TaskEventModel.event_timestamp))
            .limit(limit)
        )
        rows = result.scalars().all()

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

    async def get_recent_events(
        self, hours: int = 24, limit: int = 1000
    ) -> List[Dict]:
        """获取最近N小时的事件"""
        cutoff_time = datetime.now() - timedelta(hours=hours)
        result = await self._db.execute(
            select(TaskEventModel)
            .where(
                TaskEventModel.event_timestamp >= cutoff_time,
                TaskEventModel.is_deleted == False  # noqa: E712
            )
            .order_by(desc(TaskEventModel.event_timestamp))
            .limit(limit)
        )
        rows = result.scalars().all()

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

