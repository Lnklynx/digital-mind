"""
Audit logging and security event tracking.

Provides structured logging of all security-relevant events including:
- Command executions (approved and rejected)
- File operations
- Validation failures
- Resource usage
- Anomaly detection
"""

import json
import logging
from datetime import datetime
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
from typing import Optional, Dict, Any
from logging.handlers import RotatingFileHandler


class EventType(Enum):
    """Types of security events"""
    COMMAND_EXECUTED = "command_executed"
    COMMAND_BLOCKED = "command_blocked"
    FILE_READ = "file_read"
    FILE_WRITE = "file_write"
    FILE_BLOCKED = "file_blocked"
    VALIDATION_FAILED = "validation_failed"
    SANDBOX_CREATED = "sandbox_created"
    SANDBOX_DESTROYED = "sandbox_destroyed"
    RESOURCE_LIMIT_HIT = "resource_limit_hit"
    ANOMALY_DETECTED = "anomaly_detected"


class SandboxMode(Enum):
    """Sandbox execution mode"""
    CLIENT_SIDE = "client"
    SERVER_SIDE = "server"


@dataclass
class SecurityEvent:
    """
    A security event record.

    Attributes:
        timestamp: ISO8601 timestamp
        event_type: Type of event
        mode: Sandbox mode (client or server)
        session_id: Session/conversation ID
        user_id: User identifier (optional)
        command: Command that was executed/blocked (optional)
        path: File path accessed (optional)
        result: Result of operation (success, blocked, error)
        risk_level: Risk level (LOW, MEDIUM, HIGH, CRITICAL)
        details: Additional context
        resource_usage: CPU, memory, duration metrics (optional)
    """
    timestamp: str
    event_type: EventType
    mode: SandboxMode
    session_id: str
    result: str  # success, blocked, error
    risk_level: str  # LOW, MEDIUM, HIGH, CRITICAL
    user_id: Optional[str] = None
    command: Optional[str] = None
    path: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    resource_usage: Optional[Dict[str, Any]] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization"""
        data = asdict(self)
        # Convert enums to strings
        data["event_type"] = self.event_type.value
        data["mode"] = self.mode.value
        return data


class AuditLogger:
    """
    Structured audit logger for security events.

    Features:
    - JSON-formatted logs for easy parsing
    - Rotating file handler to manage disk space
    - Separate loggers for client and server events
    - Optional database persistence (future enhancement)
    """

    def __init__(
        self,
        log_file: Optional[str] = None,
        max_bytes: int = 100 * 1024 * 1024,  # 100MB
        backup_count: int = 5,
        enable_console: bool = False
    ):
        """
        Initialize audit logger.

        Args:
            log_file: Path to log file, or None to use default
            max_bytes: Maximum size per log file before rotation
            backup_count: Number of backup files to keep
            enable_console: Also log to console (for development)
        """
        self.log_file = log_file or self._default_log_file()

        # Create logger
        self.logger = logging.getLogger("security_audit")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False  # Don't propagate to root logger

        # Clear any existing handlers
        self.logger.handlers.clear()

        # Add rotating file handler
        log_path = Path(self.log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8"
        )
        file_handler.setLevel(logging.INFO)

        # JSON formatter
        formatter = logging.Formatter('%(message)s')
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)

        # Optional console handler
        if enable_console:
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            console_handler.setFormatter(formatter)
            self.logger.addHandler(console_handler)

    def _default_log_file(self) -> str:
        """Get default log file path"""
        # Try to use ~/.cowork/audit.log
        home = Path.home()
        cowork_dir = home / ".cowork"
        cowork_dir.mkdir(exist_ok=True)
        return str(cowork_dir / "audit.log")

    def log_event(self, event: SecurityEvent) -> None:
        """
        Log a security event.

        Args:
            event: SecurityEvent to log
        """
        # Convert to JSON
        event_json = json.dumps(event.to_dict(), ensure_ascii=False)

        # Log at appropriate level based on risk
        if event.risk_level in ("HIGH", "CRITICAL"):
            self.logger.warning(event_json)
        else:
            self.logger.info(event_json)

    def log_command_executed(
        self,
        command: str,
        session_id: str,
        mode: SandboxMode,
        success: bool,
        user_id: Optional[str] = None,
        resource_usage: Optional[Dict[str, Any]] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log a command execution event"""
        event = SecurityEvent(
            timestamp=datetime.utcnow().isoformat(),
            event_type=EventType.COMMAND_EXECUTED,
            mode=mode,
            session_id=session_id,
            user_id=user_id,
            command=command,
            result="success" if success else "error",
            risk_level="LOW" if success else "MEDIUM",
            details=details,
            resource_usage=resource_usage
        )
        self.log_event(event)

    def log_command_blocked(
        self,
        command: str,
        session_id: str,
        mode: SandboxMode,
        reason: str,
        risk_level: str = "HIGH",
        user_id: Optional[str] = None
    ) -> None:
        """Log a blocked command"""
        event = SecurityEvent(
            timestamp=datetime.utcnow().isoformat(),
            event_type=EventType.COMMAND_BLOCKED,
            mode=mode,
            session_id=session_id,
            user_id=user_id,
            command=command,
            result="blocked",
            risk_level=risk_level,
            details={"reason": reason}
        )
        self.log_event(event)

    def log_file_access(
        self,
        path: str,
        session_id: str,
        mode: SandboxMode,
        operation: str,  # read or write
        success: bool,
        user_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log a file access event"""
        event_type = EventType.FILE_READ if operation == "read" else EventType.FILE_WRITE

        event = SecurityEvent(
            timestamp=datetime.utcnow().isoformat(),
            event_type=event_type,
            mode=mode,
            session_id=session_id,
            user_id=user_id,
            path=path,
            result="success" if success else "blocked",
            risk_level="LOW" if success else "MEDIUM",
            details=details
        )
        self.log_event(event)

    def log_validation_failed(
        self,
        session_id: str,
        mode: SandboxMode,
        validation_type: str,  # command or path
        value: str,
        reason: str,
        risk_level: str = "HIGH",
        user_id: Optional[str] = None
    ) -> None:
        """Log a validation failure"""
        event = SecurityEvent(
            timestamp=datetime.utcnow().isoformat(),
            event_type=EventType.VALIDATION_FAILED,
            mode=mode,
            session_id=session_id,
            user_id=user_id,
            command=value if validation_type == "command" else None,
            path=value if validation_type == "path" else None,
            result="blocked",
            risk_level=risk_level,
            details={"validation_type": validation_type, "reason": reason}
        )
        self.log_event(event)

    def log_anomaly(
        self,
        session_id: str,
        mode: SandboxMode,
        anomaly_type: str,
        description: str,
        risk_level: str = "HIGH",
        user_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log an anomaly detection event"""
        event = SecurityEvent(
            timestamp=datetime.utcnow().isoformat(),
            event_type=EventType.ANOMALY_DETECTED,
            mode=mode,
            session_id=session_id,
            user_id=user_id,
            result="detected",
            risk_level=risk_level,
            details={"anomaly_type": anomaly_type, "description": description, **(details or {})}
        )
        self.log_event(event)


# Global audit logger instance
_audit_logger: Optional[AuditLogger] = None


def get_audit_logger() -> AuditLogger:
    """Get the global audit logger instance"""
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


def init_audit_logger(
    log_file: Optional[str] = None,
    max_bytes: int = 100 * 1024 * 1024,
    backup_count: int = 5,
    enable_console: bool = False
) -> AuditLogger:
    """
    Initialize the global audit logger.

    Args:
        log_file: Path to log file
        max_bytes: Maximum size per log file before rotation
        backup_count: Number of backup files to keep
        enable_console: Also log to console

    Returns:
        Initialized AuditLogger instance
    """
    global _audit_logger
    _audit_logger = AuditLogger(
        log_file=log_file,
        max_bytes=max_bytes,
        backup_count=backup_count,
        enable_console=enable_console
    )
    return _audit_logger
