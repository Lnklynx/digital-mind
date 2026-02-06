"""Agent核心类 - 重构版

Agent作为入口，委托核心执行逻辑给AgentExecutor领域服务。
"""
from typing import TYPE_CHECKING

from src._infrastructure.event import (
    AgentThoughtData,
    EventMetadata,
    EventType,
    FinalAnswerData,
    LLMStatusData,
    TaskEvent,
    ToolResultData,
    ToolStatusData,
    UsageMeta,
    UserInputRequestData,
    event_bus,
)
from src._infrastructure.llm import LLMResponse
from src._infrastructure.llm.application.client import model_client
from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger
from src.agent_core.agent.config.schema import AgentConfig
from src.agent_core.agent.domain.result import AgentResult
from src.agent_core.agent.domain.task import AgentTask
from src.agent_core.agent.infrastructure.executor import AgentExecutor
from src.agent_core.agent.infrastructure.protocols import ExecutionCallbacks, ExecutionServices
from src.conversation.application import ConversationService
from src.usage.application.usage_service import usage_service

if TYPE_CHECKING:
    from src.agent_core.context.application.context_service import ContextService
    from src.agent_core.tools.core.registry import ToolRegistry
    from src.agent_core.agent.infrastructure.prompt_builder import PromptBuilder

logger = get_logger(__name__)


