"""聊天编排器 - 完整的任务生命周期管理

真正的编排器：封装所有复杂逻辑，对外提供简单接口。
Orchestrator 是 Conversation 领域的一部分，负责编排 Agent 执行。
"""

import asyncio

from src._interfaces.api.schemas.request import ChatRequest
from src._shared.utils.logger import get_logger
from src.agent_core.context import (
    ResourceContextBuilder,
    ResourceContextConfig,
)
from src.conversation.application.message_builder import MessageBuilder
from src.conversation.domain import TaskStatus

logger = get_logger(__name__)


class ChatOrchestrator:
    """聊天编排器 - 完整的任务生命周期管理

    职责：
    1. 任务创建和状态管理
    2. 资源绑定
    3. 事件订阅和发送
    4. Agent创建和执行
    5. 消息持久化
    6. 错误处理

    特点：
    - 封装所有复杂逻辑
    - 对外提供简单接口
    - 一站式服务
    - 使用ResourceContextBuilder领域服务处理资源上下文
    """

    def __init__(self):
        """初始化聊天编排器 """
        # 初始化ResourceContextBuilder领域服务
        self._resource_context_builder = ResourceContextBuilder(
            config=ResourceContextConfig(
                split_threshold=1000,
                max_inline_size=5000,
                enable_warm_storage=True,
            )
        )

        logger.info("Orchestrator初始化完成（使用ResourceContextBuilder）")

    @property
    def _agent_factory(self):
        from src.agent_core.agent.application.factory import AgentFactory
        return AgentFactory()

    @property
    def _resource_service(self):
        from src.resource.application.resource_service import resource_service
        return resource_service

    @property
    def _memory_service(self):
        from src.agent_core.memory.application.memory_service import get_memory_service
        return get_memory_service()

    @property
    def _conversation_service(self):
        from src.conversation.application.conversation_service import convo_service
        return convo_service

    @property
    def _task_service(self):
        from src.conversation.application.task_service import task_application_service
        return task_application_service

    async def execute_chat_task(
            self,
            request: "ChatRequest",
            user_id: str = "1",
    ) -> str:
        """执行聊天任务 - 统一入口

        这是唯一需要调用的方法，封装了所有复杂逻辑。

        Args:
            request: 聊天请求
            user_id: 用户ID

        Returns:
            任务ID
        """
        logger.info(
            f"[编排器] 开始处理聊天请求 | "
            f"conversation_id: {request.conversation_id}, "
            f"agent_id: {request.agent_id}"
        )

        # 1. 绑定资源到会话
        if request.resource_ids:
            await self._bind_resources(request.conversation_id, request.resource_ids)

        # 2. 创建任务
        task_id = await self._create_task(request)

        # 3. 后台执行任务（封装所有复杂逻辑）
        asyncio.create_task(self._execute_task_internal(task_id, request, user_id))

        logger.info(f"[编排器] 任务已创建并开始执行 | task_id: {task_id}")

        return task_id

    async def resume_task(
            self,
            task_id: str,
            user_input: str,
            user_id: str = "1",
    ) -> None:
        """恢复等待用户输入的任务

        Args:
            task_id: 任务ID
            user_input: 用户输入
            user_id: 用户ID
        """
        logger.info(f"[编排器] 恢复任务 | task_id: {task_id}")

        try:
            # 1. 获取任务信息
            task = await self._task_service.get_task(task_id)
            if not task:
                raise ValueError(f"任务不存在: {task_id}")

            if task.status != TaskStatus.WAITING_USER:
                raise ValueError(f"任务状态不正确: {task.status}")

            conversation_id = task.conversation_id
            agent_id = task.extra.agent_id

            # 2. 获取pending_user_input信息（从paused_state中读取）
            paused_state = task.paused_state
            if not paused_state:
                raise ValueError("找不到paused_state信息")

            pending_data = paused_state.get("pending_user_input")
            if not pending_data:
                raise ValueError("找不到pending_user_input信息")

            tool_call_id = pending_data.get("context", {}).get("tool_call_id")
            if not tool_call_id:
                raise ValueError("找不到tool_call_id")

            # 3. 发送用户响应事件
            from src._infrastructure.event import EventType, TaskEvent, UserMessageData
            from src._infrastructure.event import event_bus

            await event_bus.emit(
                TaskEvent(
                    task_id=task_id,
                    conversation_id=conversation_id,
                    event_type=EventType.CONTENT_USER_MESSAGE,
                    data=UserMessageData(content=user_input),
                )
            )

            # 4. 更新任务状态为运行中
            await self._update_task_status(task_id, TaskStatus.RUNNING)

            # 5. 创建Agent
            agent = await self._agent_factory.create(
                agent_id=agent_id,
                user_id=user_id,
                conversation_id=conversation_id,
            )

            # 6. 获取会话历史
            messages = await self._get_conversation_history(conversation_id)

            # 7. 创建ToolMessage作为对ask_user的响应
            from src._shared.domain import ChatMessage

            tool_msg = ChatMessage.tool(content=user_input, tool_call_id=tool_call_id)
            await self._conversation_service.add_chat_message(conversation_id, tool_msg)
            messages.append(tool_msg)

            logger.info(f"[编排器] 用户输入已添加为ToolMessage | task_id: {task_id}")

            # 8. 准备任务（不需要resource_ids和scope，因为已经在历史中）
            task = self._prepare_agent_task(
                task_id=task_id,
                conversation_id=conversation_id,
                user_input="",  # 空字符串，因为我们已经添加了tool消息
                messages=messages,
                resource_ids=None,
                scope_data=None,
            )

            # 9. 继续执行Agent
            result = await agent.execute(task)

            logger.info(
                f"[编排器] Agent恢复执行完成 | "
                f"task_id: {task_id}, "
                f"iteration_count: {result.iteration_count}, "
                f"needs_user_input: {result.needs_user_input}"
            )

            # 10. 更新任务状态
            if result.needs_user_input:
                # 可能再次需要用户输入，保存新的pending_user_input
                if result.pending_input:
                    state = {
                        "context": None,
                        "conversation_id": conversation_id,
                    }
                    pending_input = {
                        "prompt": result.pending_input.prompt,
                        "context": result.pending_input.context,
                    }
                    await self._task_service.pause_for_user_input(
                        task_id, state, pending_input
                    )
                else:
                    await self._update_task_status(task_id, TaskStatus.WAITING_USER)

                # 等待用户输入时清理沙箱
                await self._cleanup_sandbox_if_bound(conversation_id)

                logger.info(f"[编排器] 任务再次等待用户输入 | task_id: {task_id}")
            else:
                # 任务完成前，收集并交付沙箱中的文件
                await self._deliver_sandbox_files(task_id, conversation_id)

                # 清理沙箱容器
                await self._cleanup_sandbox_if_bound(conversation_id)

                await self._update_task_status(task_id, TaskStatus.COMPLETED)
                logger.info(f"[编排器] 任务完成 | task_id: {task_id}")

        except Exception as e:
            logger.error(
                f"[编排器] 恢复任务失败 | task_id: {task_id}, error: {e}",
                exc_info=True,
            )
            # 确保在异常情况下也清理沙箱
            await self._cleanup_sandbox_if_bound(conversation_id)
            await self._handle_task_error(task_id, e)

    async def _bind_resources(
            self,
            conversation_id: str,
            resource_ids: list[str],
    ) -> None:
        """绑定资源到会话"""
        try:
            await self._conversation_service.bind_resources(
                conversation_id, resource_ids
            )
            logger.info(
                f"[编排器] 资源绑定成功 | "
                f"conversation_id: {conversation_id}, "
                f"resource_count: {len(resource_ids)}"
            )
        except Exception as e:
            logger.error(
                f"[编排器] 资源绑定失败 | error: {e}",
                exc_info=True,
            )
            # 资源绑定失败不影响任务执行，继续

    async def _create_task(self, request: "ChatRequest") -> str:
        """创建任务"""
        # 准备任务extra信息
        extra = {
            "agent_id": request.agent_id,
            "resource_ids": request.resource_ids or [],
        }
        if request.scope:
            extra["resource_scope"] = request.scope.model_dump(exclude_none=True)

        # 创建任务
        task_id = await self._task_service.create_task(
            request.conversation_id, extra=extra
        )

        logger.info(f"[编排器] 任务创建成功 | task_id: {task_id}")

        return task_id

    async def _execute_task_internal(
            self,
            task_id: str,
            request: "ChatRequest",
            user_id: str,
    ) -> None:
        """内部执行任务 - 封装所有复杂逻辑"""
        try:
            # 1. 立即发送用户消息事件（UI渲染依赖）
            from src._infrastructure.event import EventType, TaskEvent, UserMessageData
            from src._infrastructure.event import event_bus

            await event_bus.emit(
                TaskEvent(
                    task_id=task_id,
                    conversation_id=request.conversation_id,
                    event_type=EventType.CONTENT_USER_MESSAGE,
                    data=UserMessageData(content=request.message),
                )
            )

            # 2. 更新任务状态为运行中
            await self._update_task_status(task_id, TaskStatus.RUNNING)

            # 3. 创建Agent（提前创建以便使用context服务）
            agent = await self._agent_factory.create(
                agent_id=request.agent_id,
                user_id=user_id,
                conversation_id=request.conversation_id,
            )

            logger.info(
                f"[编排器] Agent创建成功 | "
                f"task_id: {task_id}, "
                f"agent_id: {request.agent_id}"
            )

            # 3. 获取会话历史消息
            messages = await self._get_conversation_history(request.conversation_id)

            # 4. 准备scope数据
            scope_data = None
            if request.scope:
                scope_data = request.scope.model_dump(exclude_none=True)

            # 6. 构建资源上下文 - 使用ResourceContextBuilder领域服务
            resource_context = ""
            if request.resource_ids and self._resource_service:
                # 获取资源对象
                resources = await self._resource_service.get_resources(
                    request.resource_ids
                )

                if resources:
                    # 使用领域服务构建资源上下文
                    resource_context_obj = await self._resource_context_builder.build(
                        resources=resources,
                        conversation_id=request.conversation_id,
                        task_id=task_id,
                        context_service=agent.context if agent.context else None,
                        document_extractor=self._create_document_extractor(),
                    )

                    # 格式化为字符串
                    resource_context = resource_context_obj.format()

                    # 记录统计信息
                    logger.info(
                        f"[编排器] 资源上下文构建完成 | "
                        f"task_id: {task_id}, "
                        f"total: {resource_context_obj.total_resources}, "
                        f"inline: {resource_context_obj.inline_count}, "
                        f"warm: {resource_context_obj.warm_count}, "
                        f"errors: {resource_context_obj.error_count}"
                    )

            # 7. 构建并持久化用户消息
            # 如果有资源上下文，将其添加到用户输入中
            user_input_with_resources = request.message
            if resource_context:
                user_input_with_resources = (
                    f"{request.message}\n\n## 📎 Attached Resources\n{resource_context}"
                )

            user_message = MessageBuilder.build_user_message(
                user_input=user_input_with_resources,
                attachment_ids=None,  # 资源内容已经注入，不需要再添加ID引用
                knowledge_scope=scope_data,
                conversation_id=request.conversation_id,
                task_id=task_id,
            )

            # 构建元数据（Task 4 - 部分实施）
            extra = {"task_id": task_id}
            if resource_context:  # 如果注入了资源
                extra["user_input_only"] = request.message  # 保留原始用户输入
                extra["has_resources"] = True  # 标记包含资源

            await self._conversation_service.add_chat_message(
                request.conversation_id,
                user_message,
                extra=extra,
            )
            logger.info(f"[编排器] 用户消息持久化成功 | task_id: {task_id}")

            # 8. 准备任务
            task = self._prepare_agent_task(
                task_id=task_id,
                conversation_id=request.conversation_id,
                user_input=request.message,
                messages=messages,
                resource_ids=request.resource_ids,
                scope_data=scope_data,
            )

            # 9. 执行Agent
            result = await agent.execute(task)

            logger.info(
                f"[编排器] Agent执行完成 | "
                f"task_id: {task_id}, "
                f"iteration_count: {result.iteration_count}, "
                f"needs_user_input: {result.needs_user_input}"
            )

            # 10. 更新任务状态
            if result.needs_user_input:
                # 保存pending_user_input信息并更新状态
                if result.pending_input:
                    state = {
                        "context": None,
                        "conversation_id": request.conversation_id,
                    }
                    pending_input = {
                        "prompt": result.pending_input.prompt,
                        "context": result.pending_input.context,
                    }
                    await self._task_service.pause_for_user_input(
                        task_id, state, pending_input
                    )
                else:
                    await self._update_task_status(task_id, TaskStatus.WAITING_USER)

                # 等待用户输入时也需要清理沙箱（工作区会被同步到 MinIO）
                await self._cleanup_sandbox_if_bound(request.conversation_id)

                logger.info(
                    f"[编排器] 任务等待用户输入 | "
                    f"task_id: {task_id}, "
                    f"prompt: {result.pending_input.prompt if result.pending_input else 'N/A'}"
                )
            else:
                # 任务完成前，收集并交付沙箱中的文件
                await self._deliver_sandbox_files(task_id, request.conversation_id)

                # 清理沙箱容器
                await self._cleanup_sandbox_if_bound(request.conversation_id)

                await self._update_task_status(task_id, TaskStatus.COMPLETED)
                logger.info(f"[编排器] 任务完成 | task_id: {task_id}")

                # 11. 异步提取记忆（Task 5 - 不阻塞响应）
                if self._memory_service:
                    asyncio.create_task(self._extract_memories(request.conversation_id))

        except Exception as e:
            logger.error(
                f"[编排器] 任务执行失败 | task_id: {task_id}, error: {e}",
                exc_info=True,
            )
            # 确保在异常情况下也清理沙箱
            await self._cleanup_sandbox_if_bound(request.conversation_id)
            await self._handle_task_error(task_id, e)

    async def _update_task_status(self, task_id: str, status: TaskStatus) -> None:
        """更新任务状态"""
        try:
            await self._task_service.update_status(task_id, status)
        except Exception as e:
            logger.error(
                f"[编排器] 更新任务状态失败 | "
                f"task_id: {task_id}, status: {status}, error: {e}",
                exc_info=True,
            )

    async def _get_conversation_history(self, conversation_id: str) -> list:
        """获取会话历史消息"""
        try:
            messages = await self._conversation_service.load_history(conversation_id)
            logger.info(
                f"[编排器] 获取历史消息成功 | "
                f"conversation_id: {conversation_id}, "
                f"message_count: {len(messages)}"
            )
            return messages
        except Exception as e:
            logger.error(
                f"[编排器] 获取历史消息失败 | error: {e}",
                exc_info=True,
            )
            return []

    def _prepare_agent_task(
            self,
            task_id: str,
            conversation_id: str,
            user_input: str,
            messages: list,
            resource_ids: list[str] | None = None,
            scope_data: dict | None = None,
    ):
        """准备Agent任务"""
        from src.agent_core.agent.domain.task import AgentTask

        # 如果user_input为空，说明消息已经在历史中（如恢复任务时）
        if user_input:
            # 构建用户消息（含附件、知识库范围）
            user_message = MessageBuilder.build_user_message(
                user_input=user_input,
                attachment_ids=resource_ids,
                knowledge_scope=scope_data,
                conversation_id=conversation_id,
                task_id=task_id,
            )
            # 组合消息历史
            all_messages = messages + [user_message]
        else:
            # 直接使用现有消息历史
            all_messages = messages

        # 创建任务
        task = AgentTask.create(
            task_id=task_id,
            conversation_id=conversation_id,
            messages=all_messages,
            user_input=user_input,
            resource_ids=resource_ids or [],
            scope=scope_data or {},
        )

        return task

    async def _handle_task_error(self, task_id: str, error: Exception) -> None:
        """处理任务错误"""
        try:
            await self._update_task_status(task_id, TaskStatus.FAILED)
            # TODO: 发送错误事件
            logger.error(
                f"[编排器] 任务标记为失败 | task_id: {task_id}",
                exc_info=True,
            )
        except Exception as e:
            logger.error(
                f"[编排器] 错误处理失败 | task_id: {task_id}, error: {e}",
                exc_info=True,
            )

    def _create_document_extractor(self):
        """创建文档提取器函数"""

        def extractor(resource) -> str:
            """从资源中提取文档文本"""
            # 优先使用已提取的文本
            if hasattr(resource, "extracted_text") and resource.extracted_text:
                return resource.extracted_text

            # 实时解析
            from src.knowledge.infrastructure.external.document_loader import (
                DocumentLoader,
            )

            data = self._resource_service.get_content_bytes(resource)
            return DocumentLoader.load_from_file_object(data, resource.filename)

        return extractor if self._resource_service else None

    async def _extract_memories(self, conversation_id: str) -> None:
        """从对话中提取记忆（Task 5）"""
        try:
            history = await self._conversation_service.load_history(conversation_id)
            messages = [{"role": m.role, "content": m.content} for m in history]
            await self._memory_service.retain(messages)
            logger.info(f"记忆提取成功 | conversation_id: {conversation_id}")
        except Exception as e:
            logger.warning(f"记忆提取失败: {e}")

    async def _cleanup_sandbox_if_bound(self, conversation_id: str) -> None:
        """任务结束时清理沙箱容器（如果有绑定的话）

        懒加载模式：只有在任务执行过程中使用了沙箱，才需要清理。

        Args:
            conversation_id: 会话ID
        """
        try:
            from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
            sandbox_service = await SandboxCompositionRoot.get_service()
            if sandbox_service is not None and sandbox_service.has_bound_container(conversation_id):
                await sandbox_service.unbind_container_from_session(conversation_id)
                logger.debug(f"[编排器] 沙箱容器已清理 | conversation_id: {conversation_id}")
        except Exception as e:
            # 沙箱清理失败不影响任务结果
            logger.warning(f"[编排器] 沙箱容器清理失败: {e}")

    async def _deliver_sandbox_files(self, task_id: str, conversation_id: str) -> None:
        """交付沙箱中生成的文件

        在任务完成时调用，收集沙箱工作区中的文件并发送交付事件。

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
        """
        logger.info(f"[编排器] 开始文件交付 | task_id: {task_id}, conversation_id: {conversation_id}")

        try:
            from src.sandbox.application.file_delivery_service import get_file_delivery_service

            delivery_service = await get_file_delivery_service()
            if delivery_service is None:
                logger.info(f"[编排器] 文件交付服务不可用，跳过文件交付 | task_id: {task_id}")
                return

            logger.info(f"[编排器] 文件交付服务已获取，开始收集文件 | task_id: {task_id}")

            files = await delivery_service.collect_and_deliver_files(
                task_id=task_id,
                conversation_id=conversation_id,
            )

            if files:
                logger.info(f"[编排器] 文件交付完成 | task_id: {task_id}, file_count: {len(files)}")
            else:
                logger.info(f"[编排器] 没有文件需要交付 | task_id: {task_id}")

        except Exception as e:
            # 文件交付失败不影响任务完成
            logger.warning(f"[编排器] 文件交付失败: {e}", exc_info=True)


# 全局单例
chat_orchestrator = ChatOrchestrator()
