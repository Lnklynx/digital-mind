"""沙箱领域层

领域层包含：
- 聚合根和实体（Container, Workspace, ExecutionSession）
- 值对象（ExecutionContext, ExecutionResult等）
- 领域服务（ContainerPoolDomainService, ExecutionDomainService等）
- 领域事件（ContainerCreated, CommandExecuted等）
- Repository接口（IContainerRepository等）
- 端口定义（IExecutor, ICommandValidator等）
"""

# 实体
from .container import Container, ContainerState
from .workspace import Workspace
from .execution_session import ExecutionSession
from .sandbox_instance import SandboxSession, SandboxSessionStatus

# 值对象
from .value_objects import (
    SandboxMode,
    SandboxLevel,
    ExecutionContext,
    ExecutionResult,
    ResourceLimits,
    RateLimitConfig,
    ResourceUsage,
    ContainerConfig,
    ValidationError as DomainValidationError,
)

# 领域服务
from .execution_service import ExecutionDomainService
from .container_pool_domain_service import ContainerPoolDomainService

# 领域事件
from .events import (
    DomainEvent,
    ContainerCreated,
    ContainerDestroyed,
    ContainerHealthCheckFailed,
    CommandExecuted,
    CommandBlocked,
    FileAccessed,
    WorkspaceCreated,
    WorkspaceCleaned,
    ResourceLimitExceeded,
    SuspiciousActivityDetected,
)

# Repository接口
from .repositories import (
    IContainerRepository,
    IWorkspaceRepository,
    IResourceMonitor,
)

# 端口定义
from .ports import (
    IExecutor,
    ISecurityValidator,
    ICommandValidator,  # 向后兼容
    IPathValidator,  # 向后兼容
)

__all__ = [
    # 实体
    "Container",
    "ContainerState",
    "Workspace",
    "ExecutionSession",
    "SandboxSession",
    "SandboxSessionStatus",
    # 值对象
    "SandboxMode",
    "SandboxLevel",
    "ExecutionContext",
    "ExecutionResult",
    "ResourceLimits",
    "RateLimitConfig",
    "ResourceUsage",
    "ContainerConfig",
    "DomainValidationError",
    # 领域服务
    "ContainerPoolDomainService",
    "ExecutionDomainService",
    # 领域事件
    "DomainEvent",
    "ContainerCreated",
    "ContainerDestroyed",
    "ContainerHealthCheckFailed",
    "CommandExecuted",
    "CommandBlocked",
    "FileAccessed",
    "WorkspaceCreated",
    "WorkspaceCleaned",
    "ResourceLimitExceeded",
    "SuspiciousActivityDetected",
    # Repository接口
    "IContainerRepository",
    "IWorkspaceRepository",
    "IResourceMonitor",
    # 端口定义
    "IExecutor",
    "ISecurityValidator",
    "ICommandValidator",
    "IPathValidator",
]
