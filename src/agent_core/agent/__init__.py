"""Agent Core 子模块"""

# 仅保留核心 Domain 类型
from .domain.task import AgentTask
from .domain.result import AgentResult, PendingUserInput
from .domain.execution_state import ExecutionState

# 仅保留应用服务
from .application.agent import Agent
from .application.factory import AgentFactory

__all__ = [
    "AgentTask",
    "AgentResult",
    "PendingUserInput",
    "ExecutionState",
    "Agent",
    "AgentFactory",
]
