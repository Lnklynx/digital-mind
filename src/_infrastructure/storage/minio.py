"""MinIO 对象存储实现"""

from datetime import timedelta
from io import BytesIO

from minio import Minio
from minio.error import S3Error

from .base import ObjectStorage


class MinIOStorage(ObjectStorage):
    """MinIO 对象存储"""

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool = False,
    ):
        self.client = Minio(
            endpoint, access_key=access_key, secret_key=secret_key, secure=secure
        )
        self.bucket = bucket
        self._ensure_bucket()

    def _ensure_bucket(self):
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def put_object(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        """直接上传文件数据"""
        self.client.put_object(
            self.bucket,
            key,
            BytesIO(data),
            length=len(data),
            content_type=content_type,
        )

    def get_object(self, key: str) -> bytes:
        """下载文件"""
        response = self.client.get_object(self.bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def presign_put(self, key: str, content_type: str, expires: int = 3600) -> str:
        """生成预签名上传 URL"""
        return self.client.presigned_put_object(
            self.bucket, key, expires=timedelta(seconds=expires)
        )

    def presign_get(self, key: str, expires: int = 3600) -> str:
        """生成预签名下载 URL"""
        # 添加 response-content-disposition 参数，强制浏览器内联显示而不是下载
        response_headers = {
            'response-content-disposition': 'inline'
        }
        return self.client.presigned_get_object(
            self.bucket,
            key,
            expires=timedelta(seconds=expires),
            response_headers=response_headers
        )

    def exists(self, key: str) -> bool:
        """检查文件是否存在"""
        try:
            self.client.stat_object(self.bucket, key)
            return True
        except S3Error:
            return False

    def delete(self, key: str) -> None:
        """删除文件"""
        self.client.remove_object(self.bucket, key)

    def get_public_url(self, key: str) -> str:
        """获取公网访问 URL"""
        # 注意：这里假设 endpoint 已经包含了协议 (http/https)
        # 如果是内部 endpoint，可能需要根据配置调整
        url = self.client._base_url.build("GET", self.bucket, key)
        return url


# ========== 模块级单例 ==========

_minio_storage: MinIOStorage | None = None


def get_minio_storage() -> MinIOStorage:
    """获取 MinIO 存储客户端（模块级单例）"""
    global _minio_storage
    if _minio_storage is None:
        from src._infrastructure.config import get_settings
        settings = get_settings()
        _minio_storage = MinIOStorage(
            endpoint=settings.storage.minio.minio_endpoint,
            access_key=settings.storage.minio.minio_access_key,
            secret_key=settings.storage.minio.minio_secret_key,
            bucket=settings.storage.minio.minio_bucket,
            secure=settings.storage.minio.minio_secure,
        )
    return _minio_storage
