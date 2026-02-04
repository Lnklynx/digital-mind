# Conversation 模块

> **类型**：支撑域
> **最后更新**：2026-02-04

## 概述

Conversation 模块负责会话、消息、任务管理，以及聊天编排。它是应用的核心协调者，负责协调 Agent、工具、记忆等组件，完成用户的对话请求。

## 职责

- **会话管理**：创建、查询、更新会话（Conversation）
- **消息管理**：存储和检索会话中的消息（Message）
- **任务管理**：创建、更新、查询任务（Task）及其状态
- **聊天编排**：协调 Agent 执行、工具调用、记忆检索，完成对话流程

**边界**：本模块不处理具体的 Agent 执行逻辑（由 agent_core 负责），也不处理具体的工具实现（由各业务模块负责）。

## 架构

### DDD 层次

```
conversation/
├── domain/                      # 领域层
│   ├── conversation.py         # Conversation 聚合根
│   ├── message.py              # Message 实体
│   ├── task.py                 # Task 聚合根
│   └── repositories/
│       ├── conversation_repo.py  # ConversationRepository 接口
│       └── task_repo.py          # TaskRepository 接口
├── application/                 # 应用层
│   ├── conversation_service.py  # ConversationService
│   ├── task_service.py          # TaskApplicationService
│   └── chatorchestrator.py      # ChatOrchestrator（核心编排器）
├── infrastructure/              # 基础设施层
│   ├── persistence/
│   │   ├── conversation_repo_impl.py
│   │   └── task_repo_impl.py
│   └── models.py                # SQLAlchemy 模型
└── api/                         # HTTP 接口
    └── routes.py                # FastAPI 路由
```

### 关键组件

#### 领域层

**聚合根**：
- `Conversation`：会话聚合根
  - 关键方法：`add_message()`, `get_messages()`, `update_metadata()`
  - 不变式：会话必须有唯一的 ID，消息顺序必须保持

- `Task`：任务聚合根
  - 关键方法：`start()`, `complete()`, `fail()`, `update_progress()`
  - 不变式：任务状态转换必须合法（pending → running → completed/failed）

**实体**：
- `Message`：消息实体
  - 属性：role, content, timestamp, metadata

**值对象**：
- `TaskStatus`：任务状态枚举（PENDING, RUNNING, COMPLETED, FAILED）

#### 应用层

**应用服务**：
- `ConversationService` (convo_service)：会话服务
  - 关键用例：
    - `create_conversation(user_id)`: 创建新会话
    - `get_conversation(conversation_id)`: 获取会话
    - `add_message(conversation_id, message)`: 添加消息
    - `get_messages(conversation_id)`: 获取消息历史

- `TaskApplicationService` (task_application_service)：任务服务
  - 关键用例：
    - `create_task(conversation_id, description)`: 创建任务
    - `update_task_status(task_id, status)`: 更新任务状态
    - `get_task(task_id)`: 获取任务详情
    - `list_tasks(conversation_id)`: 列出会话的所有任务

- `ChatOrchestrator` (chat_orchestrator)：聊天编排器（核心）
  - 关键用例：
    - `chat(conversation_id, user_message)`: 处理用户消息，编排完整对话流程
  - 职责：
    - 协调 Agent 执行
    - 管理工具调用
    - 处理记忆检索
    - 生成响应

#### 基础设施层

**仓储**：
- `ConversationRepositoryImpl`：会话仓储实现
  - 存储：PostgreSQL（SQLAlchemy）
  - 职责：会话和消息的 CRUD 操作

- `TaskRepositoryImpl`：任务仓储实现
  - 存储：PostgreSQL（SQLAlchemy）
  - 职责：任务的 CRUD 操作

## 公开 API

```python
from src.conversation import (
    # 领域类型
    Task,
    TaskStatus,

    # 应用服务（单例）
    convo_service,              # ConversationService 实例
    task_application_service,   # TaskApplicationService 实例
    chat_orchestrator,          # ChatOrchestrator 实例
)
```

## 依赖关系

### 内部依赖
- `agent_core`：Agent 执行引擎
- `_infrastructure.database`：数据库持久化
- `_infrastructure.event`：事件总线（发布任务事件）
- `_shared.domain`：共享领域类型（ChatMessage, TokenUsage）

### 外部依赖
- `sqlalchemy`：ORM 框架
- `pydantic`：数据验证

## 使用示例

### 会话管理

```python
from src.conversation import convo_service

# 创建会话
conversation = await convo_service.create_conversation(user_id="user-123")

# 添加消息
await convo_service.add_message(
    conversation_id=conversation.id,
    message=Message(role="user", content="Hello!"),
)

# 获取消息历史
messages = await convo_service.get_messages(conversation_id=conversation.id)
```

### 任务管理

```python
from src.conversation import task_application_service, TaskStatus

# 创建任务
task = await task_application_service.create_task(
    conversation_id="conv-123",
    description="分析代码并生成报告",
)

# 更新任务状态
await task_application_service.update_task_status(
    task_id=task.id,
    status=TaskStatus.RUNNING,
)

# 完成任务
await task_application_service.update_task_status(
    task_id=task.id,
    status=TaskStatus.COMPLETED,
)
```

### 聊天编排

```python
from src.conversation import chat_orchestrator

# 处理用户消息（完整对话流程）
response = await chat_orchestrator.chat(
    conversation_id="conv-123",
    user_message="帮我分析这段代码",
)

print(response.content)  # AI 的回复
```

## 配置

环境变量：
- `DATABASE_URL`：PostgreSQL 连接字符串
- `MAX_CONVERSATION_HISTORY`：最大消息历史数量，默认 100

## 设计决策

### 为什么 Conversation 和 Task 是独立的聚合根？

- **不同的生命周期**：会话可能包含多个任务，任务可以独立创建和管理
- **不同的访问模式**：会话主要按 ID 查询，任务需要按状态、时间等多维度查询
- **事务边界**：任务状态更新不应影响会话的一致性

### ChatOrchestrator 的职责

ChatOrchestrator 是应用的核心编排器，负责：
1. 接收用户消息
2. 调用 Agent 执行（agent_core）
3. 处理工具调用（调用各业务模块）
4. 管理记忆检索（agent_core.memory）
5. 生成最终响应
6. 发布事件（通过 event_bus）

### 事件驱动

任务状态变化会发布事件（TaskEvent），其他模块可以订阅这些事件：
- `TaskCreated`：任务创建
- `TaskStarted`：任务开始
- `TaskCompleted`：任务完成
- `TaskFailed`：任务失败

## 相关文档

- [MODULE_INDEX.md](../../docs/MODULE_INDEX.md)
- [DDD_PRACTICE_GUIDE.md](../../DDD_PRACTICE_GUIDE.md)
- [agent_core/README.md](../agent_core/README.md)

## 待完善

- [ ] 添加会话归档功能
- [ ] 支持消息搜索
- [ ] 添加任务优先级和调度
- [ ] 支持会话分支（多轮对话的不同分支）
