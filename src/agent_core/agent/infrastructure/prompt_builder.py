"""Prompt构建器 - 简化版

移除了中间件系统，直接构建系统Prompt。
"""
from datetime import datetime

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class PromptBuilder:
    """Prompt构建器 - 直接构建，无中间件

    职责：
    1. 构建系统Prompt
    2. 注入记忆（如果启用）
    3. 注入迭代提醒（如果需要）
    """

    def __init__(
            self,
            system_prompt: str,
            memory_service: "MemoryService | None" = None,
            max_iterations: int = 10,
    ):
        """初始化Prompt构建器

        Args:
            system_prompt: 基础系统提示词
            memory_service: 记忆服务（可选）
            max_iterations: 最大迭代次数
        """
        self._system_prompt = system_prompt
        self._memory_service = memory_service
        self._max_iterations = max_iterations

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

        # 3. 注入记忆（如果启用）
        if self._memory_service and user_id:
            memory_context = await self._inject_memory(current_query, user_id)
            if memory_context:
                parts.append(f"\n## Relevant Memories\n{memory_context}")

        # 4. 注入迭代提醒（如果接近上限）
        if iteration >= self._max_iterations - 2:
            iteration_reminder = self._inject_iteration_reminder(
                iteration, self._max_iterations
            )
            parts.append(f"\n## Important\n{iteration_reminder}")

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
                        # 内联资源：直接包含内容
                        content = ref.get("content", "")
                        parts.append(f"\n### {idx}. {filename}")
                        parts.append(f"```\n{content}\n```")
                    else:
                        # 引用资源：提供摘要和引用ID
                        ref_id = ref.get("ref_id")
                        summary = ref.get("summary", "")
                        parts.append(f"\n### {idx}. {filename}")
                        parts.append(f"**Summary**: {summary}")
                        parts.append(f"**Reference ID**: `{ref_id}`")
                        parts.append(
                            f"**Note**: Use `retrieve_context(action='get', ref_id='{ref_id}')` "
                            "to access full content if needed"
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

        Args:
            query: 查询文本
            user_id: 用户ID

        Returns:
            记忆上下文文本
        """
        try:
            memories = await self._memory_service.recall(
                query=query,
                top_k=5,
            )

            if not memories:
                return ""

            lines = []
            for mem in memories:
                confidence = getattr(mem, "confidence", 0.0)
                lines.append(f"- {mem.content} (confidence: {confidence:.2f})")

            return "\n".join(lines)

        except Exception as e:
            logger.error(f"记忆注入失败: {e}")
            return ""

    def _inject_iteration_reminder(
            self, iteration: int, max_iterations: int
    ) -> str:
        """注入迭代提醒

        Args:
            iteration: 当前迭代次数
            max_iterations: 最大迭代次数

        Returns:
            迭代提醒文本
        """
        remaining = max_iterations - iteration
        return (
            f"You are on iteration {iteration}/{max_iterations}. "
            f"You have {remaining} iterations remaining. "
            f"Please try to complete the task soon."
        )
