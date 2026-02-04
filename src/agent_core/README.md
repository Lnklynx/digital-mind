# Agent Core 模块

> **类型**：核心域
> **最后更新**：2026-02-04

## 概述

Agent Core 模块提供 Agent 执行引擎，包括 ReAct 循环、工具系统、长期记忆、上下文窗口管理。它是 AI Agent 的核心实现，负责将用户意图转化为具体的工具调用和执行。

## 职责

- **Agent 执行**：实现 ReAct（Reasoning + Acting）循环
- **工具系统**：工具注册、调用、结果处理
- **长期记忆**：存储和检索 Agent 的长期记忆
- **上下文管理**：管理上下文窗口，优化 token 使用

**边界**：本模块不处理具体的业务逻辑（由各业务模块的工具实现），也不处理会话管理（由 conversation 模块负责）。

## 架构

### DDD 层次

```
agent_core/
├── agent/                    # Agent 执行引擎
│   ├── react_agent.py       # ReAct Agent 实现
│   └── base_agent.py        # Agent 基类
├── tools/                    # 工具系统
│   ├── builtin/             # 内置工具（browser_use, shell, etc.）
│   ├── registry.py          # 工具注册表
│   └── base_tool.py         # 工具基类
├── memory/                   # 长期记忆
│   ├── memory_service.py    # 记忆服务
│   └── memory_store.py      # 记忆存储
└── context/                  # 上下文管理
    ├── context_manager.py   # 上下文管理器
    └── window.py            # 上下文窗口
```

### 关键组件

#### Agent 层

**核心类**：
- `ReactAgent`：ReAct Agent 实现
  - 关键方法：`run()`, `think()`, `act()`
  - 职责：执行 ReAct 循环，生成思考和行动

#### 工具层

**工具系统**：
- `ToolRegistry`：工具注册表
  - 职责：注册、查找、调用工具
  - 关键方法：`register()`, `get_tool()`, `call_tool()`

**内置工具**：
- `browser_use`：浏览器自动化工具
- `shell`：Shell 命令执行工具
- `file_operations`：文件操作工具

#### 记忆层

**记忆服务**：
- `MemoryService`：记忆服务
  - 职责：存储和检索 Agent 的长期记忆
  - 关键方法：`store()`, `retrieve()`, `search()`

#### 上下文层

**上下文管理**：
- `ContextManager`：上下文管理器
  - 职责：管理上下文窗口，优化 token 使用
  - 关键方法：`add_message()`, `get_context()`, `trim()`

## 公开 API

```python
# 注意：agent_core 没有顶层导出，请直接从子模块导入

from src.agent_core.agent import ReactAgent
from src.agent_core.tools import ToolRegistry, BaseTool
from src.agent_core.memory import MemoryService
from src.agent_core.context import ContextManager
```

## 依赖关系

### 内部依赖
- `_infrastructure.llm`：LLM 服务（调用大模型）
- `_infrastructure.embedding`：向量化服务（记忆检索）
- `_shared.domain`：共享领域类型

### 外部依赖
- `langchain`：部分工具实现
- `playwright`：浏览器自动化（browser_use 工具）

## 使用示例

### 创建和运行 Agent

```python
from src.agent_core.agent import ReactAgent
from src.agent_core.tools import ToolRegistry

# 创建工具注册表
registry = ToolRegistry()
registry.register(my_tool)

# 创建 Agent
agent = ReactAgent(
    tools=registry,
    llm_client=llm_client,
)

# 运行 Agent
result = await agent.run(
    task="帮我分析这段代码",
    context=context,
)
```

### 注册自定义工具

```python
from src.agent_core.tools import BaseTool

class MyTool(BaseTool):
    name = "my_tool"
    description = "My custom tool"

    async def execute(self, **kwargs):
        # 工具实现
        return result

# 注册工具
registry.register(MyTool())
```

## 配置

环境变量：
- `AGENT_MAX_ITERATIONS`：Agent 最大迭代次数，默认 10
- `CONTEXT_WINDOW_SIZE`：上下文窗口大小，默认 4096

## 设计决策

### 为什么使用 ReAct 模式？

ReAct（Reasoning + Acting）模式让 Agent 能够：
1. **思考**（Reasoning）：分析问题，制定计划
2. **行动**（Acting）：调用工具，执行操作
3. **观察**（Observation）：获取工具结果，调整计划

这种模式比单纯的工具调用更智能，能够处理复杂的多步骤任务。

### 工具系统设计

- **插件化**：工具通过注册表动态注册，易于扩展
- **标准化**：所有工具继承 BaseTool，统一接口
- **隔离性**：工具执行与 Agent 逻辑分离，便于测试和维护

## 相关文档

- [MODULE_INDEX.md](../../docs/MODULE_INDEX.md)
- [DDD_PRACTICE_GUIDE.md](../../DDD_PRACTICE_GUIDE.md)
- [conversation/README.md](../conversation/README.md)

## 待完善

- [ ] 添加工具调用的并发控制
- [ ] 支持工具调用的重试和降级
- [ ] 优化上下文窗口管理算法
- [ ] 添加 Agent 执行的可观测性（tracing）
