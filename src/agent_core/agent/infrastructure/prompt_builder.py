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
class TaskPromptCache:
    """任务级别的 Prompt 缓存

    在任务执行开始时构建一次，后续迭代复用。
    将 N 次数据库查询 + N 次向量检索减少为各 1 次。

    分层架构：
    - Layer 1 (static_prompt): 纯静态，可利用 Prompt Caching
    - Layer 2 (runtime_context + task_context): 动态，每次构建
    - Layer 3 (memory_context): 动态，向量检索
    """
    task_id: str
    static_prompt: str  # 纯静态 base_prompt（不含动态参数）
    runtime_context: str  # 运行时上下文（date/time/tz/lang）
    task_context: str | None  # 资源引用等（不含 iteration）
    memory_context: str | None  # 检索到的记忆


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

    def _format_task_context_static(self, task_context: TaskContext) -> str:
        """格式化任务上下文（不含 iteration，用于缓存）

        Args:
            task_context: 任务上下文

        Returns:
            格式化后的任务上下文文本（不含 iteration）
        """
        parts = []

        parts.append("## Current Task Context")
        parts.append(f"- Task ID: {task_context.task_id}")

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

    def _format_memories(self, memories: list[Memory], confidence_threshold: float, ) -> str:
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

    def _build_runtime_context(self) -> str:
        """构建运行时上下文字符串

        优化：只保留日期，移除精确时间，提高缓存命中率

        Returns:
            格式化的运行时上下文（date/tz/lang）
        """
        now = datetime.now()
        return (
            f"# Runtime\n"
            f"{now.strftime('%Y-%m-%d')} ({now.strftime('%A')}) | "
            f"TZ: Asia/Shanghai | Lang: zh-CN"
        )

    def _inject_runtime_context(self, prompt: str) -> str:
        """注入运行时上下文参数（兼容旧接口）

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

    async def build_prompt_cache(
            self,
            base_prompt: str,
            current_query: str = "",
            task_id: str | None = None,
            user_id: str | None = None,
            enable_memory: bool = True,
            memory_config: "AgentMemoryConfig | None" = None,
    ) -> TaskPromptCache:
        """构建任务级别的 Prompt 缓存（只调用一次）

        在任务执行开始时调用，将数据库查询和向量检索的结果缓存起来。

        分层架构：
        - Layer 1 (static_prompt): 纯静态，可利用 Prompt Caching
        - Layer 2 (runtime_context + task_context): 动态，每次构建
        - Layer 3 (memory_context): 动态，向量检索

        Args:
            base_prompt: 基础系统提示词（纯静态，不含占位符）
            current_query: 当前查询（用于记忆检索）
            task_id: 任务ID
            user_id: 用户ID（用于记忆检索）
            enable_memory: 是否启用记忆
            memory_config: 记忆配置

        Returns:
            TaskPromptCache 缓存对象
        """
        # 1. 静态提示词（纯静态，可缓存）
        static_prompt = base_prompt

        # 2. 运行时上下文（动态）
        runtime_context = self._build_runtime_context()

        # 3. 构建任务上下文（不含 iteration）
        task_context = None
        if task_id:
            task_context = await self._build_task_context_static_from_service(task_id)

        # 4. 检索记忆
        memory_context = None
        if enable_memory and memory_config and user_id:
            memory_context = await self._inject_memory(
                current_query, user_id, memory_config
            )

        return TaskPromptCache(
            task_id=task_id or "",
            static_prompt=static_prompt,
            runtime_context=runtime_context,
            task_context=task_context,
            memory_context=memory_context,
        )

    def build_from_cache(self, cache: TaskPromptCache, iteration: int) -> str:
        """从缓存构建完整的系统 Prompt（每次迭代调用）

        ⚠️ 已废弃：建议使用 build_system_message_from_cache() 以支持多级缓存

        纯内存操作，不涉及数据库或向量检索。

        分层组装：
        - Layer 1: static_prompt（纯静态，可利用 Prompt Caching）
        - Layer 2: runtime_context + task_context（动态）
        - Layer 3: memory_context（动态）

        Args:
            cache: 任务级别的 Prompt 缓存
            iteration: 当前迭代次数

        Returns:
            完整的系统 Prompt
        """
        parts = [cache.static_prompt]

        # Layer 2: 运行时上下文
        parts.append(f"\n{cache.runtime_context}")

        # Layer 2: 任务上下文（不再添加 iteration，提高缓存命中率）
        if cache.task_context:
            parts.append(f"\n{cache.task_context}")

        # Layer 3: 记忆
        if cache.memory_context:
            parts.append(f"\n## Relevant Memories\n{cache.memory_context}")

        return "\n".join(parts)

    def build_system_message_from_cache(
        self,
        cache: TaskPromptCache,
        iteration: int
    ) -> "ChatMessage":
        """从缓存构建系统消息（多内容块，支持多级缓存）

        使用多内容块格式，构建两层结构：
        - Layer 1: 静态提示词（纯静态，适合长期缓存）
        - Layer 2: 任务上下文 + 记忆 + 运行时上下文（动态，适合短期缓存）

        注意：不在此处添加 cache_control 标记，由 LLM Provider 层根据模型特性自动处理

        Args:
            cache: 任务级别的 Prompt 缓存
            iteration: 当前迭代次数（暂未使用，保留接口兼容性）

        Returns:
            包含多个内容块的系统消息
        """
        from src._shared.domain import ChatMessage, TextContent

        content_blocks = []

        # Layer 1: 静态提示词（适合长期缓存）
        content_blocks.append(TextContent(
            text=cache.static_prompt
        ))

        # Layer 2: 任务上下文 + 记忆 + 运行时上下文（适合短期缓存）
        parts = []

        # 添加运行时上下文（只包含日期，同一天内不变）
        parts.append(cache.runtime_context)

        # 添加任务上下文
        if cache.task_context:
            parts.append(cache.task_context)

        # 添加记忆
        if cache.memory_context:
            parts.append(f"## Relevant Memories\n{cache.memory_context}")

        content_blocks.append(TextContent(
            text="\n".join(parts)
        ))

        return ChatMessage(
            role="system",
            content=content_blocks
        )

    async def _build_task_context_static_from_service(self, task_id: str) -> str:
        """从 TaskService 构建任务上下文（不含 iteration） """
        try:
            from src.conversation.application.task_service import (
                task_application_service,
            )

            task = await task_application_service.get_task(task_id)
            if not task or not task.extra:
                return ""

            task_context = TaskContext.from_task_extra(
                task_id=task_id,
                extra_dict=task.extra.to_dict(),
            )

            return self._format_task_context_static(task_context)

        except Exception as e:
            logger.error(f"构建任务上下文失败: {e}", exc_info=True)
            return ""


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
