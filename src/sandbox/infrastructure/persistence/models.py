"""沙箱模块数据模型

包含沙箱会话、工作区和容器使用记录的 ORM 模型。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.database.base import SQLModelBase


class SandboxSessionModel(SQLModelBase, table=True):
    """沙箱会话表

    记录每个会话的沙箱实例信息，与 Conversation 一对一关联。
    """

    __tablename__ = "apex_sandbox_instance"

    conversation_id: str = Field(
        index=True,
        unique=True,
        max_length=32,
        description="会话ID（关联 apex_conversation）"
    )
    user_id: Optional[str] = Field(
        default=None,
        index=True,
        max_length=32,
        description="用户ID"
    )
    workspace_path: str = Field(
        max_length=512,
        description="工作区路径"
    )
    status: str = Field(
        index=True,
        max_length=20,
        description="状态：idle / active / terminated"
    )
    execution_count: int = Field(
        default=0,
        description="执行次数"
    )
    last_used_at: datetime = Field(
        default_factory=datetime.now,
        description="最后使用时间"
    )
    terminated_at: Optional[datetime] = Field(
        default=None,
        description="终止时间"
    )
    workspace_restored: bool = Field(
        default=False,
        description="工作区是否已从 MinIO 恢复"
    )
    last_sync_at: Optional[datetime] = Field(
        default=None,
        description="最后同步时间"
    )
    sync_version: int = Field(
        default=0,
        description="同步版本号（用于增量同步）"
    )
    extra: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="附加信息（JSONB）"
    )


class SandboxWorkspace(SQLModelBase, table=True):
    """工作区元数据表

    记录每个会话的工作区信息，用于追踪和清理。
    """

    __tablename__ = "apex_sandbox_workspace"

    conversation_id: str = Field(
        index=True,
        unique=True,
        max_length=32,
        description="会话ID（关联 apex_conversation）"
    )
    base_path: str = Field(
        max_length=512,
        description="工作区基础路径"
    )
    size_bytes: int = Field(
        default=0,
        description="工作区大小（字节）"
    )
    file_count: int = Field(
        default=0,
        description="文件数量"
    )
    last_accessed_at: datetime = Field(
        default_factory=datetime.now,
        description="最后访问时间"
    )
    should_cleanup: bool = Field(
        default=False,
        index=True,
        description="是否应该清理"
    )
    extra: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="附加信息（JSONB）"
    )


class SandboxContainerUsage(SQLModelBase, table=True):
    """容器使用记录表

    记录每次容器执行的详细信息，用于审计和分析。
    """

    __tablename__ = "apex_sandbox_container_usage"

    container_id: str = Field(
        index=True,
        max_length=64,
        description="容器ID"
    )
    conversation_id: str = Field(
        index=True,
        max_length=32,
        description="会话ID"
    )
    command: Optional[str] = Field(
        default=None,
        description="执行的命令"
    )
    execution_time_ms: Optional[int] = Field(
        default=None,
        description="执行耗时（毫秒）"
    )
    success: Optional[bool] = Field(
        default=None,
        index=True,
        description="是否成功"
    )
    error_message: Optional[str] = Field(
        default=None,
        description="错误信息"
    )
    started_at: datetime = Field(
        default_factory=datetime.now,
        description="开始时间"
    )
    completed_at: Optional[datetime] = Field(
        default=None,
        description="完成时间"
    )
    extra: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="附加信息（JSONB）"
    )
