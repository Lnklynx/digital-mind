# _infrastructure 模块

> **类型**：基础设施
> **最后更新**：2026-02-04

## 概述

_infrastructure 模块提供通用技术基础设施，包括数据库、LLM 服务、向量化、事件总线、对象存储、WebSocket 等。它是所有业务模块的技术支撑。

## 职责

- **数据库**：提供 PostgreSQL 持久化能力
- **LLM 服务**：封装大模型调用（OpenAI, Anthropic, etc.）
- **向量化**：提供文本向量化服务
- **事件总线**：提供事件发布和订阅机制
- **对象存储**：提供文件存储能力（MinIO, OSS）
- **WebSocket**：提供实时通信能力

**边界**：本模块只提供技术能力，不包含业务逻辑。业务模型从各自的界限上下文导入。

## 架构

### 子模块结构

```
_infrastructure/
├── database/              # 数据库持久化
│   ├── base.py           # SQLAlchemy Base
│   ├── session.py        # 会话管理
│   └── models/           # 通用模型（User）
├── llm/                   # LLM 服务
│   ├── client.py         # ModelClient
│   ├── provider.py       # Provider 抽象
│   └── providers/        # 具体 Provider 实现
├── embedding/             # 向量化服务
│   └── service.py        # EmbeddingService
├── event/                 # 事件总线
│   ├── bus.py            # EventBus
│   ├── service.py        # EventService
│   └── domain/           # 事件定义
├── storage/               # 对象存储
│   ├── base.py           # ObjectStorage 接口
│   ├── minio.py          # MinIO 实现
│   └── oss.py            # OSS 实现
└── websocket/             # WebSocket 通信
    └── manager.py        # ConnectionManager
```

### 关键组件

#### Database

**核心类**：

- `Base`：SQLAlchemy 声明式基类
- `async_session`：异步会话上下文管理器
- `get_async_session`：获取异步会话（依赖注入）
- `init_db`：初始化数据库

#### LLM

**核心类**：

- `ModelClient`：LLM 客户端（统一接口）
- `Provider`：Provider 抽象基类
- 具体 Provider：OpenAIProvider, AnthropicProvider, etc.

#### Event

**核心类**：

- `EventBus`：事件总线（发布/订阅）
- `EventService`：事件服务（高级封装）
- `EventType`：事件类型枚举
- `TaskEvent`：任务事件

#### Storage

**核心类**：

- `ObjectStorage`：对象存储接口
- `MinIOStorage`：MinIO 实现
- `OSSStorage`：阿里云 OSS 实现

## 公开 API

```python
from src._infrastructure import (
    # Database
    Base,
    User,
    async_session,
    get_async_session,
    init_db,

    # Event
    event_bus,
    event_service,
    EventService,
    EventType,
    TaskEvent,
    EventSubscriber,

    # Storage
    ObjectStorage,
    MinIOStorage,
    OSSStorage,
)

# LLM 和 Embedding 从子模块导入
from src._infrastructure.llm import ModelClient, Provider
from src._infrastructure.embedding import EmbeddingService
```

## 依赖关系

### 内部依赖

- `_shared`：共享工具和类型

### 外部依赖

- `sqlalchemy`：ORM 框架
- `asyncpg`：PostgreSQL 异步驱动
- `openai`：OpenAI SDK
- `anthropic`：Anthropic SDK
- `minio`：MinIO SDK
- `oss2`：阿里云 OSS SDK

## 使用示例

### 数据库

```python
from src._infrastructure import get_async_session, Base

# 使用会话
async with get_async_session() as session:
    result = await session.execute(select(User))
    users = result.scalars().all()
```

### LLM 服务

```python
from src._infrastructure.llm import ModelClient

client = ModelClient(provider="openai", model="gpt-4")
response = await client.chat(messages=[
    {"role": "user", "content": "Hello!"}
])
```

### 事件总线

```python
from src._infrastructure import event_bus, EventType

# 发布事件
await event_bus.publish(
    event_type=EventType.TASK_CREATED,
    data={"task_id": "task-123"},
)


# 订阅事件
@event_bus.subscribe(EventType.TASK_CREATED)
async def on_task_created(event):
    print(f"Task created: {event.data}")
```

### 对象存储

```python
from src._infrastructure import MinIOStorage

storage = MinIOStorage(
    endpoint="localhost:9000",
    access_key="minioadmin",
    secret_key="minioadmin",
)

# 上传文件
await storage.upload(
    bucket="my-bucket",
    key="file.txt",
    data=b"Hello, World!",
)

# 下载文件
data = await storage.download(
    bucket="my-bucket",
    key="file.txt",
)
```

## 配置

环境变量：

**Database**:

- `DATABASE_URL`：PostgreSQL 连接字符串

**LLM**:

- `OPENAI_API_KEY`：OpenAI API 密钥
- `ANTHROPIC_API_KEY`：Anthropic API 密钥

**Storage**:

- `MINIO_ENDPOINT`：MinIO 端点
- `MINIO_ACCESS_KEY`：MinIO 访问密钥
- `MINIO_SECRET_KEY`：MinIO 密钥
- `OSS_ENDPOINT`：OSS 端点
- `OSS_ACCESS_KEY_ID`：OSS 访问密钥 ID
- `OSS_ACCESS_KEY_SECRET`：OSS 访问密钥

## 设计决策

### 为什么分离基础设施层？

- **技术无关性**：业务逻辑不依赖具体技术实现
- **可替换性**：可以轻松替换底层技术（如从 MinIO 切换到 OSS）
- **可测试性**：可以使用 Mock 替换基础设施进行测试

### 事件总线的作用

事件总线实现了模块间的松耦合通信：

- 模块不需要直接依赖其他模块
- 通过事件进行异步通信
- 易于扩展和维护

## 相关文档

- [MODULE_INDEX.md](../../docs/MODULE_INDEX.md)
- [DDD_PRACTICE_GUIDE.md](../../DDD_PRACTICE_GUIDE.md)

## 待完善

- [ ] 添加数据库连接池配置
- [ ] 支持更多 LLM Provider
- [ ] 添加事件持久化和重试机制
- [ ] 优化对象存储的并发性能
