"""
审计日志基础设施实现
"""

import sys
from pathlib import Path

# 临时兼容：从旧位置导入
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from src.security.audit import AuditLogger, get_audit_logger, init_audit_logger

__all__ = [
    "AuditLogger",
    "get_audit_logger",
    "init_audit_logger",
]
