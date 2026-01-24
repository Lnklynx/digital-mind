"""工具基础设施层模型"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.persistence.base import SQLModelBase


class ToolType(str, Enum):
    API = "api"
    MCP = "mcp"
    SYSTEM = "system"
    FUNCTION = "function"


class ToolAuthType(str, Enum):
    NONE = "none"
    BEARER = "bearer"
    BASIC = "basic"
    API_KEY = "api_key"


class AgentTool(SQLModelBase, table=True):
    """用户自定义工具（支持 HTTP/MCP 等类型）"""
    __tablename__ = "cfg_agent_tool"

    tool_uid: str = Field(default_factory=lambda: uuid4().hex, unique=True, index=True)
    user_id: int = Field(index=True, description="所属用户ID")
    name: str = Field(index=True, description="工具标识符（用户内唯一）")
    display_name: str = Field(description="显示名称")
    description: str = Field(description="工具描述，用于 LLM 判断是否调用")

    input_schema: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False),
        description="输入参数 JSON Schema",
    )

    tool_type: ToolType = Field(index=True)
    config: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False),
        default={},
        description="工具类型特定配置",
    )

    auth_type: ToolAuthType = Field(default=ToolAuthType.NONE)
    auth_config: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False),
        default={},
        description="认证配置",
    )

    response_selector: Optional[str] = Field(
        default=None,
        description="响应选择器（JSONPath）",
    )

    is_enabled: bool = Field(default=True, index=True)
    extra: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False),
        default={},
    )
