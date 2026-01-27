"""资源服务 - 资源元数据管理

负责资源元数据的 CRUD，存储实现委托给 ObjectStorage。
"""

import base64

from src._infrastructure.config import get_settings
from src._infrastructure.storage import MinIOStorage, ObjectStorage, OSSStorage
from src.resource.infrastructure.persistence.models import (
    Resource,
    ResourceType,
    StorageType,
)
from src.resource.infrastructure.persistence.resource_repo import ResourceRepo


class ResourceService:
    """资源服务

    负责资源元数据管理，存储操作委托给 ObjectStorage 实现。
    """

    def __init__(self):
        """初始化资源服务"""
        from src.resource.infrastructure.persistence.resource_repo import resource_repo
        self.repo = resource_repo
        self.settings = get_settings()

    def _get_storage(self, storage_type: StorageType | None = None) -> ObjectStorage:
        """根据存储类型获取对应的存储实例"""
        from src._infrastructure.storage import get_storage, get_oss_storage, get_minio_storage
        
        if storage_type is None:
            storage_type = self._get_current_storage_type()

        if storage_type == StorageType.OSS:
            storage = get_oss_storage()
            if storage is None:
                raise ValueError("OSS 存储未配置")
            return storage
        else:
            return get_minio_storage()

    def _get_current_storage_type(self) -> StorageType:
        """获取当前配置的存储类型"""
        return (
            StorageType.OSS
            if self.settings.storage_type == "oss"
            else StorageType.MINIO
        )

    def presign_upload(
        self, user_id: str | None, filename: str, content_type: str
    ) -> dict:
        """生成预签名上传 URL"""
        storage = self._get_storage()
        storage_key = storage.generate_key(user_id, filename)
        upload_url = storage.presign_put(storage_key, content_type)
        return {
            "upload_url": upload_url,
            "storage_key": storage_key,
            "storage_type": self._get_current_storage_type().value,
            "expires_in": 3600,
        }

    async def create_resource(
        self,
        storage_key: str,
        filename: str,
        content_type: str,
        size: int,
        user_id: str | None = None,
        storage_type: StorageType | None = None,
    ) -> Resource:
        """创建资源记录"""
        if storage_type is None:
            storage_type = self._get_current_storage_type()

        storage = self._get_storage(storage_type)
        if not storage.exists(storage_key):
            raise ValueError(f"文件不存在: {storage_key}")

        resource_type = self._detect_type(content_type)
        resource = Resource(
            user_id=user_id,
            filename=filename,
            content_type=content_type,
            size=size,
            resource_type=resource_type,
            storage_type=storage_type,
            storage_key=storage_key,
        )
        return await self.repo.create(resource)

    async def get_resource(self, resource_id: str) -> Resource | None:
        """获取单个资源"""
        return await self.repo.get_by_id(resource_id)

    async def get_resources(self, resource_ids: list[str]) -> list[Resource]:
        """批量获取资源"""
        return await self.repo.get_by_ids(resource_ids)

    def get_preview_url(self, resource: Resource) -> str:
        """获取资源预览 URL"""
        storage = self._get_storage(resource.storage_type)
        return storage.presign_get(resource.storage_key)

    def get_content_base64(self, resource: Resource) -> str:
        """获取资源内容的 base64 编码"""
        storage = self._get_storage(resource.storage_type)
        data = storage.get_object(resource.storage_key)
        return base64.b64encode(data).decode("utf-8")

    def get_content_bytes(self, resource: Resource) -> bytes:
        """获取资源原始内容"""
        storage = self._get_storage(resource.storage_type)
        return storage.get_object(resource.storage_key)

    async def delete_resource(self, resource_id: str) -> bool:
        """删除资源"""
        resource = await self.repo.get_by_id(resource_id)
        if not resource:
            return False
        storage = self._get_storage(resource.storage_type)
        storage.delete(resource.storage_key)
        await self.repo.delete(resource)
        return True

    def _detect_type(self, content_type: str) -> ResourceType:
        """检测资源类型"""
        if content_type.startswith("image/"):
            return ResourceType.IMAGE
        if content_type.startswith("audio/"):
            return ResourceType.AUDIO
        if content_type in (
            "application/pdf",
            "text/plain",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ):
            return ResourceType.DOCUMENT
        return ResourceType.OTHER


# 全局单例
resource_service = ResourceService()
