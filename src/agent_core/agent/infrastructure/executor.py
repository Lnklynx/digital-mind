"""AgentExecutor领域服务

领域服务封装Agent的核心执行逻辑。
与Agent类的区别：AgentExecutor专注于纯执行逻辑，可独立测试。
"""
from typing import TYPE_CHECKING

from src._infrastructure.llm import LLMRequest
from src._shared.domain import ChatMessage
from src._shared.domain.messages import ContentType
from src._shared.kernel.context_var import user_info
from src._shared.tracing import traceable
from src._shared.utils.logger import get_logger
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
    from src.agent_core.agent.infrastructure.protocols import (
        ExecutionServices,
    )
    from src.agent_core.agent.infrastructure.prompt_builder import TaskPromptCache

logger = get_logger(__name__)


class AgentExecutor:

    def __init__(self, config: "AgentConfig"):
        """初始化执行器"""
        self._config = config

    @traceable(name="agent_execute", run_type="chain")
    async def execute(
            self,
            task: AgentTask,
            services: "ExecutionServices",
            callbacks: "ExecutionCallbacks | None" = None,
    ) -> AgentResult:
        """执行Agent任务"""

        logger.info(f"AgentExecutor开始执行任务: {task.task_id}")

        # 获取流式配置（task 字段优先级高于 Agent 配置）
        enable_streaming = task.enable_streaming or self._config.features.enable_streaming
        logger.info(f"流式配置 | task_id: {task.task_id}, task.enable_streaming: {task.enable_streaming}, enable_streaming: {enable_streaming}")

        # 构建 Prompt 缓存（局部变量，生命周期 = 本次执行）
        user_id = user_info.get().user_id
        current_query = task.messages[-1].content if task.messages else ""
        prompt_cache = await services.prompt_builder.build_prompt_cache(
            base_prompt=self._config.system_prompt,
            current_query=current_query,
            task_id=task.task_id,
            user_id=user_id,
            enable_memory=self._config.features.enable_memory,
        )
        logger.info(f"Prompt 缓存已构建 | task_id: {task.task_id}, enable_streaming: {enable_streaming}")

        # 初始化执行状态
        state = ExecutionState.initial(task.messages)

        # 主执行循环
        while not state.should_stop(self._config.max_iterations):
            # 检查任务是否被取消
            if await self._check_cancellation(task.task_id, services):
                logger.info(f"任务被取消 | task_id: {task.task_id}")
                break

            # 1. 调用LLM
            response = await self._think(
                task_id=task.task_id,
                conversation_id=task.conversation_id,
                messages=list(state.messages),
                iteration=state.iteration + 1,
                prompt_cache=prompt_cache,
                services=services,
                callbacks=callbacks,
                enable_streaming=enable_streaming,
            )

            # 2. 更新状态（添加LLM响应）
            state = state.with_llm_response(response)

            # 3. 持久化assistant消息
            assistant_msg = state.messages[-1]  # 最后一条是assistant消息
            reasoning_content = response.reasoning_content if response.reasoning_content else None
            await self._emit(
                callbacks, CallbackEvent.MESSAGE_PERSIST,
                task.conversation_id, assistant_msg, reasoning_content, task.task_id
            )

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
            logger.error(f"<UNK> | task_id: {task.task_id},"
                         f" 达到最大迭代次数: {state.iteration}/{self._config.max_iterations}"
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

    async def _think(
            self,
            task_id: str,
            conversation_id: str,
            messages: list[ChatMessage],
            iteration: int,
            prompt_cache: "TaskPromptCache",
            services: "ExecutionServices",
            callbacks: "ExecutionCallbacks | None" = None,
            enable_streaming: bool = False,
    ):
        """调用LLM

        Args:
            task_id: 任务ID
            conversation_id: 会话UID
            messages: 消息列表
            iteration: 当前迭代次数
            prompt_cache: Prompt 缓存
            services: 执行服务
            callbacks: 回调接口
            enable_streaming: 是否启用流式输出

        Returns:
            LLM响应
        """
        # 发送LLM开始事件
        await self._emit(callbacks, CallbackEvent.LLM_START, task_id)

        # 按需压缩上下文（基于上一次 LLM 调用的真实 prompt_tokens）
        messages = await self._compact_context_if_needed(
            messages=messages,
            task_id=task_id,
            conversation_id=conversation_id,
            services=services,
        )

        # 构建系统消息（使用多内容块，支持多级缓存）
        system_message = services.prompt_builder.build_system_message_from_cache(
            prompt_cache,
        )

        # 准备请求
        llm_messages = [system_message] + messages
        request = LLMRequest(
            model=self._config.llm_config.model,
            messages=llm_messages,
            tools=services.tool_registry.get_tool_schemas() if services.tool_registry else None,
            temperature=self._config.llm_config.temperature,
        )

        # 根据配置选择流式或非流式调用
        if enable_streaming:
            response = await services.llm_client.stream_chat(
                request,
                on_chunk=lambda chunk: self._emit_stream_chunk(
                    task_id, conversation_id, chunk, callbacks
                )
            )
        else:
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

    async def _emit_stream_chunk(
        self,
        task_id: str,
        conversation_id: str,
        chunk: dict,
        callbacks: "ExecutionCallbacks | None" = None,
    ):
        """发送流式 chunk 事件"""
        from src._infrastructure.event import StreamChunkData, EventType, TaskEvent, event_bus
        
        chunk_type = chunk.get("type", "text")
        content = chunk.get("content", "")

        if chunk_type == "text":
            await event_bus.emit(TaskEvent(
                task_id=task_id,
                conversation_id=conversation_id,
                event_type=EventType.CONTENT_STREAM_CHUNK,
                data=StreamChunkData(content=content, chunk_type="text")
            ))
        elif chunk_type == "reasoning":
            await event_bus.emit(TaskEvent(
                task_id=task_id,
                conversation_id=conversation_id,
                event_type=EventType.CONTENT_STREAM_CHUNK,
                data=StreamChunkData(content=content, chunk_type="reasoning")
            ))
        elif chunk_type == "tool_call_start":
            await event_bus.emit(TaskEvent(
                task_id=task_id,
                conversation_id=conversation_id,
                event_type=EventType.CONTENT_STREAM_TOOL_CALL,
                data=StreamChunkData(
                    chunk_type="tool_call_start",
                    tool_call_id=chunk.get("tool_call_id"),
                    tool_name=chunk.get("tool_name")
                )
            ))
        elif chunk_type == "tool_call_args":
            await event_bus.emit(TaskEvent(
                task_id=task_id,
                conversation_id=conversation_id,
                event_type=EventType.CONTENT_STREAM_TOOL_CALL,
                data=StreamChunkData(
                    chunk_type="tool_call_args",
                    tool_call_id=chunk.get("tool_call_id"),
                    content=chunk.get("arguments", "")
                )
            ))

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
            generated_images = []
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
                generated_images = getattr(result, "images", None) or []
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
                # from src.agent_core.context.types import get_tool_compression_config
                # compression_config = get_tool_compression_config(tool_name)
                # threshold = compression_config["threshold"]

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
            await self._emit(callbacks, CallbackEvent.TOOL_END, task_id, tool_name, tool_call_id, tool_args, output, browser_frame, generated_images)

            # 构建tool消息，如果是压缩后的结果则标记为 TOOL_SUMMARY
            content_type = ContentType.TOOL_SUMMARY if is_compressed else ContentType.ORIGINAL
            tool_msg = ChatMessage.tool(
                content=output,
                tool_call_id=tool_call_id,
                content_type=content_type
            )

            # 持久化tool消息
            await self._emit(callbacks, CallbackEvent.MESSAGE_PERSIST, conversation_id, tool_msg, None, task_id)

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

    # ==================== 辅助方法 ====================

    async def _emit(self, callbacks: "ExecutionCallbacks | None", event: CallbackEvent, *args, **kwargs):
        """统一的事件分发方法

        Args:
            callbacks: 回调接口
            event: 回调事件枚举
            *args, **kwargs: 事件参数
        """
        if callbacks:
            method = getattr(callbacks, f"on_{event.value}", None)
            if method:
                await method(*args, **kwargs)

    async def _check_cancellation(self, task_id: str, services: "ExecutionServices") -> bool:
        """检查任务是否被取消

        Args:
            task_id: 任务ID
            services: 执行服务

        Returns:
            是否已取消
        """
        from src.conversation.domain import TaskStatus

        try:
            task = await services.task_service.get_task(task_id)
            return task.status == TaskStatus.CANCELLED if task else False
        except Exception as e:
            logger.error(f"检查取消状态失败 | error: {e}", exc_info=True)
            return False

    async def _compact_context_if_needed(
            self,
            messages: list[ChatMessage],
            task_id: str,
            conversation_id: str,
            services: "ExecutionServices",
    ) -> list[ChatMessage]:
        """按需压缩历史上下文

        基于上一次 LLM 调用的真实 prompt_tokens 判断是否需要压缩。
        对历史消息（非当前任务）整体摘要，当前任务的消息全部保留。
        """
        if not self._config.features.enable_context_compression:
            return messages

        # 查询上一次 LLM 调用的真实 prompt_tokens
        from src.usage.infrastructure.persistence.usage_repo import usage_repo
        last_prompt_tokens = await usage_repo.get_last_prompt_tokens(conversation_id)

        if not last_prompt_tokens:
            return messages

        threshold = int(self._config.context.max_hot_tokens * 0.8)
        if last_prompt_tokens <= threshold:
            return messages

        # 超过阈值，执行压缩
        logger.info(
            f"上下文超阈值，开始压缩 | "
            f"last_prompt_tokens: {last_prompt_tokens}, threshold: {threshold}"
        )

        from src.agent_core.context.types import ContextConfig
        context_config = ContextConfig(
            model=self._config.context.model,
            max_hot_tokens=self._config.context.max_hot_tokens,
            split_threshold=self._config.context.split_threshold,
            session_ttl_seconds=self._config.context.session_ttl_seconds,
            compression_enabled=True,
        )

        result = await services.context_service.summarize(
            messages=messages,
            current_task_id=task_id,
            config=context_config,
        )

        if result.context_exhausted:
            logger.warning(f"上下文已满，当前任务消息过大 | conversation: {conversation_id}")

        if result.summarized and result.summary:
            archived_ids = result.archived_message_ids or []
            logger.info(
                f"上下文压缩完成 | conversation: {conversation_id}, "
                f"archived_count: {len(archived_ids)}"
            )
            try:
                # ToDo 摘要消息作为什么类型消息比较合适
                from src.conversation.application.conversation_service import convo_service
                await convo_service.persist_compression(
                    conversation_id,
                    result.summary,
                    archived_ids,
                )
            except Exception as e:
                logger.warning(f"摘要结果持久化失败: {e}")

        return result.messages
