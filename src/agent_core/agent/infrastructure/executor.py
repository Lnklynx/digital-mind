"""AgentExecutor领域服务

领域服务封装Agent的核心执行逻辑。
与Agent类的区别：AgentExecutor专注于纯执行逻辑，可独立测试。
"""
from typing import TYPE_CHECKING

from src._infrastructure.llm import LLMRequest
from src._shared.domain import ChatMessage
from src._shared.domain.messages import ContentType
from src._shared.tracing import traceable
from src._shared.utils.logger import get_logger
from src._shared.utils.token_counter import count_message_tokens
from src.agent_core.agent.domain.execution_state import ExecutionState
from src.agent_core.agent.domain.result import AgentResult
from src.agent_core.agent.domain.task import AgentTask
from src.agent_core.agent.infrastructure.protocols import (
    CallbackEvent,
    ExecutionServices,
)
from src.agent_core.tools.context import PendingUserInput as ToolPendingUserInput

if TYPE_CHECKING:
    from src.agent_core.agent.config.schema import AgentConfig
    from src.agent_core.agent.infrastructure.protocols import ExecutionServices

logger = get_logger(__name__)


class AgentExecutor:
    """Agent执行器 - 领域服务

    职责: 封装Agent的核心执行逻辑。

    特点:
    - 使用ExecutionState管理状态（不可变）
    - 核心while循环逻辑
    - 可独立测试
    - 通过ExecutionServices访问依赖
    - 通过ExecutionCallbacks处理副作用
    """

    def __init__(self, config: "AgentConfig"):
        """初始化执行器

        Args:
            config: Agent配置
        """
        self._config = config
        logger.info(f"AgentExecutor初始化完成 | agent_id: {config.agent_id}")

    # ==================== 辅助方法：统一事件发送和持久化 ====================

    async def _emit(self, callbacks: "ExecutionCallbacks | None", event: CallbackEvent, *args, **kwargs):
        """统一的事件发送方法

        Args:
            callbacks: 回调接口
            event: 回调事件枚举
            *args, **kwargs: 事件参数
        """
        if callbacks:
            method = getattr(callbacks, f"on_{event.value}", None)
            if method:
                await method(*args, **kwargs)

    async def _persist_message(
            self,
            callbacks: "ExecutionCallbacks | None",
            conversation_id: str,
            message: ChatMessage,
            reasoning_content: str | None = None,
            task_id: str | None = None,
    ):
        """统一的消息持久化方法

        Args:
            callbacks: 回调接口
            conversation_id: 会话ID
            message: 消息对象
            reasoning_content: 思考内容（可选）
            task_id: 关联的任务ID（可选）
        """
        if callbacks:
            await callbacks.on_message_persist(conversation_id, message, reasoning_content, task_id)

    @traceable(name="agent_execute", run_type="chain")
    async def execute(
            self,
            task: AgentTask,
            services: "ExecutionServices",
            callbacks: "ExecutionCallbacks | None" = None,
    ) -> AgentResult:
        """执行Agent任务

        Args:
            task: Agent任务
            services: 执行所需的服务
            callbacks: 回调接口（可选）

        Returns:
            执行结果
        """
        logger.info(f"AgentExecutor开始执行任务: {task.task_id}")

        # 构建 Prompt 缓存（只执行一次数据库查询和向量检索）
        if services.prompt_cache is None:
            current_query = task.messages[-1].content if task.messages else ""
            prompt_cache = await services.prompt_builder.build_prompt_cache(
                base_prompt=self._config.system_prompt,
                current_query=current_query,
                task_id=task.task_id,
                user_id=None,
                enable_memory=self._config.features.enable_memory,
                memory_config=self._config.memory if self._config.features.enable_memory else None,
            )
            # 更新 services 中的缓存
            services = ExecutionServices(
                llm_client=services.llm_client,
                tool_registry=services.tool_registry,
                prompt_builder=services.prompt_builder,
                context_service=services.context_service,
                prompt_cache=prompt_cache,
            )
            logger.info(f"Prompt 缓存已构建 | task_id: {task.task_id}")

        # 初始化执行状态
        state = ExecutionState.initial(task.messages)

        # 主执行循环
        while not state.should_stop(self._config.max_iterations):
            # 检查任务是否被取消
            if await self._check_cancellation(task.task_id, callbacks):
                logger.info(f"任务被取消 | task_id: {task.task_id}")
                break

            # 1. 调用LLM
            response = await self._think(
                task_id=task.task_id,
                conversation_id=task.conversation_id,
                messages=list(state.messages),
                iteration=state.iteration + 1,
                services=services,
                callbacks=callbacks,
            )

            # 2. 更新状态（添加LLM响应）
            state = state.with_llm_response(response)

            # 3. 持久化assistant消息
            assistant_msg = state.messages[-1]  # 最后一条是assistant消息
            reasoning_content = response.reasoning_content if response.reasoning_content else None
            await self._persist_message(callbacks, task.conversation_id, assistant_msg, reasoning_content, task.task_id)

            # 4. 发送LLM结束事件
            await self._emit(callbacks, CallbackEvent.LLM_END, task.task_id, response)

            # 5. 如果没有工具调用，结束执行
            if state.is_completed:
                break

            # 6. 执行工具
            tool_messages, pending = await self._act(
                task_id=task.task_id,
                conversation_id=task.conversation_id,
                tool_calls=response.tool_calls,
                services=services,
                callbacks=callbacks,
            )

            # 7. 更新状态（添加工具结果）
            state = state.with_tool_results(tool_messages, pending)

            # 8. 如果需要用户输入，停止执行
            if state.needs_user_input:
                break

        # 检查是否达到最大迭代
        if state.has_reached_max_iterations(self._config.max_iterations):
            logger.warning(
                f"达到最大迭代次数: {state.iteration}/{self._config.max_iterations}"
            )

        # 构建结果
        result = AgentResult(
            task_id=task.task_id,
            conversation_id=task.conversation_id,
            messages=list(state.messages),
            needs_user_input=state.needs_user_input,
            iteration_count=state.iteration,
            state=state.to_dict(),
        )

        logger.info(
            f"AgentExecutor执行完成 | "
            f"task_id: {task.task_id}, "
            f"iterations: {result.iteration_count}, "
            f"needs_input: {result.needs_user_input}"
        )

        return result

    async def _check_cancellation(
            self,
            task_id: str,
            callbacks: "ExecutionCallbacks | None"
    ) -> bool:
        """检查任务是否被取消

        Args:
            task_id: 任务ID
            callbacks: 回调接口

        Returns:
            是否已取消
        """
        if callbacks:
            return await callbacks.on_check_cancellation(task_id)
        return False

    async def _think(
            self,
            task_id: str,
            conversation_id: str,
            messages: list[ChatMessage],
            iteration: int,
            services: "ExecutionServices",
            callbacks: "ExecutionCallbacks | None" = None,
    ):
        """调用LLM

        Args:
            task_id: 任务ID
            conversation_id: 会话UID
            messages: 消息列表
            iteration: 当前迭代次数
            services: 执行服务
            callbacks: 回调接口

        Returns:
            LLM响应
        """
        # 发送LLM开始事件
        await self._emit(callbacks, CallbackEvent.LLM_START, task_id)

        logger.info(
            f"LLM调用 | conversation: {conversation_id}, "
            f"iteration: {iteration}/{self._config.max_iterations}"
        )

        # === 按需压缩：只在 token 使用率超过阈值时触发 ===
        messages = await self._compress_if_needed(
            messages=messages,
            conversation_id=conversation_id,
            services=services,
            callbacks=callbacks,
        )

        # 构建系统消息（使用多内容块，支持多级缓存）
        system_message = services.prompt_builder.build_system_message_from_cache(
            services.prompt_cache,
            iteration
        )

        # 准备请求
        llm_messages = [system_message] + messages
        request = LLMRequest(
            model=self._config.llm_config.model,
            messages=llm_messages,
            tools=services.tool_registry.get_tool_schemas() if services.tool_registry else None,
            temperature=self._config.llm_config.temperature,
        )

        # 调用LLM
        response = await services.llm_client.chat(request)

        # 记录token消耗
        if response.usage:
            await self._emit(
                callbacks,
                CallbackEvent.USAGE_RECORD,
                conversation_id=conversation_id,
                model=self._config.llm_config.model,
                usage=response.usage,
                task_id=task_id,
                iteration=iteration,
            )

        logger.info(
            f"LLM调用完成 | has_tool_calls: {response.has_tool_calls()}, "
            f"content_length: {len(response.content) if response.content else 0}"
        )

        return response

    async def _compress_if_needed(
            self,
            messages: list[ChatMessage],
            conversation_id: str,
            services: "ExecutionServices",
            callbacks: "ExecutionCallbacks | None" = None,
    ) -> list[ChatMessage]:
        """按需压缩上下文

        只在 token 使用率超过阈值时触发压缩，避免不必要的 LLM 调用。

        Args:
            messages: 消息列表
            conversation_id: 会话UID
            services: 执行服务
            callbacks: 回调接口

        Returns:
            压缩后的消息列表（如果未压缩则返回原列表）
        """
        if not services.context_service:
            return messages

        # 估算当前 token 使用量
        current_tokens = sum(count_message_tokens(msg.content) for msg in messages)
        max_tokens = self._config.context.max_hot_tokens  # 默认 40000

        # 只在超过阈值时压缩（默认 80%）
        compression_threshold = 0.8
        if current_tokens <= max_tokens * compression_threshold:
            logger.debug(
                f"上下文未超阈值，跳过压缩 | "
                f"current: {current_tokens}, threshold: {int(max_tokens * compression_threshold)}"
            )
            return messages

        logger.info(
            f"上下文超过阈值，触发压缩 | "
            f"current: {current_tokens}, threshold: {int(max_tokens * compression_threshold)}"
        )

        # 执行压缩
        current_query = messages[-1].content if messages else ""
        compression_result = await services.context_service.compress_if_needed(
            messages=messages,
            current_query=current_query,
        )

        # 处理上下文耗尽的情况
        if compression_result.context_exhausted:
            # ToDo 无法压缩的时候需要处理，触发全文摘要
            logger.warning(f"上下文已满，无法继续压缩 | conversation: {conversation_id}")
            # 这里不抛异常，让调用方处理
            # 可以通过 compression_result.context_exhausted 标志判断

        # 如果执行了压缩，持久化结果
        if (compression_result.original_count != compression_result.compressed_count
                and compression_result.compression_summary
                and callbacks):
            # 通过回调持久化压缩结果
            try:
                from src.conversation.application.conversation_service import convo_service
                await convo_service.persist_compression(
                    conversation_id,
                    compression_result.compression_summary,
                    [],  # compressed_ids 在新架构中不再需要
                )
                logger.info(
                    f"压缩结果已持久化 | "
                    f"original: {compression_result.original_count}, "
                    f"compressed: {compression_result.compressed_count}"
                )
            except Exception as e:
                logger.warning(f"压缩结果持久化失败: {e}")

        return compression_result.compressed_messages

    async def _act(
            self,
            task_id: str,
            conversation_id: str,
            tool_calls: list,
            services: "ExecutionServices",
            callbacks: "ExecutionCallbacks | None" = None,
    ) -> tuple[list[ChatMessage], ToolPendingUserInput | None]:
        """执行工具调用

        Args:
            task_id: 任务ID
            conversation_id: 会话UID
            tool_calls: 工具调用列表
            services: 执行服务
            callbacks: 回调接口

        Returns:
            (工具消息列表, 待处理的用户输入)
        """
        import asyncio

        if not tool_calls:
            return [], None

        logger.info(f"执行工具调用 | count: {len(tool_calls)}")

        async def execute_single(tc) -> tuple[ChatMessage, ToolPendingUserInput | None]:
            tool_name = tc.name
            tool_args = tc.arguments or {}
            tool_call_id = tc.id
            pending = None

            # 发送工具开始事件
            await self._emit(callbacks, CallbackEvent.TOOL_START, task_id, tool_name, tool_call_id, tool_args)

            logger.info(f"执行工具: {tool_name} | call_id: {tool_call_id}")
            browser_frame = None
            try:
                tool = services.tool_registry.get(tool_name)
                if not tool:
                    raise ValueError(f"工具不存在: {tool_name}")

                # 注入上下文参数：工具可以选择性地使用这些参数
                result = await tool.execute(
                    _tool_call_id=tool_call_id,
                    _task_id=task_id,
                    _conversation_id=conversation_id,
                    **tool_args
                )
                # 提取输出和元数据
                output = result.output or ""
                browser_frame = result.browser_frame
                if result.pending_user_input:
                    pending = ToolPendingUserInput(
                        tool_call_id=result.pending_user_input.tool_call_id,
                        question=result.pending_user_input.question,
                        tool_name=tool_name,
                        timeout=result.pending_user_input.timeout,
                    )

                    # 立即发送用户输入请求事件
                    await self._emit(
                        callbacks,
                        CallbackEvent.USER_INPUT_REQUESTED,
                        task_id=task_id,
                        conversation_id=conversation_id,
                        question=pending.question,
                        tool_call_id=pending.tool_call_id,
                        timeout=pending.timeout,
                    )
                    logger.info(f"已发送用户输入请求事件 | tool: {tool_name}, question: {pending.question[:50]}...")

                # 工具结果压缩：使用工具特定配置
                from src.agent_core.context.types import get_tool_compression_config
                compression_config = get_tool_compression_config(tool_name)
                threshold = compression_config["threshold"]

                is_compressed = False
                # ToDo 先不对工具结果压缩
                # if (
                #         not result.skip_compression
                #         and not result.ref_id
                #         and len(output) > threshold
                #         and services.context_service
                # ):
                #     ref = await services.context_service.store_tool_result(
                #         conversation_id, tool_call_id, output, source_tool=tool_name
                #     )
                #     output = ref.summary
                #     is_compressed = True
                #     logger.info(
                #         f"工具结果已压缩: {tool_name} | "
                #         f"阈值: {threshold}, "
                #         f"原长度: {len(result.output or '')} -> 摘要长度: {len(output)}"
                #     )
                #
                # logger.info(f"工具执行成功: {tool_name} | output_length: {len(output)}")

            except Exception as e:
                logger.error(f"工具执行失败: {tool_name} | error: {e}", exc_info=True)
                output = f"工具调用失败: {e}"
                is_compressed = False

            # 发送工具结束事件
            await self._emit(callbacks, CallbackEvent.TOOL_END, task_id, tool_name, tool_call_id, tool_args, output, browser_frame)

            # 构建tool消息，如果是压缩后的结果则标记为 TOOL_SUMMARY
            content_type = ContentType.TOOL_SUMMARY if is_compressed else ContentType.ORIGINAL
            tool_msg = ChatMessage.tool(
                content=output,
                tool_call_id=tool_call_id,
                content_type=content_type
            )

            # 持久化tool消息
            await self._persist_message(callbacks, conversation_id, tool_msg, task_id=task_id)

            return tool_msg, pending

        # 检查是否所有工具都允许并发执行
        allow_concurrent = all(services.tool_registry.get(tc.name).allow_concurrent for tc in tool_calls if services.tool_registry.get(tc.name))
        if allow_concurrent:
            # 并发执行
            logger.info(f"并发执行 {len(tool_calls)} 个工具")
            results = await asyncio.gather(*[execute_single(tc) for tc in tool_calls])
        else:
            # 顺序执行
            logger.info(f"顺序执行 {len(tool_calls)} 个工具")
            results = []
            for tc in tool_calls:
                result = await execute_single(tc)
                results.append(result)

        tool_messages = [r[0] for r in results]
        pending = next((r[1] for r in results if r[1]), None)

        return tool_messages, pending
