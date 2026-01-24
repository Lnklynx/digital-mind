"""Agent执行相关的协议和接口定义

定义执行过程中需要的服务接口和回调接口。
"""
from dataclasses import dataclass
from typing import Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from src._shared.domain import ChatMessage
    from src.agent_core.agent.infrastructure.prompt_builder import PromptBuilder
    from src.agent_core.context.application.context_manager import ContextManager
    from src._infrastructure.llm import LLMResponse, ModelClient
    from src.agent_core.tools.core.registry import ToolRegistry


@dataclass
class ExecutionServices:
    """执行所需的所有服务

    封装 AgentExecutor 执行所需的所有依赖服务。
    """
    llm_client: "ModelClient"
    tool_registry: "ToolRegistry"
    prompt_builder: "PromptBuilder"
    context_service: "ContextManager"


class ExecutionCallbacks(Protocol):
    """执行回调接口

    定义执行过程中的回调方法，用于处理副作用（事件、持久化、统计）。
    """

    async def on_llm_start(self, task_id: str) -> None:
        """LLM 调用开始"""
        ...

    async def on_llm_end(self, task_id: str, response: "LLMResponse") -> None:
        """LLM 调用结束"""
        ...

    async def on_tool_start(
            self,
            task_id: str,
            tool_name: str,
            tool_call_id: str,
            args: dict
    ) -> None:
        """工具执行开始"""
        ...

    async def on_tool_end(
            self,
            task_id: str,
            tool_name: str,
            tool_call_id: str,
            args: dict,
            output: str
    ) -> None:
        """工具执行结束"""
        ...

    async def on_message_persist(
            self,
            conversation_uid: str,
            message: "ChatMessage"
    ) -> None:
        """消息持久化"""
        ...

    async def on_usage_record(
            self,
            conversation_uid: str,
            model: str,
            usage: dict,
            task_id: str,
            iteration: int,
    ) -> None:
        """使用统计记录"""
        ...
