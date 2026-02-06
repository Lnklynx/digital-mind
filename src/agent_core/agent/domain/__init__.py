"""Agent领域层

领域层包含：
- 领域模型（AgentTask、AgentResult）
- 值对象（ExecutionState、AgentServices）
- 仓储接口（AgentConfigRepository）
"""

from .task import AgentTask
from .result import AgentResult
from .execution_state import ExecutionState
from .agent_config_repo import AgentConfigRepository
from .services import AgentServices

__all__ = [
    "AgentTask",
    "AgentResult",
    "ExecutionState",
    "AgentConfigRepository",
    "AgentServices",
]
