"""沙箱模块（DDD架构）

本模块提供完整的沙箱执行服务，采用DDD分层架构。

## 架构层次

```
src/sandbox/
├── domain/                    # 领域层
│   ├── container.py           # 容器实体
│   ├── workspace.py           # 工作区实体
│   ├── execution_session.py  # 执行会话实体
│   ├── value_objects.py       # 值对象
│   ├── ports.py               # 端口定义（Protocol）
│   ├── repositories.py        # 仓储接口（ABC）
│   ├── events.py              # 领域事件
│   ├── container_pool_service.py    # 容器池领域服务
│   ├── workspace_service.py         # 工作区领域服务
│   └── execution_service.py         # 执行领域服务
├── application/               # 应用层
│   └── sandbox_service.py     # 应用服务
└── infrastructure/            # 基础设施层
    ├── persistence/           # 持久化实现
    │   ├── container_repo.py
    │   └── workspace_repo.py
    ├── validators/            # 验证器实现
    ├── monitoring/            # 监控实现
    └── audit/                 # 审计实现
```

## 快速使用

```python
from src.sandbox import SandboxApplicationService, SandboxMode

# 创建应用服务（需要依赖注入）
service = create_sandbox_service()

# 启动服务
await service.start()

# 执行命令
result = await service.execute_command(
    command="python script.py",
    session_id="conv-123",
    work_dir="/workspace",
    mode=SandboxMode.SERVER_SIDE,
)

# 停止服务
await service.stop()
```

## DDD分层说明

- **领域层（domain）**：核心业务逻辑，不依赖外部框架
  - 实体：Container, Workspace, ExecutionSession
  - 值对象：ExecutionContext, ExecutionResult等
  - 领域服务：ContainerPoolDomainService等
  - 领域事件：ContainerCreated, CommandExecuted等
  - 端口/仓储：定义外部依赖接口

- **应用层（application）**：协调领域服务，提供用例接口
  - SandboxApplicationService：统一的应用服务

- **基础设施层（infrastructure）**：技术实现
  - 持久化：DockerContainerRepository等
  - 验证器：CommandValidator, PathValidator
  - 监控：SystemResourceMonitor
  - 审计：AuditLogger
"""

# 领域层导出
from .domain import (
    # 实体
    Container,
    ContainerState,
    Workspace,
    ExecutionSession,
    # 值对象
    SandboxMode,
    SandboxLevel,
    ExecutionContext,
    ExecutionResult,
    ResourceLimits,
    ResourceUsage,
    # 领域服务
    ContainerPoolDomainService,
    WorkspaceManagementDomainService,
    ExecutionDomainService,
    # 领域事件
    DomainEvent,
    ContainerCreated,
    CommandExecuted,
    CommandBlocked,
    # 仓储接口
    IContainerRepository,
    IWorkspaceRepository,
    IResourceMonitor,
    # 端口
    IExecutor,
    ICommandValidator,
    IPathValidator,
    IAuditLogger,
)

# 应用层导出
from .application import SandboxApplicationService

# 基础设施层导出（可选，通常不直接导出）
from .infrastructure import (
    DockerContainerRepository,
    FileSystemWorkspaceRepository,
    CommandValidator,
    PathValidator,
    SystemResourceMonitor,
    AuditLogger,
    get_audit_logger,
)

__all__ = [
    # 领域层 - 实体
    "Container",
    "ContainerState",
    "Workspace",
    "ExecutionSession",
    # 领域层 - 值对象
    "SandboxMode",
    "SandboxLevel",
    "ExecutionContext",
    "ExecutionResult",
    "ResourceLimits",
    "ResourceUsage",
    # 领域层 - 领域服务
    "ContainerPoolDomainService",
    "WorkspaceManagementDomainService",
    "ExecutionDomainService",
    # 领域层 - 领域事件
    "DomainEvent",
    "ContainerCreated",
    "CommandExecuted",
    "CommandBlocked",
    # 领域层 - 接口
    "IContainerRepository",
    "IWorkspaceRepository",
    "IResourceMonitor",
    "IExecutor",
    "ICommandValidator",
    "IPathValidator",
    "IAuditLogger",
    # 应用层
    "SandboxApplicationService",
    # 基础设施层
    "DockerContainerRepository",
    "FileSystemWorkspaceRepository",
    "CommandValidator",
    "PathValidator",
    "SystemResourceMonitor",
    "AuditLogger",
    "get_audit_logger",
]
