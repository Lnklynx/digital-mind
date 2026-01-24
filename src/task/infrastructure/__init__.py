"""Task Infrastructure 层

包含数据访问实现。
"""

from .persistence import TaskRepositoryImpl

__all__ = [
    "TaskRepositoryImpl",
]
