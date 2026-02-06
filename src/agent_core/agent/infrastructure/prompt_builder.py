"""Prompt构建器 - 简化版

移除了中间件系统，直接构建系统Prompt。
记忆服务使用全局单例，Agent 通过配置控制记忆使用策略。
"""
from datetime import datetime

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class PromptBuilder:
    """Prompt构建器 - 直接构建，无中间件

    职责：
    1. 构建系统Prompt
    2. 注入记忆（如果启用，使用全局记忆服务）
    3. 注入迭代提醒（如果需要）

    记忆服务设计：
    - 记忆是用户级别的数据，使用全局单例服务
    - Agent 通过 memory_config 配置如何使用记忆（top_k、权重等）
    """

    def __init__(
            self,
            system_prompt: str,
            enable_memory: bool = True,
            memory_config: "AgentMemoryConfig | None" = None,
    ):
        """初始化Prompt构建器

        Args:
            system_prompt: 基础系统提示词
            memory_config: 记忆配置（控制检索策略）
            enable_memory: 是否启用记忆功能
        """
        self._system_prompt = system_prompt
        self._memory_config = memory_config
        self._enable_memory = enable_memory

    async def build_system_prompt(
            self,
            current_query: str,
            iteration: int = 0,
            user_id: str | None = None,
            task_id: str | None = None,
            conversation_id: str | None = None,
    ) -> str:
        """构建完整的系统Prompt

        Args:
            current_query: 当前查询
            iteration: 当前迭代次数
            user_id: 用户ID（用于记忆检索）
            task_id: 任务ID（用于构建任务上下文）
            conversation_id: 会话ID（预留参数）

        Returns:
            完整的系统Prompt
        """
        # 1. 注入动态参数（日期、时间等）
        system_prompt = self._inject_runtime_context(self._system_prompt)
        parts = [system_prompt]

        # 2. 注入任务上下文（包含资源引用）
        if task_id:
            task_context = await self._build_task_context(task_id, iteration)
            if task_context:
                parts.append(f"\n{task_context}")

        # 3. 注入记忆（如果启用，使用全局记忆服务）
        if self._enable_memory and self._memory_config and user_id:
            memory_context = await self._inject_memory(current_query, user_id)
            if memory_context:
                parts.append(f"\n## Relevant Memories\n{memory_context}")

        return "\n".join(parts)

    async def _build_task_context(self, task_id: str, iteration: int) -> str:
        """构建任务上下文

        从任务中读取资源引用信息，动态构建任务上下文

        Args:
            task_id: 任务ID
            iteration: 当前迭代次数

        Returns:
            任务上下文文本
        """
        try:
            # 动态导入，避免循环依赖
            from src.conversation.application.task_service import task_application_service

            task = await task_application_service.get_task(task_id)
            if not task or not task.extra:
                return ""

            parts = []

            # 任务元信息
            parts.append("## Current Task Context")
            parts.append(f"- Task ID: {task_id}")
            parts.append(f"- Iteration: {iteration}")

            # 从任务中读取资源引用
            resource_refs = task.extra.to_dict().get("resource_refs")

            if resource_refs:
                parts.append("\n## Attached Resources")
                parts.append("The following resources are available for this task:")

                for idx, ref in enumerate(resource_refs, 1):
                    filename = ref.get("filename", "unknown")
                    is_inline = ref.get("is_inline", False)

                    if is_inline:
                        # 小文档：直接展示内容
                        content = ref.get("content", "")
                        if content:
                            parts.append(f"\n### {idx}. {filename}")
                            parts.append(f"```\n{content}\n```")
                        else:
                            # 处理失败的资源
                            error = ref.get("error", "内容为空")
                            parts.append(f"\n### {idx}. {filename}")
                            parts.append(f"**Error**: {error}")
                    else:
                        # 大文档：提示使用工具读取
                        resource_id = ref.get("resource_id")
                        size = ref.get("size", 0)
                        parts.append(f"\n### {idx}. {filename} ({size:,} characters)")
                        parts.append(
                            f"**Note**: Use `read_resource(resource_id='{resource_id}')` "
                            "to access content"
                        )

            return "\n".join(parts)

        except Exception as e:
            logger.error(f"构建任务上下文失败: {e}", exc_info=True)
            return ""

    def _inject_runtime_context(self, prompt: str) -> str:
        """注入运行时上下文参数（日期、时间、时区等）

        Args:
            prompt: 原始系统提示词

        Returns:
            注入参数后的系统提示词
        """
        now = datetime.now()

        return prompt.format(
            date=now.strftime("%Y-%m-%d"),
            time=now.strftime("%H:%M"),
            weekday=now.strftime("%A"),
            timezone="Asia/Shanghai",
            language="zh-CN",
            region="CN",
        )

    async def _inject_memory(self, query: str, user_id: str) -> str:
        """注入记忆上下文

        使用全局记忆服务，根据 memory_config 配置检索策略。

        Args:
            query: 查询文本
            user_id: 用户ID

        Returns:
            记忆上下文文本
        """
        try:
            # 使用全局记忆服务
            from src.agent_core.memory.application.memory_service import get_memory_service
            memory_service = get_memory_service()

            # 使用配置中的 top_k
            top_k = self._memory_config.top_k if self._memory_config else 5

            memories = await memory_service.recall(
                query=query,
                user_id=user_id,
                top_k=top_k,
            )

            if not memories:
                return ""

            # 使用配置中的置信度阈值过滤
            confidence_threshold = (
                self._memory_config.confidence_threshold
                if self._memory_config else 0.5
            )

            lines = []
            for mem in memories:
                confidence = getattr(mem, "confidence", 0.0)
                if confidence >= confidence_threshold:
                    lines.append(f"- {mem.content} (confidence: {confidence:.2f})")

            return "\n".join(lines)

        except Exception as e:
            logger.error(f"记忆注入失败: {e}")
            return ""
