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
        return self.client.presigned_get_object(
            self.bucket, key, expires=timedelta(seconds=expires)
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
