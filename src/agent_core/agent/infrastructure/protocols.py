"""Agent执行相关的协议和接口定义

定义执行过程中需要的服务接口和回调接口。
"""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol, TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src._shared.domain import ChatMessage
    from src.agent_core.agent.infrastructure.prompt_builder import PromptBuilder
    from src.agent_core.context.application.context_service import ContextService
    from src._infrastructure.llm import LLMResponse, ModelClient
    from src.agent_core.tools.core.registry import ToolRegistry
    from src._infrastructure.event.domain import BrowserFrameData
    from src.conversation.application.task_service import TaskApplicationService
    from src.conversation.application import ConversationService


class CallbackEvent(str, Enum):
    """执行回调事件枚举

    定义所有可用的回调事件名称，避免魔法字符串。
    枚举值对应 ExecutionCallbacks 协议中的方法名（去掉 'on_' 前缀）。
    """
    LLM_START = "llm_start"
    LLM_END = "llm_end"
    TOOL_START = "tool_start"
    TOOL_END = "tool_end"
    MESSAGE_PERSIST = "message_persist"
    USAGE_RECORD = "usage_record"
    USER_INPUT_REQUESTED = "user_input_requested"


@dataclass
class ExecutionServices:
    """执行所需的所有依赖服务（唯一的服务容器）"""
    llm_client: "ModelClient"
    tool_registry: "ToolRegistry"
    prompt_builder: "PromptBuilder"
    context_service: "ContextService"
    task_service: "TaskApplicationService"
    conversation_service: "ConversationService"

    @classmethod
    def from_request(cls, tool_registry: "ToolRegistry") -> "ExecutionServices":
        """从请求级 tool_registry 创建 ExecutionServices（支持内置 + MCP 工具）"""
        from src._infrastructure.llm import model_client
        from src.agent_core.agent.infrastructure.prompt_builder import prompt_builder
        from src.agent_core.context.application import context_service
        from src.conversation.application.task_service import task_application_service
        from src.conversation import convo_service

        return cls(
            llm_client=model_client,
            tool_registry=tool_registry,
            prompt_builder=prompt_builder,
            context_service=context_service,
            task_service=task_application_service,
            conversation_service=convo_service,
        )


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
            output: str,
            browser_frame: Optional["BrowserFrameData"] = None,
            generated_images: Optional[list] = None,
    ) -> None:
        """工具执行结束"""
        ...

    async def on_message_persist(
            self,
            conversation_id: str,
            message: "ChatMessage",
            reasoning_content: str | None = None,
            task_id: str | None = None,
    ) -> None:
        """消息持久化

        Args:
            conversation_id: 会话ID
            message: 要持久化的消息
            reasoning_content: 深度思考模式的思考过程内容（可选）
            task_id: 关联的任务ID（可选）
        """
        ...

    async def on_usage_record(
            self,
            conversation_id: str,
            model: str,
            usage: dict,
            task_id: str,
            iteration: int,
    ) -> None:
        """使用统计记录"""
        ...

    async def on_user_input_requested(
            self,
            task_id: str,
            conversation_id: str,
            question: str,
            tool_call_id: str,
            timeout: int,
    ) -> None:
        """请求用户输入"""
        ...
