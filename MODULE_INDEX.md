# Digital Mind - 模块索引

> 最后更新：2026-02-04
> 用途：快速查找模块职责和边界，降低代码探索的 token 消耗

## 模块概览

| 模块                  | 类型   | 职责                          | 关键导出                                        |
|---------------------|------|-----------------------------|---------------------------------------------|
| **_infrastructure** | 基础设施 | 通用技术基础设施（数据库、LLM、存储、事件）     | Base, event_bus, ObjectStorage, ModelClient |
| **_shared**         | 共享内核 | 跨界限上下文的共享组件和工具              | ChatMessage, TokenUsage, HTTP 响应            |
| **_interfaces**     | 接口层  | HTTP API 路由和接口定义            | FastAPI routes                              |
| **agent_core**      | 核心域  | Agent 执行引擎（ReAct、工具、记忆、上下文） | 直接从子模块导入                                    |
| **conversation**    | 支撑域  | 会话、消息、任务管理和聊天编排             | Task, convo_service, chat_orchestrator      |
| **knowledge**       | 核心域  | 知识库管理和文档检索                  | kb_service, RetrievalStrategy               |
| **sandbox**         | 核心域  | 隔离代码执行环境                    | get_sandbox_manager, SandboxMode            |
| **resource**        | 支撑域  | 资源管理（文件、图片等）                | resource_service                            |
| **usage**           | 支撑域  | LLM 使用量统计和计费                | usage_service                               |
| **speech**          | 支撑域  | 语音识别和合成                     | speech_service                              |

## 模块依赖图

```
┌─────────────────────────────────────────────────────────────┐
│                    _interfaces (API 层)                      │
│                  FastAPI routes & endpoints                  │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                      应用层 (各模块)                          │
│  conversation  knowledge  sandbox  resource  usage  speech   │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                      agent_core (核心)                        │
│              Agent 执行引擎 + 工具系统 + 记忆                  │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                  _infrastructure (基础设施)                   │
│        database  llm  embedding  event  storage  websocket   │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    _shared (共享内核)                         │
│              domain  kernel  utils  tracing                  │
└─────────────────────────────────────────────────────────────┘
```

### 依赖关系说明

- **_shared**: 被所有模块依赖，提供共享类型和工具
- **_infrastructure**: 被业务模块依赖，提供技术基础设施
- **agent_core**: 被 conversation 依赖，提供 Agent 执行能力
- **conversation**: 编排其他模块，是应用的核心协调者
- **sandbox, knowledge, resource, usage, speech**: 独立的业务模块，通过 conversation 协调

## 模块详情

### _infrastructure (基础设施层)

- **路径**：`src/_infrastructure/`
- **类型**：基础设施
- **职责**：提供通用技术基础设施，包括数据库、LLM 服务、向量化、事件总线、对象存储、WebSocket
- **子模块**：
    - `database/`: PostgreSQL 持久化（SQLAlchemy）
    - `llm/`: LLM 服务（ModelClient、Provider）
    - `embedding/`: 向量化服务
    - `event/`: 事件总线和订阅
    - `storage/`: 对象存储（MinIO、OSS）
    - `websocket/`: WebSocket 通信
- **关键组件**：Base, User, event_bus, ObjectStorage, ModelClient
- **公开 API**：10+ 个导出
- **依赖**：_shared
- **详细文档**：[src/_infrastructure/README.md](../src/_infrastructure/README.md)

### _shared (共享内核)

- **路径**：`src/_shared/`
- **类型**：共享内核
- **职责**：提供跨界限上下文共享的核心组件和工具
- **子模块**：
    - `domain/`: 共享领域类型（ChatMessage, TokenUsage）
    - `kernel/`: HTTP 响应、异常处理、错误码
    - `utils/`: 工具函数（日志、序列化）
    - `tracing/`: 追踪装饰器
- **关键组件**：ChatMessage, TokenUsage, HTTPResponse, 异常类
- **公开 API**：无顶层导出，直接从子模块导入
- **依赖**：无
- **详细文档**：[src/_shared/README.md](../src/_shared/README.md)

### _interfaces (接口层)

- **路径**：`src/_interfaces/`
- **类型**：接口层
- **职责**：HTTP API 路由和接口定义
- **子模块**：
    - `api/`: FastAPI 路由
- **关键组件**：FastAPI routes
- **公开 API**：FastAPI app
- **依赖**：所有业务模块
- **详细文档**：[src/_interfaces/README.md](../src/_interfaces/README.md)

### agent_core (Agent 核心)

