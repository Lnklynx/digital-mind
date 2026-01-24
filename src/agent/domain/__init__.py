"""Agent领域层

领域层包含：
- 领域模型（AgentTask、AgentResult）
- 值对象（ExecutionState）
"""

from .task import AgentTask
from .result import AgentResult, PendingUserInput
from .execution_state import ExecutionState

__all__ = [
    "AgentTask",
    "AgentResult",
    "PendingUserInput",
    "ExecutionState",
]