class Agent:
    """Agent实体

    职责:
    1. 提供公共接口
    2. 处理副作用（事件、持久化、使用统计）
    3. 委托核心执行逻辑给AgentExecutor

    核心执行逻辑已提取到AgentExecutor领域服务。

    记忆服务设计：
    - 记忆是用户级别的数据，使用全局单例服务
    - Agent 不再持有 memory_service 实例
    - PromptBuilder 通过配置控制记忆使用策略
    """

    def __init__(
            self,
            config: AgentConfig,
            context_service: "ContextService",
            tool_registry: "ToolRegistry",
            prompt_builder: "PromptBuilder",
            conversation_service: "ConversationService",
    ):
        self._config = config
        self._context = context_service
        self._tools = tool_registry
        self._prompt = prompt_builder
        self._conversation_service = conversation_service
        self._current_conversation_id: str | None = None

        # 创建执行器（只传递配置）
        self._executor = AgentExecutor(config=config)

        # 创建 LLM 客户端
        self._llm_client = model_client

        logger.info(f"Agent初始化完成: {config.agent_id}")

    @property
    def config(self) -> AgentConfig:
        return self._config

    @property
    def context(self) -> "ContextService":
        return self._context

    @property
    def tools(self) -> "ToolRegistry":
        return self._tools

    async def run(self, task: AgentTask) -> AgentResult:
        """执行任务 - 委托给AgentExecutor

        Args:
            task: Agent任务

        Returns:
            执行结果
        """
        logger.info(f"开始执行任务: {task.task_id}")

        # 保存当前会话ID，用于获取用量信息
        self._current_conversation_id = task.conversation_id

        # 创建执行服务
        services = ExecutionServices(
            llm_client=self._llm_client,
            tool_registry=self._tools,
            prompt_builder=self._prompt,
            context_service=self._context,
        )

        # 创建回调实现
        callbacks = self._create_callbacks()

        # 委托给执行器
        result = await self._executor.execute(
            task=task,
            services=services,
            callbacks=callbacks,
        )

        logger.info(
            f"任务执行完成: {task.task_id}, "
            f"迭代次数: {result.iteration_count}, "
            f"需要用户输入: {result.needs_user_input}"
        )

        return result

    def _create_callbacks(self) -> ExecutionCallbacks:
        """创建回调实现"""
        agent = self

        class AgentCallbacks:
            """Agent回调实现"""

            async def on_llm_start(self, task_id: str) -> None:
                await agent._emit_event(
                    task_id,
                    TaskEvent(
                        task_id=task_id,
                        conversation_id=agent._current_conversation_id,
                        event_type=EventType.STATUS_LLM_CALLING,
                        data=LLMStatusData(message="正在调用 LLM..."),
                    ),
                )

            async def on_llm_end(self, task_id: str, response: LLMResponse) -> None:
                if response.has_tool_calls():
                    await agent._emit_thought_event(task_id, response)
                else:
                    await agent._emit_final_event(task_id, response.content)

            async def on_tool_start(
                    self,
                    task_id: str,
                    tool_name: str,
                    tool_call_id: str,
                    args: dict
            ) -> None:
                await agent._emit_event(
                    task_id,
                    TaskEvent(
                        task_id=task_id,
                        conversation_id=agent._current_conversation_id,
                        event_type=EventType.STATUS_TOOL_EXECUTING,
                        data=ToolStatusData(
                            tool_name=tool_name,
                            tool_call_id=tool_call_id,
                            args=args,
                        ),
                    ),
                )

            async def on_tool_end(
                    self,
                    task_id: str,
                    tool_name: str,
                    tool_call_id: str,
                    args: dict,
                    output: str,
                    browser_frame=None
            ) -> None:
                await agent._emit_event(
                    task_id,
                    TaskEvent(
                        task_id=task_id,
                        conversation_id=agent._current_conversation_id,
                        event_type=EventType.CONTENT_TOOL_RESULT,
                        data=ToolResultData(
                            tool_name=tool_name,
                            tool_call_id=tool_call_id,
                            tool_input=args,
                            tool_output=output,
                            browser_frame=browser_frame,
                        ),
                    ),
                )

            async def on_message_persist(
                    self,
                    conversation_id: str,
                    message: ChatMessage,
                    reasoning_content: str | None = None,
            ) -> None:
                if not conversation_id:
                    return

                try:
                    await agent._conversation_service.add_chat_message(
                        conversation_id,
                        message,
                        reasoning_content=reasoning_content
                    )
                    logger.info(f"持久化消息成功 | role: {message.role}")
                except Exception as e:
                    logger.error(f"持久化消息失败 | error: {e}", exc_info=True)

            async def on_usage_record(
                    self,
                    conversation_id: str,
                    model: str,
                    usage: dict,
                    task_id: str,
                    iteration: int,
            ) -> None:
                try:
                    await usage_service.record(
                        conversation_id=conversation_id,
                        model=model,
                        usage=usage,
                        task_id=task_id,
                        iteration=iteration,
                    )
                except Exception as e:
                    logger.error(f"记录使用统计失败 | error: {e}", exc_info=True)

            async def on_check_cancellation(self, task_id: str) -> bool:
                """检查任务是否被取消"""
                try:
                    from src.conversation.application.task_service import task_application_service
                    from src.conversation.domain import TaskStatus

                    task = await task_application_service.get_task(task_id)
                    return task.status == TaskStatus.CANCELLED if task else False
                except Exception as e:
                    logger.error(f"检查取消状态失败 | error: {e}", exc_info=True)
                    return False

            async def on_user_input_requested(
                    self,
                    task_id: str,
                    conversation_id: str,
                    question: str,
                    tool_call_id: str,
                    timeout: int,
            ) -> None:
                """请求用户输入"""
                await agent._emit_event(
                    task_id,
                    TaskEvent(
                        task_id=task_id,
                        conversation_id=conversation_id,
                        event_type=EventType.CONTENT_USER_INPUT_REQUESTED,
                        data=UserInputRequestData(
                            question=question,
                            tool_call_id=tool_call_id,
                            timeout=timeout,
                        ),
                    ),
                )
                logger.info(f"发送用户输入请求事件 | task_id: {task_id}, question: {question[:50]}...")

        return AgentCallbacks()

    async def _emit_event(self, task_id: str, event: TaskEvent):
        """发送事件

        Args:
            task_id: 任务ID
            event: 任务事件
        """
        if task_id:
            await event_bus.emit(event)

    async def _emit_thought_event(self, task_id: str, response):
        """发送思考过程事件

        Args:
            task_id: 任务ID
            response: LLM响应
        """
        tool_calls_data = [
            {"id": tc.id, "name": tc.name, "args": tc.arguments}
            for tc in response.tool_calls
        ]

        # 构建metadata（包含用量信息）
        metadata = None
        if self._current_conversation_id:
            try:
                context_current = await usage_service.get_context_usage(self._current_conversation_id)
                metadata = EventMetadata(
                    usage=UsageMeta(
                        context_current=context_current,
                        context_limit=262144  # TODO: 从模型配置读取
                    )
                )
            except Exception as e:
                logger.error(f"获取会话用量失败 | error: {e}", exc_info=True)

        await self._emit_event(
            task_id,
            TaskEvent(
                task_id=task_id,
                conversation_id=self._current_conversation_id,
                event_type=EventType.CONTENT_AGENT_THOUGHT,
                data=AgentThoughtData(
                    content=response.content if response.content else None,
                    reasoning_content=response.reasoning_content if response.reasoning_content else None,
                    tool_calls=tool_calls_data,
                    metadata=metadata,
                ),
            ),
        )

        logger.info(f"LLM请求调用工具: {[tc['name'] for tc in tool_calls_data]}")

    async def _emit_final_event(self, task_id: str, content: str | None):
        """发送最终答案事件

        Args:
            task_id: 任务ID
            content: 内容
        """
        if content:
            # 构建metadata（包含用量信息）
            metadata = None
            if self._current_conversation_id:
                try:
                    context_current = await usage_service.get_context_usage(self._current_conversation_id)
                    metadata = EventMetadata(
                        usage=UsageMeta(
                            context_current=context_current,
                            context_limit=262144  # TODO: 从模型配置读取
                        )
                    )
                except Exception as e:
                    logger.error(f"获取会话用量失败 | error: {e}", exc_info=True)

            await self._emit_event(
                task_id,
                TaskEvent(
                    task_id=task_id,
                    conversation_id=self._current_conversation_id,
                    event_type=EventType.CONTENT_MESSAGE_FINAL,
                    data=FinalAnswerData(
                        content=content,
                        finish_reason="stop",
                        metadata=metadata
                    ),
                ),
            )

        logger.info("LLM未请求工具调用，直接生成回复")