- **路径**：`src/agent_core/`
- **类型**：核心域
- **职责**：提供 Agent 执行引擎，包括 ReAct 循环、工具系统、长期记忆、上下文窗口管理
- **子模块**：
    - `agent/`: ReAct 执行引擎
    - `tools/`: 工具系统（内置工具、工具注册）
    - `memory/`: 长期记忆
    - `context/`: 上下文窗口管理
- **关键组件**：ReactAgent, ToolRegistry, MemoryService, ContextManager
- **公开 API**：无顶层导出，直接从子模块导入
- **依赖**：_infrastructure.llm, _shared
- **详细文档**：[src/agent_core/README.md](../src/agent_core/README.md)

### conversation (会话管理)

- **路径**：`src/conversation/`
- **类型**：支撑域
- **职责**：会话、消息、任务管理，以及聊天编排（协调 Agent、工具、记忆）
- **DDD 层次**：domain, application, infrastructure, api
- **关键组件**：
    - Task, TaskStatus (领域模型)
    - convo_service (会话服务)
    - task_application_service (任务服务)
    - chat_orchestrator (聊天编排器)
- **公开 API**：5 个导出
- **依赖**：agent_core, _infrastructure, _shared
- **详细文档**：[src/conversation/README.md](../src/conversation/README.md)

### knowledge (知识库)

- **路径**：`src/knowledge/`
- **类型**：核心域
- **职责**：知识库管理、文档存储、向量检索
- **DDD 层次**：domain, application, infrastructure, api
- **关键组件**：KnowledgeBase, Document, kb_service, RetrievalStrategy
- **公开 API**：待完善
- **依赖**：_infrastructure.embedding, _infrastructure.database, _shared
- **详细文档**：[src/knowledge/README.md](../src/knowledge/README.md)

### sandbox (沙箱执行)

- **路径**：`src/sandbox/`
- **类型**：核心域
- **职责**：提供隔离的代码执行环境，支持 Docker 容器和本地进程两种模式
- **DDD 层次**：domain, application, infrastructure
- **关键组件**：
    - SandboxApplicationService (应用服务)
    - Container, ExecutionService (领域服务)
    - SandboxMode, ExecutionResult (值对象)
- **公开 API**：5 个导出
- **依赖**：_infrastructure.storage (MinIO), docker
- **详细文档**：[src/sandbox/README.md](../src/sandbox/README.md)

### resource (资源管理)

- **路径**：`src/resource/`
- **类型**：支撑域
- **职责**：资源管理（文件、图片等）
- **DDD 层次**：domain, application, infrastructure, api
- **关键组件**：Resource, resource_service
- **公开 API**：待完善
- **依赖**：_infrastructure.storage, _shared
- **详细文档**：[src/resource/README.md](../src/resource/README.md)

### usage (使用量统计)

- **路径**：`src/usage/`
- **类型**：支撑域
- **职责**：LLM 使用量统计和计费
- **DDD 层次**：domain, application, infrastructure, api
- **关键组件**：LLMUsage, usage_service
- **公开 API**：待完善
- **依赖**：_infrastructure.database, _shared
- **详细文档**：[src/usage/README.md](../src/usage/README.md)

### speech (语音服务)

- **路径**：`src/speech/`
- **类型**：支撑域
- **职责**：语音识别（ASR）和语音合成（TTS）
- **DDD 层次**：domain, application, infrastructure, api
- **关键组件**：speech_service, ASR, TTS
- **公开 API**：待完善
- **依赖**：_infrastructure.llm, _shared
- **详细文档**：[src/speech/README.md](../src/speech/README.md)

## 使用指南

### 探索代码前

1. 先阅读本索引，了解模块概览
2. 根据任务识别相关模块
3. 阅读相关模块的 README.md
4. 再进行有针对性的代码探索

### 修改代码后

如果修改了以下内容，需要更新文档：

- ✅ 公开 API（`__init__.py` 的 `__all__`）
- ✅ 模块职责或边界
- ✅ 模块间依赖关系
- ❌ 内部实现细节（不需要更新文档）

### 创建新模块

1. 创建模块目录结构
2. 使用模板生成 `README.md`
3. 在本索引中添加新条目
4. 更新依赖关系图

## 相关文档

- [DDD_PRACTICE_GUIDE.md](../DDD_PRACTICE_GUIDE.md) - DDD 实践指南
- [README.md](../README.md) - 项目总体说明

## 维护说明

- **更新频率**：公开 API 或模块结构变化时更新
- **文档粒度**：模块级别 + 关键组件级别
- **保持简洁**：本文档目标 100-200 行，详细信息放在模块 README
