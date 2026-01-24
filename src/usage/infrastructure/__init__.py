"""Usage Infrastructure 层

包含数据访问实现。
"""

from .persistence import UsageRepositoryImpl

# Backward compatibility alias
UsageRepo = UsageRepositoryImpl

__all__ = [
    "UsageRepositoryImpl",
    "UsageRepo",
]
