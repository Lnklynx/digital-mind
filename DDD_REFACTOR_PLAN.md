# DDD 架构重构方案

> **状态：已完成** (2026-01-25)
> 
> **最终更新**：按照原方案完成了全部重构，包括：
> - Phase 7: Memory 合入 Agent Core
> - Phase 8: Chat 合入 Conversation
> - Phase 9: 通用域/基础设施调整（llm, embedding, event, websocket → _infrastructure/）

## 一、重构目标

基于对当前系统的分析和未来演进方向，重新划分界限上下文，使架构更加清晰合理。

### 核心原则

1. **Agent 核心域**：agent、memory、context、tools 紧密协作，构成 Agent 执行的核心
2. **会话域**：conversation 和 task 合并，task 是会话的一部分（一个会话多个任务）
3. **支撑域独立**：sandbox、knowledge 保持独立，未来可演进为独立服务
4. **共享内核**：提取 `ChatMessage`、`ToolCall`、`TokenUsage` 等跨上下文类型到共享层

---

## 二、新的界限上下文划分

### 2.1 核心域：Agent Runtime

将 Agent 执行相关模块整合为一个核心界限上下文：

```
agent/                          # Agent 核心域（重构后）
├── domain/
│   ├── agent.py               # Agent 聚合根
│   ├── task.py                # AgentTask 值对象
│   ├── result.py              # AgentResult 值对象
│   ├── execution_state.py     # ExecutionState 值对象
│   └── events.py              # Agent 领域事件
├── context/                    # 上下文管理（从独立模块合入）
│   ├── window.py              # ContextWindow
│   ├── manager.py             # ContextManager
│   └── compression/           # 压缩策略
├── tools/                      # 工具系统（从独立模块合入）
│   ├── base.py                # Tool 基类
│   ├── registry.py            # ToolRegistry
│   ├── builtin/               # 内置工具
│   └── adapters/              # 工具适配器
├── application/
│   ├── agent_service.py       # Agent 应用服务
│   └── tool_service.py        # 工具管理服务
└── infrastructure/
    ├── prompt_builder.py
    └── executor.py            # AgentExecutor
```

**理由**：

- context 本质是 Agent 执行的技术支撑，不是独立业务领域
- tools 是 Agent 的能力扩展，紧密耦合
- 合并后边界清晰：Agent Runtime = 执行引擎 + 上下文管理 + 工具系统

### 2.2 核心域：Memory

保持独立，职责明确：

```
memory/                         # 记忆核心域（保持现状）
├── domain/
│   ├── memory.py              # Memory 聚合根
│   ├── value_objects.py       # Confidence, Importance, EntityLink
│   ├── events.py              # 领域事件
│   └── repository.py          # 仓储接口
├── application/
│   └── memory_service.py      # Retain/Recall/Reflect
└── infrastructure/
    ├── retrieval/             # 检索器
    ├── extraction/            # 提取器
    └── persistence/           # 持久化
```

### 2.3 支撑域：Conversation（合并 task）

将 task 合并到 conversation，因为业务上 task 是会话的一部分：

```
conversation/                   # 会话域（合并 task）
├── domain/
│   ├── conversation.py        # Conversation 聚合根
│   ├── message.py             # Message 实体
│   ├── task.py                # Task 实体（从 task 模块移入）
│   ├── value_objects.py       # TaskStatus, MessageRole 等
│   └── events.py              # 领域事件
├── application/
│   ├── conversation_service.py
│   └── task_service.py        # 任务状态管理
└── infrastructure/
    └── persistence/
        ├── conversation_repo.py
        ├── message_repo.py
        └── task_repo.py
```

**理由**：

- 一个会话包含多个任务，是聚合关系
- task 的 conversation_uid 表明其从属关系
- 合并后简化跨模块调用

### 2.4 支撑域：Knowledge

保持独立，未来可演进为独立服务：

```
knowledge/                      # 知识库域（保持现状）
├── domain/
├── application/
│   └── knowledge_service.py
└── infrastructure/
    ├── engine/
    ├── external/
    └── persistence/
```

### 2.5 支撑域：Sandbox

