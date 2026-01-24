"""Agent 模块 - Agent Core 核心域

包含 Agent 执行引擎的核心组件。

子模块：
- agent/: Agent 执行核心（domain/application/infrastructure/config/prompts）
- context/: 上下文管理（Token 预算、压缩、Warm 存储）
- tools/: 工具系统（注册、执行、内置工具）
- memory/: 长期记忆系统（Retain/Recall/Reflect）

架构：
每个子模块采用统一的 DDD 分层结构：
- domain/: 领域模型和值对象
- application/: 应用服务
- infrastructure/: 基础设施实现
"""

# Core 子模块导出
from src.agent_core.agent import (
    Agent,
    AgentExecutor,
    AgentFactory,
    AgentResult,
    AgentTask,
    ExecutionState,
    PendingUserInput,
    PromptBuilder,
)

# Context 子模块导出
from src.agent_core.context import (
    ContentRef,
    ContextConfig,
    ContextManager,
    ContextTier,
    ResourceContext,
    ResourceContextBuilder,
    ResourceContextConfig,
    ResourceContextItem,
    ToolResultSummarizer,
)

# Tools 子模块导出
from src.agent_core.tools import ToolService

# Memory 子模块导出
from src.agent_core.memory import (
    EmbeddingStore,
    EntityType,
    MemoryApplicationService,
    MemoryItem,
    MemoryRetriever,
    MemoryType,
    RetrievalResult,
)

__all__ = [
    # Core
    "Agent",
    "AgentExecutor",
    "AgentFactory",
    "AgentResult",
    "AgentTask",
    "ExecutionState",
    "PendingUserInput",
    "PromptBuilder",
    # Context
    "ContextManager",
    "ContextConfig",
    "ContextTier",
    "ContentRef",
    "ToolResultSummarizer",
    "ResourceContextBuilder",
    "ResourceContextConfig",
    "ResourceContext",
    "ResourceContextItem",
    # Tools
    "ToolService",
    # Memory
    "MemoryApplicationService",
    "MemoryType",
    "EntityType",
    "MemoryItem",
    "RetrievalResult",
    "EmbeddingStore",
    "MemoryRetriever",
]
