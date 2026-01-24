"""Storage 模块 - 对象存储基础设施

提供对象存储的统一抽象和具体实现：
- ObjectStorage: 抽象接口
- MinIOStorage: MinIO 实现
- OSSStorage: 阿里云 OSS 实现
"""

from .base import ObjectStorage
from .minio import MinIOStorage
from .oss import OSSStorage

__all__ = ["ObjectStorage", "MinIOStorage", "OSSStorage"]