保持独立，未来可演进为独立服务：

```
sandbox/                        # 沙箱域（保持现状）
├── domain/
├── application/
└── infrastructure/
```

### 2.6 通用域/基础设施

```
_shared/                        # 共享内核
├── domain/
│   ├── messages.py            # ChatMessage, ToolCall（从 llm 提取）
│   ├── usage.py               # TokenUsage（从 llm 提取）
│   └── identifiers.py         # 通用 ID 类型
├── kernel/                    # 现有内容保留
└── utils/                     # 现有内容保留

llm/                           # LLM 通用域（简化）
├── domain/
│   ├── provider.py            # BaseProvider, BaseLLM
│   └── requests.py            # LLMRequest, ASRRequest
├── application/
│   ├── client.py              # ModelClient
│   └── broker.py              # ModelBroker
└── infrastructure/
    └── provider/              # 各厂商实现

event/                         # 事件基础设施（保持现状）
├── domain/
│   ├── events.py              # TaskEvent, EventType
│   └── subscriber.py          # EventSubscriber 协议
├── application/
│   └── event_service.py
└── infrastructure/
    ├── bus.py                 # EventBus
    └── persistence_subscriber.py

embedding/                     # 向量化基础设施
├── domain/
│   └── embedder.py            # BaseEmbedder
└── infrastructure/
    ├── embedder_impl/
    └── persistence/           # VectorStore
```

### 2.7 编排层

```
chat/                          # 编排层（简化）
├── application/
│   └── chat_service.py        # 仅编排逻辑
└── api/
    └── router.py
```

### 2.8 其他模块处理方案

#### 2.8.1 Resource 模块 → 合入 Agent

**分析**：

- Resource 的核心作用是为 Agent 提供资源上下文（文档、图片等）
- `ResourceContextBuilder` 目前在 chat 模块，实际是 Agent 上下文构建的一部分
- Resource 的存储能力（MinIO/OSS）是基础设施

**方案**：将资源上下文构建能力合入 Agent，存储能力保留为基础设施

```
agent/                          # 合入后
├── context/
│   ├── window.py              # Token 上下文管理
│   ├── resource.py            # 资源上下文构建（从 chat 移入）
│   └── manager.py             # 统一的上下文管理器
└── ...

_infrastructure/               # 基础设施
├── storage/                   # 对象存储（从 resource 移入）
│   ├── base.py
│   ├── minio.py
│   └── oss.py
└── ...

resource/                      # 简化为数据层
├── domain/
│   └── resource.py            # Resource 实体
├── application/
│   └── resource_service.py    # 资源 CRUD + 存储操作
└── infrastructure/
    └── persistence/
```

**理由**：

- 资源上下文构建是 Agent 执行的一部分，不是独立业务
- 存储能力（MinIO/OSS）是通用基础设施，可被其他模块复用
- Resource CRUD 保留为独立数据层

#### 2.8.2 Usage 模块 → 可观测性基础设施

**分析**：

- usage 是跨模块的统计服务，被 agent、context、tools 调用
- 本质是可观测性（Observability）能力，不是业务领域
- 类似于日志、指标、追踪

**方案**：保持独立，但明确定位为**可观测性基础设施**

```
usage/                          # 可观测性 - Token 用量
├── domain/
│   └── usage_entity.py        # 保持
├── application/
│   └── usage_service.py       # 保持
└── infrastructure/
    └── persistence/           # 保持
```

**理由**：

- 职责清晰：Token 用量统计与分析
- 被多模块调用，是横切关注点
- 不需要移动，只需明确定位

#### 2.8.3 Speech 模块 → 保持独立（输入通道）

**分析**：

- Speech 是独立的输入能力（语音 → 文本）
- 未直接集成到 Chat 流程，是独立 API
- 底层委托给 llm 模块的 ASR 能力

**方案**：保持独立，定位为**输入通道**

```
speech/                         # 输入通道 - 语音
├── domain/
│   └── entities.py            # TranscriptionResult
├── application/
│   └── speech_service.py      # 语音识别服务
└── api/
    └── router.py              # 独立 API
```

**未来演进**：

