"""Conversation 模块数据模型

包含会话、消息和任务的 ORM 模型。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.database.base import SQLModelBase


class Conversation(SQLModelBase, table=True):
    """会话"""

    __tablename__ = "sys_conversation"

    conversation_uid: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    title: Optional[str] = None
    user_id: Optional[int] = Field(default=None, index=True)
    extra: Dict[str, Any] = Field(
        default={},
        sa_column=Column(JSONB, nullable=False),
        description="会话配置，如绑定的资源ID列表等",
    )


class Task(SQLModelBase, table=True):
    """任务执行记录"""

    __tablename__ = "sys_task"

    task_uid: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    task_id: str = Field(index=True, description="任务ID（与内存中的task_id一致）")
    conversation_uid: str = Field(index=True, description="会话UID")
    status: str = Field(
        index=True,
        max_length=20,
        description="任务状态：pending / running / completed / failed / cancelled",
    )
    error: Optional[str] = Field(default=None, description="错误信息")
    started_at: Optional[datetime] = Field(default=None, description="开始执行时间")
    completed_at: Optional[datetime] = Field(default=None, description="完成时间")
    duration_ms: Optional[int] = Field(default=None, description="执行耗时（毫秒）")
    extra: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="任务附加信息（JSONB）",
    )


class Message(SQLModelBase, table=True):
    """消息

    compressed 字段用于上下文压缩：
    - False: 正常消息，加载时包含
    - True: 已被压缩的消息，加载时跳过（摘要消息会替代这些消息）

    type 字段（存储在 extra 中）：
    - "summary": 压缩生成的摘要消息
    - "context": 任务上下文消息
    - 其他: 普通消息
    """

    __tablename__ = "sys_message"

    message_uid: str = Field(
        default_factory=lambda: uuid4().hex, index=True, unique=True
    )
    conversation_id: int = Field(index=True)
    role: str = Field(max_length=20)  # user / assistant / system / tool
    content: str
    raw_content: Optional[str] = Field(
        default=None, description="原始内容（tool消息摘要前的完整内容）"
    )
    compressed: bool = Field(default=False, index=True, description="是否已被压缩")
    extra: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="附加信息（JSONB）",
    )
