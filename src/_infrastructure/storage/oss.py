"""阿里云 OSS 对象存储实现"""

import oss2

from .base import ObjectStorage


class OSSStorage(ObjectStorage):
    """阿里云 OSS 对象存储"""

    def __init__(
            self,
            access_key_id: str,
            access_key_secret: str,
            bucket: str,
            endpoint: str,
            region: str = "cn-hangzhou",
            use_https: bool = True,
    ):
        auth = oss2.Auth(access_key_id, access_key_secret)
        # 使用 HTTPS 协议
        protocol = "https" if use_https else "http"
        full_endpoint = f"{protocol}://{endpoint}"
        self.bucket_obj = oss2.Bucket(auth, full_endpoint, bucket)
        self.bucket = bucket
        self.endpoint = endpoint
        self.region = region
        self.use_https = use_https

    def put_object(
            self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        """直接上传文件数据"""
        headers = {
            'Content-Type': content_type,
            'Content-Disposition': 'inline',  # 浏览器内联显示而不是下载
        }
        self.bucket_obj.put_object(key, data, headers=headers)

    def get_object(self, key: str) -> bytes:
        """下载文件"""
        result = self.bucket_obj.get_object(key)
        return result.read()

    def get_public_url(self, key: str) -> str:
        """获取公网访问 URL（bucket 需要设置为公共读）"""
        protocol = "https" if self.use_https else "http"
        return f"{protocol}://{self.bucket}.{self.endpoint}/{key}"

    def presign_put(self, key: str, content_type: str, expires: int = 3600) -> str:
        """生成预签名上传 URL"""
        # 将 Content-Type 包含在签名中，确保上传时使用相同的 Content-Type
        headers = {'Content-Type': content_type}
        return self.bucket_obj.sign_url("PUT", key, expires, headers=headers)

    def presign_get(self, key: str, expires: int = 3600) -> str:
        """生成预签名下载 URL"""
        # 添加 response-content-disposition 参数，强制浏览器内联显示而不是下载
        params = {
            'response-content-disposition': 'inline'
        }
        return self.bucket_obj.sign_url("GET", key, expires, params=params)

    def exists(self, key: str) -> bool:
        """检查文件是否存在"""
        return self.bucket_obj.object_exists(key)

    def delete(self, key: str) -> None:
        """删除文件"""
        self.bucket_obj.delete_object(key)


# ========== 模块级单例 ==========

_oss_storage: OSSStorage | None = None


def get_oss_storage() -> OSSStorage | None:
    """获取 OSS 存储客户端（模块级单例）"""
    global _oss_storage
    if _oss_storage is None:
        from src._infrastructure.config import get_settings
        settings = get_settings()
        oss_settings = settings.storage.oss
        if not oss_settings.oss_access_key_id or not oss_settings.oss_bucket:
            return None
        _oss_storage = OSSStorage(
            access_key_id=oss_settings.oss_access_key_id,
            access_key_secret=oss_settings.oss_access_key_secret,
            bucket=oss_settings.oss_bucket,
            endpoint=oss_settings.oss_endpoint,
            region=oss_settings.oss_region,
        )
    return _oss_storage