- 可集成到 Chat 流程，支持语音输入对话
- 可扩展为语音对话模块（ASR + TTS）

**理由**：

- 职责单一：语音识别
- 独立演进，不影响核心流程
- 未来可增强

#### 2.8.4 WebSocket 模块 → 通信基础设施

**分析**：

- WebSocket 是实时通信能力
- 与 Event 模块集成，转发 TaskEvent 到客户端
- 与 Chat 模块集成，处理消息发送/恢复
- 本质是通信层，不是业务领域

**方案**：保持独立，但明确定位为**通信基础设施**

```
websocket/                      # 通信基础设施
├── domain/
│   └── connection.py          # Connection 实体（保持）
├── application/
│   └── handler.py             # 消息处理（保持）
└── infrastructure/
    ├── ws_manager.py          # 连接管理（保持）
    └── websocket_subscriber.py # 事件订阅（保持）
```

**注意**：WebSocketHandler 中的 `_handle_chat_send` 和 `_handle_chat_resume` 应该委托给 ChatService，避免业务逻辑泄露到通信层。

**理由**：

- 职责清晰：WebSocket 连接管理和消息路由
- 与 Event 模块配合，形成完整的实时通信方案
- 保持独立便于替换（如未来换成 Socket.IO）

### 2.9 模块分类总结

| 分类         | 模块                        | 说明          |
|------------|---------------------------|-------------|
| **核心域**    | `agent/`（含 context、tools） | Agent 执行引擎  |
| **核心域**    | `memory/`                 | 长期记忆系统      |
| **支撑域**    | `conversation/`（含 task）   | 会话管理        |
| **支撑域**    | `knowledge/`              | 知识库（可独立部署）  |
| **支撑域**    | `sandbox/`                | 代码沙箱（可独立部署） |
| **数据层**    | `resource/`               | 资源 CRUD     |
| **通用域**    | `llm/`                    | LLM 调用      |
| **输入通道**   | `speech/`                 | 语音输入        |
| **可观测性**   | `usage/`                  | Token 用量统计  |
| **通信基础设施** | `websocket/`              | 实时通信        |
| **事件基础设施** | `event/`                  | 事件总线        |
| **向量基础设施** | `embedding/`              | 向量化         |
| **编排层**    | `chat/`                   | 业务编排        |
| **共享内核**   | `_shared/`                | 共享类型和工具     |
| **全局基础设施** | `_infrastructure/`        | 数据库、存储等     |

---

## 三、共享类型提取

### 3.1 需要提取到 `_shared/domain/` 的类型

从 `llm/domain/messages.py` 提取：

- `ChatMessage`
- `ToolCall`
- `MessageRole`

从 `llm/domain/base.py` 提取：

- `TokenUsage`

### 3.2 提取后的引用关系

```python
# 之前（跨上下文直接引用）
from src.llm.domain.messages import ChatMessage

# 之后（引用共享内核）
from src._shared.domain.messages import ChatMessage
```

---

## 四、重构步骤

### Phase 1: 共享类型提取（低风险）

**目标**：解决 `llm.domain` 被跨上下文直接引用的问题

1. 创建 `_shared/domain/messages.py`
    - 定义 `MessageRole` 枚举
    - 定义 `ToolCall` 数据类
    - 定义 `ChatMessage` 数据类

2. 创建 `_shared/domain/usage.py`
    - 定义 `TokenUsage` 数据类

3. 更新 `llm/domain/`
    - 从 `_shared.domain` 重导出类型（兼容现有代码）
    - 例如：`from src._shared.domain.messages import ChatMessage`

4. 逐步更新各模块的 import 路径
    - `agent` → `from src._shared.domain.messages import ChatMessage`
    - `context` → 同上
    - `conversation` → 同上
    - 其他模块...

### Phase 2: Task 合并到 Conversation（中风险）

**目标**：Task 是会话的一部分，合并简化跨模块调用

1. 在 `conversation/domain/` 创建 task 相关文件
   ```
   conversation/domain/
   ├── task.py              # 从 task/domain/task.py 移入
   ├── task_status.py       # TaskStatus 枚举
   └── task_service.py      # TaskDomainService
   ```

