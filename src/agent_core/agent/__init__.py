"""Agent Core 子模块

Agent 执行引擎的核心组件：
- domain/: 领域模型（AgentTask、AgentResult、ExecutionState）
- application/: 应用层（Agent、AgentFactory）
- infrastructure/: 基础设施（AgentExecutor、PromptBuilder）
- config/: 配置加载和验证
- prompts/: Prompt 模板
"""

# Domain exports
from .domain import AgentResult, AgentTask, ExecutionState, PendingUserInput

# Application exports
from .application import Agent, AgentFactory

# Infrastructure exports
from .infrastructure import (
    AgentExecutor,
    ExecutionCallbacks,
    ExecutionServices,
    PromptBuilder,
)

__all__ = [
    # Domain
    "AgentTask",
    "AgentResult",
    "PendingUserInput",
    "ExecutionState",
    # Application
    "Agent",
    "AgentFactory",
    # Infrastructure
    "AgentExecutor",
    "PromptBuilder",
    "ExecutionServices",
    "ExecutionCallbacks",
]
