# Sandbox 模块

> **类型**：核心域
> **最后更新**：2026-02-04

## 概述

Sandbox 模块提供隔离的代码执行环境，支持在安全的沙箱中执行用户代码。支持 Docker 容器和本地进程两种执行模式，并提供会话管理、文件上传/下载、执行结果追踪等功能。

## 职责

- **代码执行**：在隔离环境中安全执行 Python、Shell 等代码
- **会话管理**：为每个会话维护独立的执行环境和工作目录
- **文件管理**：支持文件上传到沙箱、从沙箱下载文件
- **资源隔离**：通过 Docker 容器或进程隔离保证安全性
- **执行追踪**：记录执行历史、输出、错误信息

**边界**：本模块不处理代码的语义分析、安全检查（如恶意代码检测），只负责执行层面的隔离。

## 架构

### DDD 层次

```
sandbox/
├── domain/                    # 领域层
│   ├── aggregate/
│   │   └── session.py        # Session 聚合根
│   ├── services/
│   │   ├── container.py      # Container 领域服务
│   │   └── execution.py      # ExecutionService 领域服务
│   ├── repositories/
│   │   └── session_repo.py   # SessionRepository 接口
│   └── value_objects/
│       └── value_objects.py  # SandboxMode, ExecutionResult
├── application/               # 应用层
│   └── sandbox_service.py    # SandboxApplicationService
└── infrastructure/            # 基础设施层
    ├── composition_root.py   # 依赖注入根
    ├── persistence/
    │   └── session_repo_impl.py  # SessionRepository 实现
    └── adapters/
        └── docker_adapter.py # Docker 适配器
```

### 关键组件

#### 领域层

**聚合根**：
- `Session`：沙箱会话
  - 关键方法：`execute_command()`, `upload_file()`, `download_file()`
  - 不变式：每个会话有唯一的 conversation_id，会话状态必须有效

**值对象**：
- `SandboxMode`：执行模式枚举（DOCKER / LOCAL）
- `ExecutionResult`：执行结果（包含 stdout, stderr, exit_code, execution_time）

**领域服务**：
- `Container`：容器管理服务
  - 职责：创建、启动、停止、删除 Docker 容器
  - 关键方法：`create()`, `start()`, `stop()`, `remove()`
- `ExecutionService`：执行服务
  - 职责：在容器或本地进程中执行命令
  - 关键方法：`execute()`, `execute_in_container()`, `execute_locally()`

#### 应用层

**应用服务**：
- `SandboxApplicationService`：沙箱应用服务
  - 关键用例：
    - `execute_in_session(conversation_id, command)`: 在会话中执行命令
    - `create_session(conversation_id, mode)`: 创建新会话
    - `upload_file(conversation_id, file_path, content)`: 上传文件到沙箱
    - `download_file(conversation_id, file_path)`: 从沙箱下载文件
    - `cleanup_session(conversation_id)`: 清理会话资源

#### 基础设施层

**仓储**：
- `SessionRepositoryImpl`：会话仓储实现
  - 存储：内存（字典）+ MinIO（文件持久化）
  - 职责：会话的 CRUD 操作

**适配器**：
- `DockerAdapter`：Docker 客户端适配器
  - 职责：封装 Docker SDK 调用

## 公开 API

```python
from src.sandbox import (
    # 服务获取
    get_sandbox_manager,      # 获取全局沙箱管理器（懒加载）
    shutdown_sandbox,         # 关闭沙箱服务

    # 类型（用于类型提示）
    SandboxApplicationService,  # 应用服务类
    SandboxMode,                # 执行模式枚举
    ExecutionResult,            # 执行结果值对象
)
```

## 依赖关系

### 内部依赖
- `_infrastructure.storage`：用于文件持久化（MinIO）
- `_shared.utils`：日志、序列化工具

### 外部依赖
- `docker`：Docker SDK for Python
- `asyncio`：异步执行支持

## 使用示例

### 基本使用

```python
from src.sandbox import get_sandbox_manager, SandboxMode

# 获取全局沙箱管理器
manager = await get_sandbox_manager()

# 在会话中执行命令（自动创建会话）
result = await manager.execute_in_session(
    conversation_id="conv-123",
    command="python -c 'print(\"Hello, World!\")'",
)

print(result.stdout)  # "Hello, World!\n"
print(result.exit_code)  # 0
```

### 文件操作

```python
# 上传文件到沙箱
await manager.upload_file(
    conversation_id="conv-123",
    file_path="script.py",
    content=b"print('Hello from script')",
)

# 执行上传的文件
result = await manager.execute_in_session(
    conversation_id="conv-123",
    command="python script.py",
)

# 下载文件
content = await manager.download_file(
    conversation_id="conv-123",
    file_path="output.txt",
)
```

### 清理资源

```python
# 清理会话（删除容器、清理文件）
await manager.cleanup_session(conversation_id="conv-123")

# 关闭沙箱服务（清理所有会话）
from src.sandbox import shutdown_sandbox
await shutdown_sandbox()
```

## 配置

环境变量：
- `SANDBOX_MODE`：执行模式（docker / local），默认 docker
- `SANDBOX_IMAGE`：Docker 镜像名称，默认 python:3.11-slim
- `SANDBOX_TIMEOUT`：执行超时时间（秒），默认 300
- `MINIO_ENDPOINT`：MinIO 端点（用于文件持久化）
- `MINIO_ACCESS_KEY`：MinIO 访问密钥
- `MINIO_SECRET_KEY`：MinIO 密钥

## 设计决策

### 为什么使用 Docker？

- **隔离性**：完全隔离的执行环境，避免影响宿主机
- **安全性**：限制资源访问，防止恶意代码
- **可复现性**：统一的执行环境，避免环境差异

### 为什么支持本地模式？

- **开发便利**：本地开发时无需 Docker，降低环境要求
- **性能**：本地执行更快，适合简单任务
- **灵活性**：根据场景选择合适的执行模式

### 会话管理

- 每个 conversation_id 对应一个独立的会话
- 会话包含独立的工作目录和执行历史
- 会话可以跨多次执行保持状态（文件、环境变量等）

### 工作区同步机制

**增量同步**(默认):
- 只同步变更的文件,而非全量打包
- 使用 SHA256 哈希检测文件变更
- 并行上传/下载多个文件,提升效率
- 自动回退到全量同步(如果增量失败)

**MinIO 存储结构**:
```
workspaces/{conversation_id}/
  ├── files/              # 单个文件存储
  │   ├── script.py
  │   ├── data/
  │   │   └── input.json
  │   └── output.txt
  └── manifest.json       # 文件清单(记录哈希)
```

**性能优势**:
- 小文件修改: 提升 90%+ (只上传变更文件)
- 大量小文件: 提升 50-70% (并行上传)
- 首次同步: 提升 30-50% (并行优势)

## 相关文档

- [MODULE_INDEX.md](../../docs/MODULE_INDEX.md)
- [DDD_PRACTICE_GUIDE.md](../../DDD_PRACTICE_GUIDE.md)
- [增量同步实施总结](../../INCREMENTAL_SYNC_SUMMARY.md)

## 待完善

- [ ] 添加资源限制（CPU、内存、磁盘）
- [ ] 支持更多语言运行时（Node.js、Java 等）
- [ ] 添加执行日志持久化
- [x] 支持增量同步(已完成)

