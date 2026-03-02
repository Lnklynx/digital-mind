"""Storage 模块 - 对象存储基础设施

提供对象存储的统一抽象和具体实现：
- ObjectStorage: 抽象接口
- MinIOStorage: MinIO 实现
- OSSStorage: 阿里云 OSS 实现
"""

from .base import ObjectStorage
from .minio import MinIOStorage, get_minio_storage
from .oss import OSSStorage, get_oss_storage


def get_storage() -> ObjectStorage:
    """获取当前配置的存储客户端（单例）"""
    from src._infrastructure.config import get_settings
    settings = get_settings()

    if settings.storage.storage_type == "oss":
        storage = get_oss_storage()
        if storage is None:
            raise ValueError("OSS 配置不完整，请检查环境变量")
        return storage
    else:
        return get_minio_storage()


__all__ = ["ObjectStorage", "MinIOStorage", "OSSStorage", "get_storage", "get_minio_storage", "get_oss_storage"]
