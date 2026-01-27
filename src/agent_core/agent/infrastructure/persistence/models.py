"""Agent 模块数据模型

包含 Agent 配置的 ORM 模型。
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.database.base import SQLModelBase


class AgentType(str, Enum):
    """Agent 类型"""

    DEFAULT = "default"


class AgentConfigModel(SQLModelBase, table=True):
    """Agent 配置"""

    __tablename__ = "apex_agent"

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
