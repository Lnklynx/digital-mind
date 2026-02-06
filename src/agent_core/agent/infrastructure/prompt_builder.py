"""全局 Prompt 构建器

无状态服务，数据由调用者传入，无反向查询。
"""
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger
from src.agent_core.memory.domain.memory import Memory

if TYPE_CHECKING:
    from src.agent_core.agent.config.schema import AgentMemoryConfig

logger = get_logger(__name__)


@dataclass
class ResourceRef:
    """资源引用信息"""
    resource_id: str
    filename: str
    is_inline: bool
    content: str | None = None
    size: int = 0
    error: str | None = None


@dataclass
class TaskContext:
    """任务上下文（由调用者传入）

    封装任务执行所需的上下文信息，避免 PromptBuilder 反向查询 TaskService。
    """
    task_id: str
    resource_refs: list[ResourceRef] | None = None

    @classmethod
    def from_task_extra(cls, task_id: str, extra_dict: dict) -> "TaskContext":
        """从任务 extra 字典创建 TaskContext"""
        resource_refs_data = extra_dict.get("resource_refs", [])
        resource_refs = [
            ResourceRef(
                resource_id=ref.get("resource_id", ""),
                filename=ref.get("filename", "unknown"),
                is_inline=ref.get("is_inline", False),
                content=ref.get("content"),
                size=ref.get("size", 0),
                error=ref.get("error"),
            )
            for ref in resource_refs_data
        ] if resource_refs_data else None

        return cls(task_id=task_id, resource_refs=resource_refs)


