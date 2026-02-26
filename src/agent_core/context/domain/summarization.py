"""历史摘要策略 - 领域服务

基于 task_id 的历史整体摘要策略：
- 当 token 超过阈值时触发摘要
- 当前任务消息全部保留
- 历史消息整体生成一份摘要（有损提取关键信息）
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src._infrastructure.llm.application.client import model_client
from src._shared.utils.logger import get_logger
from src._shared.utils.token_counter import count_message_tokens

if TYPE_CHECKING:
    from src._shared.domain import ChatMessage

logger = get_logger(__name__)

HISTORY_SUMMARY_PREFIX = "[历史摘要]"
MAX_SUMMARY_LENGTH = 3000


@dataclass
class SummarizationResult:
    """摘要结果"""
    messages: list["ChatMessage"]
    summarized: bool
    original_count: int
    result_count: int
    summary: str | None = None
    context_exhausted: bool = False


class SummarizationStrategy(ABC):
    """摘要策略接口"""

    @abstractmethod
    async def summarize(
            self,
            messages: list["ChatMessage"],
            current_task_id: str,
            max_tokens: int,
            model: str | None = None,
    ) -> SummarizationResult:
        """对历史消息进行摘要

        Args:
            messages: 消息列表
            current_task_id: 当前任务ID
            max_tokens: 最大token数
            model: 使用的模型（可选）

        Returns:
            摘要结果
        """
        pass


class HistorySummarizationStrategy(SummarizationStrategy):
    """历史整体摘要策略

    当 token 超过阈值时：
    1. 通过 metadata.task_id 识别当前任务消息
    2. 对当前任务之前的所有历史消息整体摘要
    3. 返回 [摘要消息] + [当前任务消息]
    """

    SUMMARY_RESERVE = 500
    DEFAULT_MODEL = "qwen3.5-plus"

    def __init__(self, threshold: float = 0.8, default_model: str | None = None):
        self._threshold = threshold
        self._default_model = default_model or self.DEFAULT_MODEL

    async def summarize(
            self,
            messages: list["ChatMessage"],
            current_task_id: str,
            max_tokens: int,
            model: str | None = None,
    ) -> SummarizationResult:
        """执行摘要"""
        if not messages:
            return SummarizationResult(
                messages=[],
                summarized=False,
                original_count=0,
                result_count=0,
            )

        original_count = len(messages)

        # 1. 检查是否需要摘要
        total_tokens = self._estimate_total_tokens(messages)
        threshold_tokens = int(max_tokens * self._threshold)

        if total_tokens <= threshold_tokens:
            logger.debug(
                f"上下文未超阈值，跳过摘要 | "
                f"current: {total_tokens}, threshold: {threshold_tokens}"
            )
            return SummarizationResult(
                messages=messages,
                summarized=False,
                original_count=original_count,
                result_count=original_count,
            )

        logger.info(
            f"上下文超过阈值，触发摘要 | "
            f"current: {total_tokens}, threshold: {threshold_tokens}"
        )

        # 2. 按 task_id 分离历史消息和当前任务消息
        history_msgs, current_task_msgs = self._split_by_task(messages, current_task_id)

        # 3. 如果没有历史消息可摘要，说明上下文已满（当前任务本身就超限）
        if not history_msgs:
            logger.warning(
                f"无历史消息可摘要，上下文耗尽 | "
                f"current_task_msgs: {len(current_task_msgs)}"
            )
            return SummarizationResult(
                messages=messages,
                summarized=False,
                original_count=original_count,
                result_count=original_count,
                context_exhausted=True,
            )

        # 4. 对历史消息整体生成摘要
        effective_model = model or self._default_model
        summary_text = await self._generate_summary(history_msgs, effective_model)

        # 5. 构建结果消息列表
        from src._shared.domain import ChatMessage
        from src._shared.domain.messages import ContentType

        result_messages = []

        if summary_text:
            summary_msg = ChatMessage(
                role="system",
                content=f"{HISTORY_SUMMARY_PREFIX}\n{summary_text}",
                content_type=ContentType.SUMMARY,
            )
            result_messages.append(summary_msg)

        result_messages.extend(current_task_msgs)

        logger.info(
            f"摘要完成 | "
            f"history: {len(history_msgs)} -> 1, "
            f"current_task: {len(current_task_msgs)}, "
            f"total: {original_count} -> {len(result_messages)}"
        )

        return SummarizationResult(
            messages=result_messages,
            summarized=True,
            original_count=original_count,
            result_count=len(result_messages),
            summary=summary_text,
        )

    def _split_by_task(
            self,
            messages: list["ChatMessage"],
            current_task_id: str,
    ) -> tuple[list["ChatMessage"], list["ChatMessage"]]:
        """按 task_id 分离历史消息和当前任务消息"""
        history = []
        current = []

        for msg in messages:
            msg_task_id = msg.metadata.get("task_id") if msg.metadata else None

            if msg_task_id == current_task_id:
                current.append(msg)
            else:
                history.append(msg)

        return history, current

    def _estimate_total_tokens(self, messages: list["ChatMessage"]) -> int:
        """估算总token数"""
        total = 0
        for msg in messages:
            content = msg.content if isinstance(msg.content, str) else ""
            total += count_message_tokens(content)
        return total

    async def _generate_summary(self, messages: list["ChatMessage"], model: str) -> str:
        """对历史消息整体生成摘要"""
        if not messages:
            return ""

        history_text = self._format_messages(messages)

        try:
            from src._infrastructure.llm import LLMRequest
            from src._shared.domain import ChatMessage

            prompt = f"""你是一个对话历史摘要器。请将以下 agent 对话历史提炼为结构化摘要，用于后续对话的上下文恢复。

            <history>
            {history_text}
            </history>

            输出要求：
            - 总长度不超过 {MAX_SUMMARY_LENGTH} 字
            - 必须保留：文件路径、函数名、变量名、错误信息、具体数值
            - 使用第三人称描述用户意图，第一人称描述 agent 的操作
            - 无内容的章节直接省略

            请按以下格式输出：

            ## 任务目标
            [用户的核心目标，1-2句话，包含具体的输入/输出/约束条件]

            ## 当前进度
            [已完成哪些步骤，进行到哪一步，用一段话描述]

            ## 关键决策与发现
            - [决策或发现，注明原因，例如：选择方案A而非B，因为...]

            ## 工具执行结果
            - [工具名 | 关键参数] → [核心结果或错误信息]

            ## 未解决问题
            - [问题描述 + 最后尝试的方案]

            ## 下一步
            [agent 应继续执行的具体操作，1-2句话]"""

            request = LLMRequest(
                model=model,
                messages=[ChatMessage.user(prompt)],
                temperature=0.1,
                max_tokens=5000,
            )
            response = await model_client.chat(request)
            return response.content.strip()

        except Exception as e:
            logger.error(f"生成摘要失败: {e}", exc_info=True)
            return history_text[:500] + "..."

    def _format_messages(self, messages: list["ChatMessage"]) -> str:
        """格式化消息为文本"""
        lines = []
        for msg in messages:
            role = msg.role
            content = msg.content if isinstance(msg.content, str) else "[多模态内容]"
            if msg.has_tool_calls():
                tool_names = [tc.name for tc in msg.tool_calls]
                lines.append(f"{role}: [调用工具: {', '.join(tool_names)}]")
            else:
                lines.append(f"{role}: {content[:300]}")
        return "\n".join(lines)
