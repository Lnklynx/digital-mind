import base64

from src.resource.infrastructure.persistence.models import Resource, ResourceType, StorageType
from src.resource.infrastructure.persistence.resource_repo import ResourceRepo
from src.resource.infrastructure.storage import MinIOStorage, OSSStorage
from src._infrastructure.config import get_settings


class ResourceService:
    def __init__(self, minio_storage: MinIOStorage | None = None, oss_storage: OSSStorage | None = None, repo: ResourceRepo = None):
        """
        初始化资源服务

        Args:
            minio_storage: MinIO 存储实例
            oss_storage: OSS 存储实例
            repo: 资源仓库
        """
        self.minio_storage = minio_storage
        self.oss_storage = oss_storage
        self.repo = repo
        self.settings = get_settings()

    def _get_storage(self, storage_type: StorageType | None = None):
        """根据存储类型获取对应的存储实例"""
        if storage_type is None:
            # 使用配置的默认存储类型
            storage_type = StorageType.OSS if self.settings.storage_type == "oss" else StorageType.MINIO

        if storage_type == StorageType.OSS:
            if self.oss_storage is None:
                raise ValueError("OSS 存储未配置")
            return self.oss_storage
        else:
            if self.minio_storage is None:
                raise ValueError("MinIO 存储未配置")
            return self.minio_storage

    def _get_current_storage_type(self) -> StorageType:
        """获取当前配置的存储类型"""
        return StorageType.OSS if self.settings.storage_type == "oss" else StorageType.MINIO

    def presign_upload(self, user_id: int | None, filename: str, content_type: str) -> dict:
        """生成预签名上传 URL（使用当前配置的存储）"""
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
        user_id: int | None = None,
        storage_type: StorageType | None = None,
    ) -> Resource:
        """
        创建资源记录

        Args:
            storage_key: 存储键
            filename: 文件名
            content_type: 内容类型
            size: 文件大小
            user_id: 用户 ID
            storage_type: 存储类型，如果为 None 则使用当前配置
        """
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

    async def get_resource(self, resource_uid: str) -> Resource | None:
        return await self.repo.get_by_uid(resource_uid)

    async def get_resources(self, resource_uids: list[str]) -> list[Resource]:
        return await self.repo.get_by_uids(resource_uids)

    def get_preview_url(self, resource: Resource) -> str:
        """获取资源预览 URL（根据资源的存储类型）"""
        storage = self._get_storage(resource.storage_type)
        return storage.presign_get(resource.storage_key)

    def get_content_base64(self, resource: Resource) -> str:
        """获取资源内容的 base64 编码（根据资源的存储类型）"""
        storage = self._get_storage(resource.storage_type)
        data = storage.get_object(resource.storage_key)
        return base64.b64encode(data).decode("utf-8")

    def get_content_bytes(self, resource: Resource) -> bytes:
        """获取资源原始内容（根据资源的存储类型）"""
        storage = self._get_storage(resource.storage_type)
        return storage.get_object(resource.storage_key)

    async def delete_resource(self, resource_uid: str) -> bool:
        """删除资源（根据资源的存储类型）"""
        resource = await self.repo.get_by_uid(resource_uid)
        if not resource:
            return False
        storage = self._get_storage(resource.storage_type)
        storage.delete(resource.storage_key)
        await self.repo.delete(resource)
        return True

    def _detect_type(self, content_type: str) -> ResourceType:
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

