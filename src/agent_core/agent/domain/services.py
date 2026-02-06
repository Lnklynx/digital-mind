"""Agent 服务集合

简单数据类，封装 Agent 执行所需的服务集合。
用于测试时注入 mock 服务。
"""
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.agent_core.agent.infrastructure import ExecutionServices

if TYPE_CHECKING:
    from src._infrastructure.llm.application.client import ModelClient
    from src.agent_core.tools.core.registry import ToolRegistry
    from src.agent_core.context.application.context_service import ContextService
    from src.agent_core.agent.infrastructure.prompt_builder import PromptBuilder
    from src.conversation.application import ConversationService


@dataclass
class AgentServices:
    """Agent 执行所需的服务集合

    简单数据类，非复杂 DI 容器。
    用于：
    1. 显式依赖，代码更清晰
    2. 测试时可以轻松注入 mock 服务
    3. 符合 DDD 的依赖注入原则（但不复杂）
    """
    llm_client: "ModelClient"
    tool_registry: "ToolRegistry"
    context_service: "ContextService"
    prompt_builder: "PromptBuilder"
    conversation_service: "ConversationService"

    @classmethod
    def from_globals(cls) -> "AgentServices":
        """从全局单例创建 AgentServices

        Returns:
            AgentServices 实例
        """
        from src._infrastructure.llm.application.client import model_client
        from src.agent_core.tools.core.registry import get_tool_registry
        from src.agent_core.context.application.context_service import (
            get_context_service,
        )
        from src.agent_core.agent.infrastructure.prompt_builder import (
            get_prompt_builder,
        )
        from src.conversation.application.conversation_service import convo_service

        return cls(
            llm_client=model_client,
            tool_registry=get_tool_registry(),
            context_service=get_context_service(),
            prompt_builder=get_prompt_builder(),
            conversation_service=convo_service,
        )

    def to_execution_services(self) -> "ExecutionServices":
        """转换为 ExecutionServices（用于 AgentExecutor）

        Returns:
            ExecutionServices 实例
        """
        from src.agent_core.agent.infrastructure.protocols import ExecutionServices

        return ExecutionServices(
            llm_client=self.llm_client,
            tool_registry=self.tool_registry,
            prompt_builder=self.prompt_builder,
            context_service=self.context_service,
        )
