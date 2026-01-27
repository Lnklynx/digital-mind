"""用量基础设施层模型"""
from __future__ import annotations

from typing import Optional
from uuid import uuid4

from sqlmodel import Field

from src._infrastructure.database.base import SQLModelBase


class LLMUsage(SQLModelBase, table=True):
    """LLM API 调用 Token 消耗记录"""

    __tablename__ = "llm_usage"

    usage_id: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    conversation_id: str = Field(index=True, description="关联对话")
    task_id: Optional[str] = Field(default=None, index=True, description="关联任务")
    model: str = Field(index=True, description="模型名称")
    prompt_tokens: int = Field(default=0, description="输入 token")
    completion_tokens: int = Field(default=0, description="输出 token")
    total_tokens: int = Field(default=0, description="总计 token")
    cached_tokens: int = Field(default=0, description="缓存命中 token 数")
    cache_creation_tokens: int = Field(default=0, description="缓存创建 token 数")
    iteration: Optional[int] = Field(default=None, description="迭代次数")
    scene: str = Field(default="agent_core", index=True, description="调用场景: agent_core/summary")
