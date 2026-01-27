"""
沙箱领域值对象

包含沙箱执行相关的值对象定义
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any


class SandboxMode(str, Enum):
    """沙箱执行模式"""
    CLIENT_SIDE = "client"  # 客户端沙箱（cowork场景）
    SERVER_SIDE = "server"  # 服务器端沙箱（agent场景）


class SandboxLevel(str, Enum):
    """沙箱隔离级别"""
    NONE = "none"      # 无沙箱（仅验证）- 仅客户端
    BASIC = "basic"    # 进程级隔离
    STANDARD = "standard"  # Docker容器隔离
    STRICT = "strict"  # Docker + 额外安全特性


class ExecutorType(str, Enum):
    """执行器类型"""
    DOCKER = "docker"           # 原生 Docker 实现
    OPENSANDBOX = "opensandbox" # OpenSandbox 实现
    MOCK = "mock"               # Mock 实现（测试用）


class ContainerState(str, Enum):
    """容器生命周期状态"""
    CREATING = "creating"
    READY = "ready"
    IN_USE = "in_use"
    UNHEALTHY = "unhealthy"
    STOPPING = "stopping"
    STOPPED = "stopped"


@dataclass(frozen=True)
class ExecutionContext:
    """
    执行上下文值对象

    包含沙箱执行所需的所有配置信息
    """
    work_dir: str
    session_id: str
    mode: SandboxMode = SandboxMode.CLIENT_SIDE
    level: SandboxLevel = SandboxLevel.STANDARD
    memory_limit: str = "1g"
    cpu_quota: int = 50000  # 50% CPU
    timeout: int = 300  # 5分钟
    network_mode: str = "bridge"
    allow_network: bool = True
    readonly_root: bool = False
    user_id: Optional[str] = None
    env_vars: Dict[str, str] = field(default_factory=dict)


@dataclass
class ExecutionResult:
    """
    执行结果值对象

    包含命令执行的结果信息
    """
    stdout: str = ""
    stderr: str = ""
    returncode: int = 0
    execution_time: float = 0.0
    peak_memory: int = 0
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        """检查执行是否成功"""
        return self.returncode == 0 and self.error is None


@dataclass(frozen=True)
class ResourceLimits:
    """
    资源限制值对象

    定义系统资源的上限
    """
    max_cpu_percent: float = 80.0
    max_memory_percent: float = 85.0
    min_memory_available_mb: float = 512.0
    max_disk_percent: float = 90.0
    min_disk_available_gb: float = 1.0
    max_containers: int = 50
    max_concurrent_executions: int = 20


@dataclass(frozen=True)
class RateLimitConfig:
    """
    限流配置值对象
    """
    max_requests_per_minute: int = 100
    max_requests_per_session_per_minute: int = 10
    window_size: int = 60  # 秒


@dataclass
class ResourceUsage:
    """
    资源使用快照值对象
    """
    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    memory_available_mb: float
    disk_percent: float
    disk_available_gb: float
    container_count: int = 0
    active_sessions: int = 0


@dataclass(frozen=True)
class ContainerConfig:
    """
    容器配置值对象
    """
    image: str = "cowork-sandbox:latest"
    memory_limit: str = "512m"
    cpu_quota: int = 30000  # 30% CPU
    cpu_period: int = 100000
    network_mode: str = "none"
    read_only_root: bool = True
    user: str = "sandbox"
    pids_limit: int = 100
    max_file_descriptors: int = 2048
    max_processes: int = 100


@dataclass
class ValidationError:
    """
    验证错误值对象
    """
    message: str
    risk_level: str  # LOW, MEDIUM, HIGH, CRITICAL
    validation_type: str  # command, path
    value: str
