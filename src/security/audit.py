"""
审计日志模块

提供沙箱操作的审计日志功能
"""

from typing import Any, Dict, Optional
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class AuditLogger:
    """审计日志器

    记录沙箱操作的审计日志
    """

    def __init__(self, log_name: str = "sandbox_audit"):
        """初始化审计日志器

        Args:
            log_name: 日志名称
        """
        self.logger = get_logger(log_name)

    def log_command_executed(
        self,
        command: str,
        session_id: str,
        mode: str,
        success: bool,
        **kwargs: Any,
    ) -> None:
        """记录命令执行

        Args:
            command: 执行的命令
            session_id: 会话 ID
            mode: 执行模式
            success: 是否成功
            **kwargs: 其他信息
        """
        self.logger.info(
            f"[AUDIT] 命令执行 | session={session_id} | mode={mode} | "
            f"success={success} | command={command[:100]}"
        )

    def log_command_blocked(
        self,
        command: str,
        session_id: str,
        mode: str,
        reason: str,
        **kwargs: Any,
    ) -> None:
        """记录命令被阻止

        Args:
            command: 被阻止的命令
            session_id: 会话 ID
            mode: 执行模式
            reason: 阻止原因
            **kwargs: 其他信息
        """
        risk_level = kwargs.get("risk_level", "UNKNOWN")
        self.logger.warning(
            f"[AUDIT] 命令被阻止 | session={session_id} | mode={mode} | "
            f"risk={risk_level} | reason={reason} | command={command[:100]}"
        )

    def log_file_access(
        self,
        path: str,
        session_id: str,
        mode: str,
        operation: str,
        success: bool,
        **kwargs: Any,
    ) -> None:
        """记录文件访问

        Args:
            path: 文件路径
            session_id: 会话 ID
            mode: 执行模式
            operation: 操作类型（read/write）
            success: 是否成功
            **kwargs: 其他信息
        """
        self.logger.info(
            f"[AUDIT] 文件访问 | session={session_id} | mode={mode} | "
            f"operation={operation} | success={success} | path={path}"
        )


# 全局审计日志器实例
_audit_logger: Optional[AuditLogger] = None


def init_audit_logger(log_name: str = "sandbox_audit") -> AuditLogger:
    """初始化全局审计日志器

    Args:
        log_name: 日志名称

    Returns:
        AuditLogger: 审计日志器实例
    """
    global _audit_logger
    _audit_logger = AuditLogger(log_name)
    return _audit_logger


def get_audit_logger() -> AuditLogger:
    """获取全局审计日志器

    Returns:
        AuditLogger: 审计日志器实例
    """
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = init_audit_logger()
    return _audit_logger


__all__ = [
    "AuditLogger",
    "init_audit_logger",
    "get_audit_logger",
]
