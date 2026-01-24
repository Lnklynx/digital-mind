"""核心业务数据模型

此文件保留核心业务模型，部分模型已迁移到各自模块：
- knowledge/_infrastructure/persistence/models.py: KnowledgeBase, Document, DocumentChunk
- llm/models.py: LLMConfig, ModelCategory
- tools/_infrastructure/models.py: AgentTool, ToolType, ToolAuthType
- usage/_infrastructure/models.py: LLMUsage
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from .base import SQLModelBase


class User(SQLModelBase, table=True):
    """用户（预留，当前可选用）"""

    __tablename__ = "sys_user"

    user_uid: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    name: Optional[str] = None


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
    raw_content: Optional[str] = Field(default=None, description="原始内容（tool消息摘要前的完整内容）")
    compressed: bool = Field(default=False, index=True, description="是否已被压缩")
    extra: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="附加信息（JSONB）",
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


class TaskEvent(SQLModelBase, table=True):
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


class AgentType(str, Enum):
    """Agent 类型"""

    DEFAULT = "default"


class AgentConfigModel(SQLModelBase, table=True):
    """Agent 配置"""

    __tablename__ = "cfg_agent"

    agent_id: str = Field(unique=True, index=True, description="Agent 唯一标识")
    name: str = Field(description="显示名称")
    description: Optional[str] = Field(default=None)
    agent_type: str = Field(
        default=AgentType.DEFAULT, index=True, description="Agent 类型"
    )

    llm_config: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False),
        description="LLM 配置: {provider, model, temperature}",
    )
    ui_config: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="UI 配置: {icon, color, avatar}",
    )

    builtin_tools: List[str] = Field(
        default=[],
        sa_column=Column(JSONB, nullable=False),
        description="启用的内置工具ID列表",
    )
    max_iterations: int = Field(default=10, description="最大迭代次数")
    system_prompt: Optional[str] = Field(default=None, description="系统提示词")

    config_data: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="扩展配置: {features, context, memory, ...}",
    )

    enabled: bool = Field(default=True, index=True)
