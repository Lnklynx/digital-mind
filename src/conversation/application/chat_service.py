import asyncio

from src._interfaces.api.schemas.request import ChatRequest
from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger
from src.conversation.domain import TaskStatus
from src._infrastructure.event import EventType, TaskEvent, UserMessageData
from src._infrastructure.event import event_bus
from src.resource import Resource

logger = get_logger(__name__)


class ChatService:
    """聊天编排器"""

    # 资源内联阈值（字符数）
    INLINE_THRESHOLD = 5000

    def __init__(self):
        """初始化聊天编排器"""
        logger.info("Orchestrator初始化完成")

    @property
    def _resource_service(self):
        from src.resource.application.resource_service import resource_service
        return resource_service

    @property
    def _conversation_service(self):
        from src.conversation.application.conversation_service import convo_service
        return convo_service

    @property
    def _task_service(self):
        from src.conversation.application.task_service import task_application_service
        return task_application_service

    @property
    def _memory_service(self):
        from src.agent_core.memory.application.memory_service import get_memory_service
        return get_memory_service()

    async def chat(self, request: "ChatRequest") -> str:
        """执行聊天任务"""

        # 1. 绑定资源
        await self._bind_resources(request.conversation_id, request.resource_ids)

        # 2. 创建任务
        task_id = await self._task_service.create_task(request.conversation_id, extra={})

        # 3. 执行任务
        asyncio.create_task(self._execute_agent_core(
            task_id=task_id,
            conversation_id=request.conversation_id,
            agent_id=request.agent_id,
            user_input=request.user_input,
            resource_ids=request.resource_ids,
        ))
        return task_id

    async def resume_task(
            self,
            task_id: str,
            user_input: str,
            resource_ids: list[str] | None = None,
    ) -> None:
        """恢复等待用户输入的任务

        Args:
            task_id: 任务ID
            user_input: 用户输入
            resource_ids: 资源ID列表（可选，用户恢复时可能附带新资源）
        """
        # 1. 获取任务信息并验证
        task = await self._task_service.get_task(task_id)
        if not task:
            raise ValueError(f"任务不存在: {task_id}")
        if task.status != TaskStatus.WAITING_USER:
            raise ValueError(f"任务状态不正确: {task.status}")

        # 2. 执行核心逻辑
        await self._execute_agent_core(
            task_id=task_id,
            conversation_id=task.conversation_id,
            agent_id=task.extra.agent_id,
            user_input=user_input,
            resource_ids=resource_ids,
        )

    async def _execute_agent_core(
            self,
            task_id: str,
            conversation_id: str,
            agent_id: str,
            user_input: str,
            resource_ids: list[str] | None = None,
    ) -> None:
        """核心执行逻辑 - 统一新建和恢复任务的执行流程

        这是两个执行路径的共同逻辑：
        1. 新建任务执行（_execute_task_internal）
        2. 恢复任务执行（resume_task）

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
            agent_id: Agent ID
            user_input: 用户输入
            resource_ids: 资源ID列表（可选）
        """
        try:
            # 1. 发送用户消息事件
            await event_bus.emit(
                TaskEvent(
                    task_id=task_id,
                    conversation_id=conversation_id,
                    event_type=EventType.CONTENT_USER_MESSAGE,
                    data=UserMessageData(content=user_input),
                )
            )

            # 2. 持久化用户消息
            await self._persist_user_message(conversation_id, user_input, task_id)

            # 3. 更新任务状态为运行中
            await self._update_task_status(task_id, TaskStatus.RUNNING)

            # 4. 处理资源引用（如果有）
            if resource_ids:
                await self._prepare_resource_refs(
                    task_id=task_id,
                    conversation_id=conversation_id,
                    resource_ids=resource_ids,
                )

            # 5. 准备任务
            messages = await self._get_conversation_history(conversation_id)
            agent_task = self._prepare_agent_task(
                task_id=task_id,
                conversation_id=conversation_id,
                user_input=user_input,
                messages=messages,
            )

            # 6. 获取全局服务
            from src.agent_core.agent.domain.services import AgentServices
            services = AgentServices.from_globals()

            # 7. 创建并执行 Agent
            from src.agent_core.agent.application.factory import build_from_id
            agent = await build_from_id(agent_id)
            logger.info(f"[编排器] Agent创建成功 | agent_id: {agent_id}")

            result = await agent.run(agent_task, services)

            # 8. 处理执行结果
            await self._handle_agent_result(task_id, conversation_id, result)

            # 9. 如果任务完成，异步提取记忆（只提取当前任务的消息）
            if not result.needs_user_input:
                asyncio.create_task(self._extract_memories(task_id, conversation_id))

        except Exception as e:
            logger.error(
                f"[编排器] 任务执行失败 | task_id: {task_id}, error: {e}",
                exc_info=True,
            )
            await self._cleanup_sandbox_if_bound(conversation_id)
            await self._handle_task_error(task_id, e)

    async def _bind_resources(
            self, conversation_id: str, resource_ids: list[str]
    ) -> None:
        """绑定资源到会话"""
        try:
            if resource_ids:
                await self._conversation_service.bind_resources(
                    conversation_id, resource_ids
                )
            logger.info(
                f"[编排器] 资源绑定成功 | "
                f"conversation_id: {conversation_id}, "
                f"resource_count: {len(resource_ids)}"
            )
        except Exception as e:
            logger.error(f"[编排器] 资源绑定失败 | error: {e}", exc_info=True)

    async def _prepare_resource_refs(
            self,
            task_id: str,
            conversation_id: str,
            resource_ids: list[str] | None,
    ) -> None:
        """准备资源引用并存储到任务

        优化版本（方案 C）：
        - 删除 ResourceContextBuilder
        - 小文档内联，大文档只保存资源 ID
        - 不使用 Warm Context

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
            resource_ids: 资源ID列表
        """
        if not resource_ids:
            return

        # 获取资源对象
        resources = await self._resource_service.get_resources(resource_ids)
        if not resources:
            logger.warning(f"[编排器] 未找到资源 | resource_ids: {resource_ids}")
            return

        # 处理每个资源
        resource_refs = []
        for resource in resources:
            ref = await self._process_resource(resource)
            resource_refs.append(ref)

        # 存储到任务 extra
        await self._task_service.update_task_extra(
            task_id, {"resource_refs": resource_refs}
        )

        inline_count = sum(1 for ref in resource_refs if ref["is_inline"])
        logger.info(
            f"[编排器] 资源上下文构建完成 | "
            f"task_id: {task_id}, "
            f"resource_count: {len(resources)}, "
            f"inline_count: {inline_count}"
        )

    async def _process_resource(self, resource: "Resource") -> dict:
        """处理资源，返回资源引用字典

        根据资源类型和内容大小决定存储策略：
        - 图片：暂不支持
        - 小文档（≤5000字符）：内联
        - 大文档（>5000字符）：只保存资源 ID

        Args:
            resource: 资源对象

        Returns:
            资源引用字典
        """
        from src.resource.infrastructure.persistence.models import ResourceType

        # 1. 处理图片
        if resource.resource_type == ResourceType.IMAGE:
            return {
                "resource_id": resource.file_id,
                "filename": resource.filename,
                "is_inline": True,
                "content": None,
                "size": 0,
                "error": "暂不支持图片解析",
            }

        # 2. 处理文档
        if resource.resource_type == ResourceType.DOCUMENT:
            try:
                # 提取内容
                content = self._extract_content(resource)
                size = len(content)

                # 决定存储策略
                if size <= self.INLINE_THRESHOLD:
                    # 小文档：内联
                    return {
                        "resource_id": resource.file_id,
                        "filename": resource.filename,
                        "is_inline": True,
                        "content": content,
                        "size": size,
                    }
                else:
                    # 大文档：只保存资源 ID
                    return {
                        "resource_id": resource.file_id,
                        "filename": resource.filename,
                        "is_inline": False,
                        "content": None,
                        "size": size,
                    }

            except Exception as e:
                logger.warning(
                    f"文档处理失败 | filename: {resource.filename}, error: {e}"
                )
                return {
                    "resource_id": resource.file_id,
                    "filename": resource.filename,
                    "is_inline": True,
                    "content": None,
                    "size": 0,
                    "error": str(e),
                }

        # 3. 其他类型
        return {
            "resource_id": resource.file_id,
            "filename": resource.filename,
            "is_inline": True,
            "content": f"[附件: {resource.filename}] ({resource.content_type})",
            "size": 0,
        }

    def _extract_content(self, resource: "Resource") -> str:
        """提取资源内容

        优先使用已提取的文本，否则使用文档提取器实时解析。

        Args:
            resource: 资源对象

        Returns:
            文档内容

        Raises:
            ValueError: 无法提取文档内容
        """
        # 1. 优先使用已提取的文本
        if hasattr(resource, "extracted_text") and resource.extracted_text:
            return resource.extracted_text

        # 2. 使用文档提取器实时解析
        document_extractor = self._create_document_extractor()
        if document_extractor:
            return document_extractor(resource)

        # 3. 降级：抛出异常
        logger.warning(f"无法提取文档内容 | filename: {resource.filename}")
        raise ValueError(f"无法提取文档内容: {resource.filename}")

    async def _persist_user_message(
            self,
            conversation_id: str,
            user_input: str,
            task_id: str | None = None,
    ) -> None:
        """持久化用户消息（只保存纯文本）

        根据分级缓存策略：
        - 用户消息只保存纯文本内容
        - 资源引用、知识库范围等元数据存储在 task.extra
        - PromptBuilder 从 task.extra 动态构建上下文

        Args:
            conversation_id: 会话ID
            user_input: 用户输入的纯文本
            task_id: 关联的任务ID
        """
        user_message = ChatMessage.user(user_input)
        await self._conversation_service.add_chat_message(
            conversation_id,
            user_message,
            task_id=task_id,
        )
        logger.info(
            f"[编排器] 用户消息持久化成功 | "
            f"conversation_id: {conversation_id}, "
            f"length: {len(user_input)}"
        )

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
    ):
        """准备Agent任务

        根据分级缓存策略：
        - 消息历史只包含纯文本
        - 资源引用、知识库范围等元数据已存储在 task.extra
        - PromptBuilder 会从 task.extra 读取并动态构建任务上下文

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
            user_input: 用户输入（如果为空，说明消息已在历史中）
            messages: 消息历史

        Returns:
            AgentTask实例
        """
        from src.agent_core.agent.domain.task import AgentTask

        # 如果user_input为空，说明消息已经在历史中（如恢复任务时）
        if user_input:
            # 构建用户消息（只包含纯文本）
            user_message = ChatMessage.user(user_input)
            # 组合消息历史
            all_messages = messages + [user_message]
        else:
            # 直接使用现有消息历史
            all_messages = messages

        # 创建任务（不再传递 resource_ids 和 scope）
        task = AgentTask.create(
            task_id=task_id,
            conversation_id=conversation_id,
            messages=all_messages,
            user_input=user_input,
        )

        return task

    async def _handle_agent_result(
            self,
            task_id: str,
            conversation_id: str,
            result,
    ) -> None:
        """处理 Agent 执行结果

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
            result: Agent执行结果
        """
        if result.needs_user_input:
            # 只更新任务状态，事件已在 executor 中发送
            await self._update_task_status(task_id, TaskStatus.WAITING_USER)

            # 等待用户输入时清理沙箱
            await self._cleanup_sandbox_if_bound(conversation_id)

            logger.info(f"[编排器] 任务等待用户输入 | task_id: {task_id}")
        else:
            # 任务完成前，收集并交付沙箱中的文件
            await self._deliver_sandbox_files(task_id, conversation_id)

            # 清理沙箱容器
            await self._cleanup_sandbox_if_bound(conversation_id)

            await self._update_task_status(task_id, TaskStatus.COMPLETED)
            logger.info(f"[编排器] 任务完成 | task_id: {task_id}")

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

    async def _extract_memories(self, task_id: str, conversation_id: str) -> None:
        """从当前任务的对话中提取记忆

        只提取当前任务相关的消息，而不是整个会话历史。
        通过 task_id 精准筛选消息。
        """
        try:
            # 1. 获取当前任务的消息
            messages = await self._conversation_service.load_messages_by_task(task_id)

            if not messages:
                logger.info(f"当前任务无消息 | task_id: {task_id}")
                return

            # 2. 转换为记忆提取所需格式
            message_dicts = [{"role": m.role, "content": m.content} for m in messages]

            # 3. 提取记忆
            await self._memory_service.retain(message_dicts, conversation_id)
            logger.info(f"记忆提取成功 | task_id: {task_id}, message_count: {len(messages)}")

        except Exception as e:
            logger.warning(f"记忆提取失败: {e}")

    async def _cleanup_sandbox_if_bound(self, conversation_id: str) -> None:
        """任务结束时清理沙箱容器（如果有绑定的话）

        懒加载模式：只有在任务执行过程中使用了沙箱，才需要清理。

        Args:
            conversation_id: 会话ID
        """
        try:
            from src.sandbox.infrastructure.composition_root import (
                SandboxCompositionRoot,
            )

            sandbox_service = await SandboxCompositionRoot.get_service()
            if sandbox_service is not None and sandbox_service.has_bound_container(
                    conversation_id
            ):
                await sandbox_service.unbind_container_from_session(conversation_id)
                logger.debug(
                    f"[编排器] 沙箱容器已清理 | conversation_id: {conversation_id}"
                )
        except Exception as e:
            # 沙箱清理失败不影响任务结果
            logger.warning(f"[编排器] 沙箱容器清理失败: {e}")

    async def _deliver_sandbox_files(
            self, task_id: str, conversation_id: str
    ) -> None:
        """交付沙箱中生成的文件

        在任务完成时调用，收集沙箱工作区中的文件并发送交付事件。

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
        """
        logger.info(
            f"[编排器] 开始文件交付 | "
            f"task_id: {task_id}, conversation_id: {conversation_id}"
        )

        try:
            from src.sandbox.application.file_delivery_service import (
                get_file_delivery_service,
            )

            delivery_service = await get_file_delivery_service()
            if delivery_service is None:
                logger.info(
                    f"[编排器] 文件交付服务不可用，跳过文件交付 | task_id: {task_id}"
                )
                return

            logger.info(
                f"[编排器] 文件交付服务已获取，开始收集文件 | task_id: {task_id}"
            )

            files = await delivery_service.collect_and_deliver_files(
                task_id=task_id,
                conversation_id=conversation_id,
            )

            if files:
                logger.info(
                    f"[编排器] 文件交付完成 | "
                    f"task_id: {task_id}, file_count: {len(files)}"
                )
            else:
                logger.info(f"[编排器] 没有文件需要交付 | task_id: {task_id}")

        except Exception as e:
            # 文件交付失败不影响任务完成
            logger.warning(f"[编排器] 文件交付失败: {e}", exc_info=True)


# 全局单例
chat_service = ChatService()
