"""通用数据模型

此文件只包含跨模块共享的通用模型。
业务模型已迁移到各自的界限上下文：
- conversation/infrastructure/database/models.py: Conversation, Message, Task, TaskEvent
- agent_core/agent/infrastructure/database/models.py: AgentConfigModel
- knowledge/infrastructure/database/models.py: KnowledgeBase, Document, DocumentChunk
- resource/infrastructure/database/models.py: Resource
- usage/infrastructure/database/models.py: LLMUsage
"""

from __future__ import annotations

from typing import Optional
from uuid import uuid4

from sqlmodel import Field

from .base import SQLModelBase


class User(SQLModelBase, table=True):
    """用户（预留，当前可选用）"""

    __tablename__ = "sys_user"

    user_uid: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    name: Optional[str] = None
