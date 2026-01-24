"""
Security module for sandbox execution, command validation, and path validation.

This module provides multi-layer defense against security vulnerabilities:
- Command validation (whitelist/blacklist, injection detection)
- Path validation (directory traversal prevention)
- Sandbox execution (Docker containers, process isolation)
- Audit logging and monitoring
"""

from .validators import CommandValidator, PathValidator, ValidationError
from .audit import AuditLogger, SecurityEvent, get_audit_logger, init_audit_logger
from .sandbox_executor import (
    SandboxExecutor,
    ExecutionContext,
    ExecutionResult,
    SandboxMode,
    SandboxLevel,
    SandboxError,
)
from .sandbox_factory import (
    SandboxFactory,
    get_factory,
    get_sandbox_executor,
    check_sandbox_health,
)
from .safe_executor import SafeCommandExecutor, safe_execute, safe_read_file, safe_write_file

__all__ = [
    # Validators
    "CommandValidator",
    "PathValidator",
    "ValidationError",
    # Audit
    "AuditLogger",
    "SecurityEvent",
    "get_audit_logger",
    "init_audit_logger",
    # Sandbox executor
    "SandboxExecutor",
    "ExecutionContext",
    "ExecutionResult",
    "SandboxMode",
    "SandboxLevel",
    "SandboxError",
    # Factory
    "SandboxFactory",
    "get_factory",
    "get_sandbox_executor",
    "check_sandbox_health",
    # Safe executor
    "SafeCommandExecutor",
    "safe_execute",
    "safe_read_file",
    "safe_write_file",
]
