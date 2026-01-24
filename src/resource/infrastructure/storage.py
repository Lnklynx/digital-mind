from datetime import timedelta
from uuid import uuid4

from minio import Minio
from minio.error import S3Error
import oss2


class MinIOStorage:
    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str, secure: bool = False):
        self.client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=secure)
        self.bucket = bucket
        self._ensure_bucket()

    def _ensure_bucket(self):
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def generate_key(self, user_id: int | None, filename: str) -> str:
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        prefix = str(user_id) if user_id else "anonymous"
        return f"{prefix}/{uuid4().hex}.{ext}" if ext else f"{prefix}/{uuid4().hex}"

    def presign_put(self, key: str, content_type: str, expires: int = 3600) -> str:
        return self.client.presigned_put_object(
            self.bucket, key, expires=timedelta(seconds=expires)
        )

    def presign_get(self, key: str, expires: int = 3600) -> str:
        return self.client.presigned_get_object(
            self.bucket, key, expires=timedelta(seconds=expires)
        )

    def exists(self, key: str) -> bool:
        try:
            self.client.stat_object(self.bucket, key)
            return True
        except S3Error:
            return False

    def delete(self, key: str):
        self.client.remove_object(self.bucket, key)

    def get_object(self, key: str) -> bytes:
        response = self.client.get_object(self.bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def put_object(self, key: str, data: bytes, content_type: str = "application/octet-stream"):
        """直接上传文件数据"""
        from io import BytesIO
        self.client.put_object(
            self.bucket,
            key,
            BytesIO(data),
            length=len(data),
            content_type=content_type
        )


class OSSStorage:
    """阿里云 OSS 存储"""

    def __init__(
            self,
            access_key_id: str,
            access_key_secret: str,
            bucket: str,
            endpoint: str,
            region: str = "cn-hangzhou",
    ):
        auth = oss2.Auth(access_key_id, access_key_secret)
        self.bucket_obj = oss2.Bucket(auth, endpoint, bucket)
        self.bucket = bucket
        self.endpoint = endpoint
        self.region = region

    def generate_key(self, user_id: int | None, filename: str) -> str:
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        prefix = str(user_id) if user_id else "anonymous"
        return f"{prefix}/{uuid4().hex}.{ext}" if ext else f"{prefix}/{uuid4().hex}"

    def put_object(self, key: str, data: bytes, content_type: str = "application/octet-stream"):
        """直接上传文件数据"""
        self.bucket_obj.put_object(key, data)

    def get_public_url(self, key: str) -> str:
        """获取公网访问 URL（bucket 需要设置为公共读）"""
        return f"https://{self.bucket}.{self.endpoint}/{key}"

    def presign_put(self, key: str, content_type: str, expires: int = 3600) -> str:
        """生成预签名上传 URL"""
        return self.bucket_obj.sign_url("PUT", key, expires)

    def presign_get(self, key: str, expires: int = 3600) -> str:
        """生成预签名下载 URL"""
        return self.bucket_obj.sign_url("GET", key, expires)

    def exists(self, key: str) -> bool:
        """检查文件是否存在"""
        return self.bucket_obj.object_exists(key)

    def delete(self, key: str):
        """删除文件"""
        self.bucket_obj.delete_object(key)

    def get_object(self, key: str) -> bytes:
        """下载文件"""
        result = self.bucket_obj.get_object(key)
        return result.read()
