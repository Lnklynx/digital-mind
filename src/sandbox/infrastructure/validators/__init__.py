"""
安全校验器
"""

from .security_validator import SecurityValidator, ValidationError

# 向后兼容别名
CommandValidator = SecurityValidator
PathValidator = SecurityValidator

__all__ = [
    "SecurityValidator",
    "ValidationError",
    # 向后兼容
    "CommandValidator",
    "PathValidator",
]
