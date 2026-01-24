from enum import Enum
from typing import Any
from uuid import uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from src._infrastructure.persistence.base import SQLModelBase


class ResourceType(str, Enum):
    IMAGE = "image"
    DOCUMENT = "document"
    AUDIO = "audio"
    OTHER = "other"


class StorageType(str, Enum):
    """存储类型"""
    MINIO = "minio"
    OSS = "oss"


class Resource(SQLModelBase, table=True):
    __tablename__ = "biz_resource"

    resource_uid: str = Field(default_factory=lambda: uuid4().hex, index=True, unique=True)
    user_id: int | None = Field(default=None, index=True)
    filename: str
    content_type: str
    size: int
    resource_type: ResourceType = Field(default=ResourceType.OTHER, index=True)
    storage_type: StorageType = Field(default=StorageType.MINIO, index=True)  # 新增：存储类型
    storage_key: str = Field(unique=True)
    extracted_text: str | None = Field(default=None)
    extra: dict[str, Any] = Field(default={}, sa_column=Column(JSONB, nullable=False))