class PromptBuilder:
    """全局 Prompt 构建器（无状态）

    职责：
    1. 构建系统 Prompt
    2. 格式化任务上下文（数据传入）
    3. 格式化记忆（数据传入）
    4. 注入运行时上下文（日期、时间等）
    """

    def build_system_prompt(
        self,
        base_prompt: str,
        task_context: TaskContext | None = None,
        memories: list[Memory] | None = None,
        iteration: int = 0,
        confidence_threshold: float = 0.5,
    ) -> str:
        """构建完整的系统 Prompt（新接口，数据传入）

        Args:
            base_prompt: 基础系统提示词
            task_context: 任务上下文（由调用者传入）
            memories: 记忆列表（由调用者传入）
            iteration: 当前迭代次数
            confidence_threshold: 记忆置信度阈值

        Returns:
            完整的系统 Prompt
        """
        parts = [self._inject_runtime_context(base_prompt)]

        if task_context:
            task_ctx_str = self._format_task_context(task_context, iteration)
            if task_ctx_str:
                parts.append(task_ctx_str)

        if memories:
            memory_str = self._format_memories(memories, confidence_threshold)
            if memory_str:
                parts.append(f"## Relevant Memories\n{memory_str}")

        return "\n\n".join(parts)

    async def build_system_prompt_async(
        self,
        base_prompt: str,
        current_query: str = "",
        iteration: int = 0,
        user_id: str | None = None,
        task_id: str | None = None,
        conversation_id: str | None = None,
        enable_memory: bool = True,
        memory_config: "AgentMemoryConfig | None" = None,
    ) -> str:
        """构建完整的系统 Prompt（兼容旧接口，会反向查询）

        这是一个临时兼容方法，用于支持 AgentExecutor 的现有代码。
        新代码应该使用 build_system_prompt() 方法。

        Args:
            base_prompt: 基础系统提示词
            current_query: 当前查询
            iteration: 当前迭代次数
            user_id: 用户ID（用于记忆检索）
            task_id: 任务ID（用于构建任务上下文）
            conversation_id: 会话ID（预留参数）
            enable_memory: 是否启用记忆
            memory_config: 记忆配置

        Returns:
            完整的系统 Prompt
        """
        # 1. 注入动态参数（日期、时间等）
        system_prompt = self._inject_runtime_context(base_prompt)
        parts = [system_prompt]

        # 2. 注入任务上下文（包含资源引用）
        if task_id:
            task_context = await self._build_task_context_from_service(
                task_id, iteration
            )
            if task_context:
                parts.append(f"\n{task_context}")

        # 3. 注入记忆（如果启用，使用全局记忆服务）
        if enable_memory and memory_config and user_id:
            memory_context = await self._inject_memory(
                current_query, user_id, memory_config
            )
            if memory_context:
                parts.append(f"\n## Relevant Memories\n{memory_context}")

        return "\n".join(parts)

    async def _build_task_context_from_service(
        self, task_id: str, iteration: int
    ) -> str:
        """从 TaskService 构建任务上下文（兼容旧代码）

        Args:
            task_id: 任务ID
            iteration: 当前迭代次数

        Returns:
            任务上下文文本
        """
        try:
            # 动态导入，避免循环依赖
            from src.conversation.application.task_service import (
                task_application_service,
            )

            task = await task_application_service.get_task(task_id)
            if not task or not task.extra:
                return ""

            # 创建 TaskContext
            task_context = TaskContext.from_task_extra(
                task_id=task_id,
                extra_dict=task.extra.to_dict(),
            )

            return self._format_task_context(task_context, iteration)

        except Exception as e:
            logger.error(f"构建任务上下文失败: {e}", exc_info=True)
            return ""

    async def _inject_memory(
        self,
        query: str,
        user_id: str,
        memory_config: "AgentMemoryConfig",
    ) -> str:
        """注入记忆上下文（兼容旧代码）

        Args:
            query: 查询文本
            user_id: 用户ID
            memory_config: 记忆配置

        Returns:
            记忆上下文文本
        """
        try:
            # 使用全局记忆服务
            from src.agent_core.memory.application.memory_service import (
                get_memory_service,
            )

            memory_service = get_memory_service()

            # 使用配置中的 top_k
            top_k = memory_config.top_k if memory_config else 5

            memories = await memory_service.recall(
                query=query,
                user_id=user_id,
                top_k=top_k,
            )

            if not memories:
                return ""

            # 使用配置中的置信度阈值过滤
            confidence_threshold = (
                memory_config.confidence_threshold if memory_config else 0.5
            )

            return self._format_memories(memories, confidence_threshold)

        except Exception as e:
            logger.error(f"记忆注入失败: {e}")
            return ""

    def _format_task_context(self, task_context: TaskContext, iteration: int) -> str:
        """格式化任务上下文

        Args:
            task_context: 任务上下文
            iteration: 当前迭代次数

        Returns:
            格式化后的任务上下文文本
        """
        parts = []

        parts.append("## Current Task Context")
        parts.append(f"- Task ID: {task_context.task_id}")
        parts.append(f"- Iteration: {iteration}")

        if task_context.resource_refs:
            parts.append("\n## Attached Resources")
            parts.append("The following resources are available for this task:")

            for idx, ref in enumerate(task_context.resource_refs, 1):
                if ref.is_inline:
                    if ref.content:
                        parts.append(f"\n### {idx}. {ref.filename}")
                        parts.append(f"```\n{ref.content}\n```")
                    else:
                        error = ref.error or "内容为空"
                        parts.append(f"\n### {idx}. {ref.filename}")
                        parts.append(f"**Error**: {error}")
                else:
                    parts.append(
                        f"\n### {idx}. {ref.filename} ({ref.size:,} characters)"
                    )
                    parts.append(
                        f"**Note**: Use `read_resource(resource_id='{ref.resource_id}')` "
                        "to access content"
                    )

        return "\n".join(parts)

    def _format_memories(
        self,
        memories: list[Memory],
        confidence_threshold: float,
    ) -> str:
        """格式化记忆列表

        Args:
            memories: 记忆列表
            confidence_threshold: 置信度阈值

        Returns:
            格式化后的记忆文本
        """
        lines = []
        for mem in memories:
            confidence = getattr(mem.confidence, "value", 0.0)
            if confidence >= confidence_threshold:
                lines.append(f"- {mem.content} (confidence: {confidence:.2f})")

        return "\n".join(lines)

    def _inject_runtime_context(self, prompt: str) -> str:
        """注入运行时上下文参数（日期、时间、时区等）

        Args:
            prompt: 原始系统提示词

        Returns:
            注入参数后的系统提示词
        """
        now = datetime.now()

        try:
            return prompt.format(
                date=now.strftime("%Y-%m-%d"),
                time=now.strftime("%H:%M"),
                weekday=now.strftime("%A"),
                timezone="Asia/Shanghai",
                language="zh-CN",
                region="CN",
            )
        except KeyError:
            return prompt


# 全局单例
_prompt_builder: PromptBuilder | None = None


def get_prompt_builder() -> PromptBuilder:
    """获取全局 PromptBuilder 单例

    Returns:
        PromptBuilder 实例
    """
    global _prompt_builder
    if _prompt_builder is None:
        _prompt_builder = PromptBuilder()
    return _prompt_builder
