"""对象存储抽象接口"""

from abc import ABC, abstractmethod
from uuid import uuid4


class ObjectStorage(ABC):
    """对象存储抽象接口"""

    def generate_key(self, user_id: str | None, filename: str) -> str:
        """生成存储 key"""
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        prefix = str(user_id) if user_id else "anonymous"
        return f"{prefix}/{uuid4().hex}.{ext}" if ext else f"{prefix}/{uuid4().hex}"

    @abstractmethod
    def put_object(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        """上传文件"""
        pass

    @abstractmethod
    def get_object(self, key: str) -> bytes:
        """下载文件"""
        pass

    @abstractmethod
    def presign_put(self, key: str, content_type: str, expires: int = 3600) -> str:
        """生成预签名上传 URL"""
        pass

    @abstractmethod
    def presign_get(self, key: str, expires: int = 3600) -> str:
        """生成预签名下载 URL"""
        pass

    @abstractmethod
    def exists(self, key: str) -> bool:
        """检查文件是否存在"""
        pass

    @abstractmethod
    def delete(self, key: str) -> None:
        """删除文件"""
        pass

    @abstractmethod
    def get_public_url(self, key: str) -> str:
        """获取公网访问 URL"""
        pass