2. 合并 application 层
   ```
   conversation/application/
   ├── conversation_service.py  # 保持
   ├── task_service.py          # 从 task/application/ 移入
   └── message_builder.py       # 保持
   ```

3. 合并 infrastructure 层
   ```
   conversation/infrastructure/persistence/
   ├── conversation_repo.py
   ├── message_repo.py
   └── task_repo.py          # 从 task/ 移入
   ```

4. 更新 `conversation/__init__.py` 导出

5. 更新所有引用
    - `chat/` → `from src.conversation import TaskApplicationService`
    - `event/` → 同上
    - 其他...

6. 删除 `task/` 模块

### Phase 3: Context 和 Tools 合并到 Agent（中风险）

**目标**：Agent + Context + Tools = Agent Runtime 核心域

#### 3.1 合并 Context

1. 创建 `agent/context/` 目录结构
   ```
   agent/context/
   ├── __init__.py
   ├── window.py           # 从 context/domain/context_window.py 移入
   ├── manager.py          # 从 context/application/context_manager.py 移入
   ├── resource.py         # 从 chat/domain/resource_context_builder.py 移入
   ├── compression/        # 从 context/infrastructure/compressor/ 移入
   │   ├── base.py
   │   ├── sliding.py
   │   └── summary.py
   └── store/              # 从 context/infrastructure/store/ 移入
       ├── base.py
       ├── memory.py
       └── redis.py
   ```

2. 更新 `agent/` 内部引用

3. 更新外部引用
    - `chat/` → `from src.agent.context import ContextManager`

4. 删除独立的 `context/` 模块

#### 3.2 合并 Tools

1. 创建 `agent/tools/` 目录结构
   ```
   agent/tools/
   ├── __init__.py
   ├── base.py             # Tool 基类
   ├── registry.py         # ToolRegistry
   ├── execution.py        # ToolExecutionContext
   ├── builtin/            # 内置工具
   │   ├── ask_user.py
   │   ├── web_search.py
   │   ├── save_to_kb.py
   │   └── ...
   ├── adapters/           # 适配器
   │   ├── http_adapter.py
   │   ├── mcp_adapter.py
   │   └── system_adapter.py
   └── mcp/                # MCP 集成
       ├── client.py
       └── discovery.py
   ```

2. 更新 `agent/` 内部引用

3. 更新外部引用

4. 删除独立的 `tools/` 模块

### Phase 4: Chat 模块简化 + Resource 调整（低风险）

**目标**：Chat 只做编排，Resource 简化为数据层

#### 4.1 Chat 简化

1. 移除 `chat/domain/resource_context_builder.py`（已在 Phase 3 移到 agent）

2. 简化 `ChatService`
    - 移除资源上下文构建逻辑
    - 调用 `agent.context.ResourceContextBuilder`
    - 保留编排职责：创建任务、调用 Agent、处理结果

#### 4.2 Resource 调整

1. 将存储实现移到 `_infrastructure/`
   ```
   _infrastructure/storage/
   ├── __init__.py
   ├── base.py           # 存储接口
   ├── minio.py          # MinIO 实现
   └── oss.py            # OSS 实现
   ```

2. Resource 模块保留为数据层
   ```
   resource/
   ├── domain/
   │   └── resource.py   # Resource 实体
   ├── application/
   │   └── resource_service.py  # CRUD + 存储操作
   └── infrastructure/
       └── persistence/
           └── resource_repo.py
   ```

### Phase 5: 其他模块定位明确（低风险）

**目标**：明确各模块定位，无需大改动

1. `usage/` - 添加模块文档，明确为可观测性基础设施
2. `speech/` - 添加模块文档，明确为输入通道
3. `websocket/` - 添加模块文档，明确为通信基础设施
4. `event/` - 添加模块文档，明确为事件基础设施

### Phase 6: 清理和文档（低风险）

1. 删除空目录和无用文件
2. 更新各模块的 `__init__.py` 导出
3. 更新项目 README
4. 运行完整测试验证

---

## 五、重构后的依赖关系

