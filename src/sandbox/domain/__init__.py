"""沙箱领域层

领域层包含：
- 聚合根和实体（Container, Workspace, Sandbox）
- 值对象（ExecutionContext, ExecutionResult等）
- 领域服务（ContainerPoolDomainService, ExecutionDomainService等）
- Repository接口（IContainerRepository等）
- 端口定义（IExecutor等）
"""

# 实体
from src.sandbox.domain.aggregate.container import Container, ContainerState
from src.sandbox.domain.aggregate.workspace import Workspace
from src.sandbox.domain.aggregate.sandbox import Sandbox, SandboxStatus

# 值对象
from src.sandbox.domain.value_objects.value_objects import (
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
from src.sandbox.domain.services.execution_domain_service import ExecutionDomainService
from src.sandbox.domain.services.container_pool_domain_service import ContainerPoolDomainService

# Repository接口
from src.sandbox.domain.repositories.repositories import (
    IContainerRepository,
    IWorkspaceRepository,
)

# 端口定义
from .ports import (
    IExecutor,
    ISandboxInstance,
)

__all__ = [
    # 实体
    "Container",
    "ContainerState",
    "Workspace",
    "Sandbox",
    "SandboxStatus",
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
    # Repository接口
    "IContainerRepository",
    "IWorkspaceRepository",
    # 端口定义
    "IExecutor",
    "ISandboxInstance",
]
