"""Resource 模块 - 资源管理

职责：资源元数据的 CRUD 管理

注意：对象存储实现（MinIO/OSS）已移至 _infrastructure.storage
"""

from .application.resource_service import ResourceService
from .infrastructure.persistence.models import Resource, ResourceType, StorageType

__all__ = ["Resource", "ResourceType", "StorageType", "ResourceService"]