```
                         ┌─────────────────────┐
                         │   _shared/domain    │
                         │   (ChatMessage,     │
                         │    TokenUsage, ...) │
                         └──────────┬──────────┘
                                    │
    ┌───────────────────────────────┼───────────────────────────────┐
    │                               │                               │
    ▼                               ▼                               ▼
┌───────────────────┐      ┌───────────────────┐      ┌───────────────────┐
│      agent/       │      │      memory/      │      │   conversation/   │
│    (核心域)       │      │     (核心域)      │      │    (支撑域)       │
│                   │      │                   │      │                   │
│  ├── context/     │      │  Retain/Recall/   │      │  ├── task (合入)  │
│  │   ├── window   │      │  Reflect          │      │  ├── message      │
│  │   └── resource │      │                   │      │  └── conversation │
│  └── tools/       │      │                   │      │                   │
│      ├── builtin  │      │                   │      │                   │
│      └── registry │      │                   │      │                   │
└─────────┬─────────┘      └───────────────────┘      └─────────┬─────────┘
          │                                                     │
          │              ┌───────────────────┐                  │
          │              │      chat/        │                  │
          └─────────────>│    (编排层)       │<─────────────────┘
                         │                   │
                         │  ChatService      │
                         │  (仅编排逻辑)     │
                         └─────────┬─────────┘
                                   │
           ┌───────────────────────┼───────────────────────┐
           │                       │                       │
           ▼                       ▼                       ▼
┌───────────────────┐   ┌───────────────────┐   ┌───────────────────┐
│    knowledge/     │   │     sandbox/      │   │       llm/        │
│    (支撑域)       │   │    (支撑域)       │   │    (通用域)       │
│                   │   │                   │   │                   │
│  可独立部署       │   │  可独立部署       │   │  ModelClient      │
└───────────────────┘   └───────────────────┘   └───────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                          基础设施层                                  │
├───────────────────┬───────────────────┬───────────────────┬─────────┤
│     event/        │    websocket/     │     usage/        │embedding│
│   (事件总线)      │   (实时通信)      │   (可观测性)      │(向量化) │
└───────────────────┴───────────────────┴───────────────────┴─────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                          数据层 / 输入层                             │
├───────────────────┬───────────────────┬─────────────────────────────┤
│    resource/      │     speech/       │    _infrastructure/         │
│   (资源CRUD)      │   (语音输入)      │   (数据库、存储)            │
└───────────────────┴───────────────────┴─────────────────────────────┘
```

### 核心依赖规则

1. **共享内核**：`_shared/domain` 可被所有层依赖
2. **核心域**：`agent`、`memory` 只依赖共享内核和基础设施
3. **支撑域**：`conversation`、`knowledge`、`sandbox` 可依赖核心域
4. **编排层**：`chat` 协调所有域，但不包含业务逻辑
5. **基础设施**：被所有层依赖，但不依赖业务层

---

## 六、风险评估

| 阶段      | 风险等级 | 影响范围                       | 回滚难度 | 预估工作量 |
|---------|------|----------------------------|------|-------|
| Phase 1 | 低    | import 路径变化                | 简单   | 小     |
| Phase 2 | 中    | task 相关代码                  | 中等   | 中     |
| Phase 3 | 高    | agent/context/tools 大量文件移动 | 较难   | 大     |
| Phase 4 | 低    | chat + resource 调整         | 简单   | 小     |
| Phase 5 | 低    | 仅文档                        | 无需   | 小     |
| Phase 6 | 低    | 清理                         | 简单   | 小     |

### 风险缓解措施

1. **每个 Phase 完成后提交 Git**，便于回滚
2. **Phase 3 可拆分**：先合并 context，再合并 tools
3. **保留重导出**：旧路径暂时保留，逐步迁移

---

## 七、确认事项

请确认以下问题后开始实施：

1. **执行顺序**：按 1→2→3→4→5→6 顺序执行，是否可以？
2. **Phase 3 拆分**：是否需要将 context 和 tools 分开执行？
3. **兼容期**：旧的 import 路径保留多久？（建议重构完成后统一删除）
4. **测试验证**：每个 Phase 完成后是否运行测试？

