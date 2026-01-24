"""数据库模型基类"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class SQLModelBase(SQLModel):
    """基类：所有模型共享的配置

    约定：
    - 所有表都有自增主键 id（仅内部使用）
    - is_deleted 逻辑删除标记
    - created_at / updated_at 时间戳
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    is_deleted: bool = Field(default=False, index=True)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    class Config:
        arbitrary_types_allowed = True

