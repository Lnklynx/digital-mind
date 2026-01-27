"""Prompt构建器 - 简化版

移除了中间件系统，直接构建系统Prompt。
"""
from datetime import datetime

from src._shared.utils.logger import get_logger
from src.agent_core.agent.prompts import SystemPrompts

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
    ) -> str:
        """构建完整的系统Prompt

        Args:
            current_query: 当前查询
            iteration: 当前迭代次数
            user_id: 用户ID（用于记忆检索）

        Returns:
            完整的系统Prompt
        """
        # 注入动态参数（日期、时间等）
        system_prompt = self._inject_runtime_context(self._system_prompt)
        parts = [system_prompt]

        # 注入记忆（如果启用）
        if self._memory_service and user_id:
            memory_context = await self._inject_memory(current_query, user_id)
            if memory_context:
                parts.append(f"\n## Relevant Memories\n{memory_context}")

        # 注入迭代提醒（如果接近上限）
        if iteration >= self._max_iterations - 2:
            iteration_reminder = self._inject_iteration_reminder(
                iteration, self._max_iterations
            )
            parts.append(f"\n## Important\n{iteration_reminder}")

        return "\n".join(parts)

    def _inject_runtime_context(self, prompt: str) -> str:
        """注入运行时上下文参数（日期、时间、时区等）

        Args:
            prompt: 原始系统提示词

        Returns:
            注入参数后的系统提示词
        """
        now = datetime.now()


        return SystemPrompts.AGENT_SYSTEM_MESSAGE.format(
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
