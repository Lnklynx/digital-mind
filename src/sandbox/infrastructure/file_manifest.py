"""文件清单管理

负责管理工作区文件的元数据清单,用于增量同步。
"""

import hashlib
import json
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Dict, Optional


@dataclass
class FileMetadata:
    """文件元数据

    Attributes:
        path: 文件相对路径
        size: 文件大小(字节)
        hash: 文件内容 SHA256 哈希值
        modified_at: 最后修改时间(ISO 8601 格式字符串)
    """
    path: str
    size: int
    hash: str
    modified_at: str

    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "FileMetadata":
        """从字典创建"""
        return cls(**data)


@dataclass
class FileManifest:
    """文件清单

    Attributes:
        files: 文件路径到元数据的映射
        last_sync_at: 最后同步时间(ISO 8601 格式字符串)
    """
    files: Dict[str, FileMetadata]
    last_sync_at: str

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "files": {path: meta.to_dict() for path, meta in self.files.items()},
            "last_sync_at": self.last_sync_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FileManifest":
        """从字典创建"""
        files = {
            path: FileMetadata.from_dict(meta_dict)
            for path, meta_dict in data.get("files", {}).items()
        }
        return cls(
            files=files,
            last_sync_at=data.get("last_sync_at", ""),
        )

    def to_json(self) -> str:
        """序列化为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "FileManifest":
        """从 JSON 字符串反序列化"""
        data = json.loads(json_str)
        return cls.from_dict(data)

    @classmethod
    def empty(cls) -> "FileManifest":
        """创建空清单"""
        return cls(
            files={},
            last_sync_at=datetime.utcnow().isoformat(),
        )


def compute_file_hash(content: bytes) -> str:
    """计算文件内容的 SHA256 哈希值

    Args:
        content: 文件内容(字节)

    Returns:
        str: 十六进制哈希值
    """
    return hashlib.sha256(content).hexdigest()
