"""沙箱领域事件

领域事件表示沙箱中发生的重要业务事实。
"""
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4


@dataclass
class DomainEvent:
    """领域事件基类"""

    event_id: str
    event_type: str
    occurred_at: datetime

    def __init__(self, event_type: str):
        self.event_id = uuid4().hex
        self.event_type = event_type
        self.occurred_at = datetime.now()


@dataclass
class ContainerCreated(DomainEvent):
    """容器创建事件

    当新容器被创建并准备就绪时发布。
    """

    container_id: str
    session_id: str | None

    def __init__(self, container_id: str, session_id: str | None = None):
        super().__init__("sandbox.container.created")
        self.container_id = container_id
        self.session_id = session_id


@dataclass
class ContainerDestroyed(DomainEvent):
    """容器销毁事件

    当容器被销毁时发布。
    """

    container_id: str
    reason: str
    use_count: int
    age_seconds: float

    def __init__(
            self,
            container_id: str,
            reason: str,
            use_count: int,
            age_seconds: float,
    ):
        super().__init__("sandbox.container.destroyed")
        self.container_id = container_id
        self.reason = reason
        self.use_count = use_count
        self.age_seconds = age_seconds


@dataclass
class ContainerHealthCheckFailed(DomainEvent):
    """容器健康检查失败事件

    当容器健康检查失败时发布。
    """

    container_id: str
    error: str

    def __init__(self, container_id: str, error: str):
        super().__init__("sandbox.container.health_check_failed")
        self.container_id = container_id
        self.error = error


@dataclass
class CommandExecuted(DomainEvent):
    """命令执行事件

    当命令在沙箱中执行时发布。
    """

    command: str
    session_id: str
    container_id: str | None
    success: bool
    execution_time: float
    mode: str
    user_id: str | None

    def __init__(
            self,
            command: str,
            session_id: str,
            container_id: str | None,
            success: bool,
            execution_time: float,
            mode: str,
            user_id: str | None = None,
    ):
        super().__init__("sandbox.command.executed")
        self.command = command
        self.session_id = session_id
        self.container_id = container_id
        self.success = success
        self.execution_time = execution_time
        self.mode = mode
        self.user_id = user_id


@dataclass
class CommandBlocked(DomainEvent):
    """命令被阻止事件

    当命令因安全原因被阻止时发布。
    """

    command: str
    session_id: str
    reason: str
    risk_level: str
    mode: str
    user_id: str | None

    def __init__(
            self,
            command: str,
            session_id: str,
            reason: str,
            risk_level: str,
            mode: str,
            user_id: str | None = None,
    ):
        super().__init__("sandbox.command.blocked")
        self.command = command
        self.session_id = session_id
        self.reason = reason
        self.risk_level = risk_level
        self.mode = mode
        self.user_id = user_id


@dataclass
class FileAccessed(DomainEvent):
    """文件访问事件

    当文件被读取或写入时发布。
    """

    path: str
    session_id: str
    operation: str  # read/write
    success: bool
    size: int | None
    mode: str

    def __init__(
            self,
            path: str,
            session_id: str,
            operation: str,
            success: bool,
            mode: str,
            size: int | None = None,
    ):
        super().__init__("sandbox.file.accessed")
        self.path = path
        self.session_id = session_id
        self.operation = operation
        self.success = success
        self.size = size
        self.mode = mode


@dataclass
class WorkspaceCreated(DomainEvent):
    """工作区创建事件

    当为会话创建工作区时发布。
    """

    session_id: str
    base_path: str

    def __init__(self, session_id: str, base_path: str):
        super().__init__("sandbox.workspace.created")
        self.session_id = session_id
        self.base_path = base_path


@dataclass
class WorkspaceCleaned(DomainEvent):
    """工作区清理事件

    当工作区被清理时发布。
    """

    session_id: str
    age_hours: float
    size_mb: float
    reason: str

    def __init__(
            self,
            session_id: str,
            age_hours: float,
            size_mb: float,
            reason: str,
    ):
        super().__init__("sandbox.workspace.cleaned")
        self.session_id = session_id
        self.age_hours = age_hours
        self.size_mb = size_mb
        self.reason = reason


@dataclass
class ResourceLimitExceeded(DomainEvent):
    """资源限制超出事件

    当资源使用超出限制时发布。
    """

    resource_type: str  # cpu/memory/disk
    current_usage: float
    limit: float
    session_id: str | None

    def __init__(
            self,
            resource_type: str,
            current_usage: float,
            limit: float,
            session_id: str | None = None,
    ):
        super().__init__("sandbox.resource.limit_exceeded")
        self.resource_type = resource_type
        self.current_usage = current_usage
        self.limit = limit
        self.session_id = session_id


@dataclass
class SuspiciousActivityDetected(DomainEvent):
    """可疑活动检测事件

    当检测到可疑行为时发布。
    """

    session_id: str
    activity_type: str
    details: str
    severity: str

    def __init__(
            self,
            session_id: str,
            activity_type: str,
            details: str,
            severity: str,
    ):
        super().__init__("sandbox.security.suspicious_activity")
        self.session_id = session_id
        self.activity_type = activity_type
        self.details = details
        self.severity = severity
