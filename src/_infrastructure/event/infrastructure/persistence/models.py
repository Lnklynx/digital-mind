"""Event 模块数据模型

包含事件日志的 ORM 模型。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.database.base import SQLModelBase


class TaskEventModel(SQLModelBase, table=True):
    """任务事件日志"""

    __tablename__ = "sys_task_event"

    event_uid: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    task_id: str = Field(index=True, description="任务ID")
    conversation_uid: str = Field(index=True, description="会话UID（冗余字段，便于查询）")
    event_type: str = Field(index=True, max_length=100, description="事件类型")
    event_data: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False), description="事件数据（JSONB）"
    )
    event_timestamp: datetime = Field(
        index=True,
        description="事件时间戳（从事件中提取，用于排序）",
    )