---

## 八、重构后的最终架构

### 目录结构

```
src/
├── _infrastructure/           # 通用基础设施层
│   ├── persistence/          # 数据库持久化
│   ├── llm/                  # LLM/ASR 服务
│   ├── embedding/            # 向量化服务
│   ├── event/                # 事件总线
│   └── websocket/            # WebSocket 通信
├── _interfaces/              # 接口层
│   └── api/                  # FastAPI 路由和依赖
├── _shared/                  # 共享内核
│   ├── domain/               # ChatMessage, TokenUsage 等
│   └── kernel/               # 通用工具
├── agent/                    # Agent Core 核心域
│   ├── core/                 # Agent, AgentExecutor
│   ├── domain/               # AgentTask, AgentResult
│   ├── context/              # 上下文管理
│   ├── tools/                # 工具系统
│   └── memory/               # 记忆系统
├── conversation/             # 会话支撑域
│   ├── domain/               # Task, Conversation
│   ├── application/          # ConversationService, Orchestrator
│   └── infrastructure/       # 持久化
├── knowledge/                # 知识库支撑域（可独立部署）
├── sandbox/                  # 沙箱支撑域（可独立部署）
├── resource/                 # 资源管理
├── speech/                   # 语音输入
└── usage/                    # 可观测性
```

### 模块职责一览

| 模块                         | 定位     | 核心职责                              | 可独立部署 |
|----------------------------|--------|-----------------------------------|-------|
| `agent/`                   | 核心域    | Agent 执行引擎（含上下文、工具、记忆）           | 否     |
| `agent/context/`           | 核心域子模块 | Token 预算、压缩、Warm 存储              | -     |
| `agent/tools/`             | 核心域子模块 | 工具注册、执行、内置工具                     | -     |
| `agent/memory/`            | 核心域子模块 | 长期记忆（Retain/Recall/Reflect）      | -     |
| `conversation/`            | 支撑域    | 会话 + 任务 + 消息 + 编排                | 否     |
| `knowledge/`               | 支撑域    | 知识库管理和检索                         | **是** |
| `sandbox/`                 | 支撑域    | 代码执行沙箱                           | **是** |
| `_infrastructure/llm/`     | 通用基础设施 | LLM/ASR 调用                       | 否     |
| `_infrastructure/event/`   | 通用基础设施 | 事件总线                             | 否     |
| `_infrastructure/websocket/`| 通用基础设施 | 实时通信                             | 否     |
| `_infrastructure/embedding/`| 通用基础设施 | 向量化                              | 否     |
| `resource/`                | 数据层    | 资源 CRUD                          | 否     |
| `speech/`                  | 输入通道   | 语音识别                             | 否     |
| `usage/`                   | 可观测性   | Token 用量统计                       | 否     |
| `_shared/`                 | 共享内核   | 共享类型和工具                          | -     |
| `_infrastructure/persistence/` | 全局基础设施 | 数据库、存储                        | -     |

### 兼容层

为保持向后兼容，以下模块保留为重导出层（标记为已废弃）：
- `src/llm/` → `src._infrastructure.llm`
- `src/embedding/` → `src._infrastructure.embedding`
- `src/event/` → `src._infrastructure.event`
- `src/websocket/` → `src._infrastructure.websocket`
- `src/chat/` → `src.conversation` (Orchestrator)

---

## 九、重构完成总结

重构按以下阶段完成：

1. **Phase 1**: 共享类型提取（ChatMessage, TokenUsage → _shared/domain）
2. **Phase 2**: Task 合入 Conversation
3. **Phase 3**: Context 和 Tools 合入 Agent
4. **Phase 4**: Chat 简化 + Resource 调整
5. **Phase 5**: 其他模块定位明确
6. **Phase 6**: 清理和文档更新
7. **Phase 7**: Memory 合入 Agent Core
8. **Phase 8**: Chat 合入 Conversation（Orchestrator）
9. **Phase 9**: 通用域/基础设施调整（llm, embedding, event, websocket → _infrastructure/）

所有阶段均已完成，架构符合原方案设计。
