"""LLM 模块的数据模型"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.database.base import SQLModelBase


class ModelCategory(str, Enum):
    """模型分类"""

    TEXT = "text"
    VISION = "vision"
    EMBEDDING = "embedding"
    AUDIO = "audio"
    MULTIMODAL = "multimodal"
    IMAGEGEN = "imagegen"  # 图像生成


class LLMConfig(SQLModelBase, table=True):
    """LLM 模型配置"""

    __tablename__ = "llm_config"

    config_id: str = Field(default_factory=lambda: uuid4().hex, unique=True, index=True)

    name: str = Field(unique=True, index=True, description="配置名称，调用时使用")
    provider: str = Field(index=True, description="平台/供应商：openai, qwen, ollama等")
    model: str = Field(description="模型名称：gpt-4o, qwen3.5-plus等")
    category: str = Field(default=ModelCategory.TEXT, index=True, description="模型分类")

    api_key: Optional[str] = Field(default=None, description="API密钥")
    base_url: Optional[str] = Field(default=None, description="请求地址")

    is_enabled: bool = Field(default=True, index=True)
    is_default: bool = Field(default=False, index=True)

    config: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False),
        default={},
        description="平台特有配置，如use_http等",
    )

    description: Optional[str] = Field(default=None)
    extra: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=False),
        default={},
        description="其他元数据",
    )
