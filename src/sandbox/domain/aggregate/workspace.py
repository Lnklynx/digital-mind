"""工作区实体

工作区为每个会话提供隔离的文件系统环境。
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class Workspace:
    """工作区实体

    职责：
    - 管理会话的工作目录
    - 跟踪工作区大小和使用情况
    - 判断工作区是否应该清理
    """
    session_id: str
    base_path: Path
    created_at: datetime = field(default_factory=datetime.now)
    last_accessed_at: datetime = field(default_factory=datetime.now)
    size_mb: float = 0.0

    @property
    def age_hours(self) -> float:
        """工作区年龄（小时）"""
        return (datetime.now() - self.created_at).total_seconds() / 3600

    @property
    def idle_hours(self) -> float:
        """空闲时间（小时）"""
        return (datetime.now() - self.last_accessed_at).total_seconds() / 3600

    def update_access(self) -> None:
        """更新访问时间"""
        self.last_accessed_at = datetime.now()

    def update_size(self, size_mb: float) -> None:
        """更新工作区大小

        Args:
            size_mb: 大小（MB）
        """
        self.size_mb = size_mb

    def should_cleanup(self, ttl_hours: int) -> bool:
        """判断是否应该清理

        Args:
            ttl_hours: 存活时间限制（小时）

        Returns:
            bool: 是否应该清理
        """
        return self.age_hours >= ttl_hours

    def get_absolute_path(self, relative_path: str) -> Path:
        """获取工作区内文件的绝对路径

        Args:
            relative_path: 相对路径

        Returns:
            Path: 绝对路径
        """
        return self.base_path / relative_path
