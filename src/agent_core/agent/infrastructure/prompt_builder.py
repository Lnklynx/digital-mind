"""全局 Prompt 构建器

无状态服务，数据由调用者传入，无反向查询。
"""
from dataclasses import dataclass
from datetime import datetime

from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger
from src.agent_core.memory import memory_service
from src.agent_core.memory.domain.memory import Memory

logger = get_logger(__name__)


@dataclass
class TaskPromptCache:
    """任务级别的 Prompt 缓存

    在任务执行开始时构建一次，后续迭代复用。
    将 N 次数据库查询 + N 次向量检索减少为各 1 次。

    分层架构：
    - Layer 1 (static_prompt): 纯静态，可利用 Prompt Caching
    - Layer 2 (runtime_context + task_context): 动态，每次构建
    - Layer 3 (memory_context): 动态，向量检索

    注意：附件信息已嵌入到用户消息中，不再通过 system prompt 传递。
    """
    task_id: str
    static_prompt: str
    runtime_context: str
    task_context: str | None
    memory_context: str | None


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
    ) -> str:
        """注入记忆上下文

        Args:
            query: 查询文本
            user_id: 用户ID

        Returns:
            记忆上下文文本
        """
        try:

            # ToDo 检索记忆的时候仅仅在任务开始时，根据用户输入时检索记忆是否合理，很多场景下可能无法检索到
            # 使用全局记忆服务
            memories = await memory_service.recall(
                query=query,
                user_id=user_id,
            )

            if not memories:
                return ""
            return self._format_memories(memories)

        except Exception as e:
            logger.error(f"记忆注入失败: {e}")
            return ""

    def _format_task_context_static(self, task_id: str) -> str:
        """格式化任务上下文（不含 iteration，用于缓存）

        附件信息已嵌入到用户消息中，此处只保留任务标识。

        Args:
            task_id: 任务ID

        Returns:
            格式化后的任务上下文文本
        """
        return f"## Current Task Context\n- Task ID: {task_id}"

    def _format_memories(self, memories: list[Memory]) -> str:
        """格式化记忆列表

        Args:
            memories: 记忆列表

        Returns:
            格式化后的记忆文本
        """
        lines = []
        for mem in memories:
            confidence = getattr(mem.confidence, "value", 0.0)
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
    ) -> TaskPromptCache:
        """构建任务级别的 Prompt 缓存（只调用一次）

        在任务执行开始时调用，将数据库查询和向量检索的结果缓存起来。

        分层架构：
        - Layer 1 (static_prompt): 纯静态，可利用 Prompt Caching
        - Layer 2 (runtime_context + task_context): 动态，每次构建
        - Layer 3 (memory_context): 动态，向量检索

        注意：附件信息已嵌入到用户消息中，不再通过 task_context 传递。

        Args:
            base_prompt: 基础系统提示词（纯静态，不含占位符）
            current_query: 当前查询（用于记忆检索）
            task_id: 任务ID
            user_id: 用户ID（用于记忆检索）
            enable_memory: 是否启用记忆注入

        Returns:
            TaskPromptCache 缓存对象
        """
        static_prompt = base_prompt
        runtime_context = self._build_runtime_context()

        task_context = self._format_task_context_static(task_id) if task_id else None

        memory_context = None
        if enable_memory and user_id:
            memory_context = await self._inject_memory(current_query, user_id)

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

    def build_system_message_from_cache(self, cache: TaskPromptCache, iteration: int) -> "ChatMessage":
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


# 全局单例
prompt_builder = PromptBuilder()
