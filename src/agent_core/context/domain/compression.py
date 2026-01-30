"""压缩策略 - 领域服务

定义上下文压缩的策略接口和实现。
重命名说明：SummaryCompressionStrategy → HistoryCompressionStrategy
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

# 摘要最大长度限制（字符数）
MAX_SUMMARY_LENGTH = 2000


@dataclass
class CompressionResult:
    """压缩结果"""
    compressed_messages: list["ChatMessage"]
    original_count: int
    compressed_count: int
    compression_summary: str | None = None
    metadata: dict | None = None
    context_exhausted: bool = False


class CompressionStrategy(ABC):
    """压缩策略接口（领域服务）"""

    @abstractmethod
    async def compress(
            self,
            messages: list["ChatMessage"],
            current_query: str,
            max_tokens: int,
    ) -> CompressionResult:
        """压缩消息列表

        Args:
            messages: 消息列表
            current_query: 当前查询
            max_tokens: 最大token数

        Returns:
            压缩结果
        """
        pass


class HistoryCompressionStrategy(CompressionStrategy):
    """历史压缩策略 - 将旧对话轮次压缩为摘要

    这是历史上下文压缩策略，与工具结果压缩是不同的：
    - 工具结果压缩：在agent.py中实现，压缩单个过长的工具输出
    - 历史压缩：本策略实现，压缩旧的对话轮次为摘要，释放token空间

    压缩流程：
    1. 评估token使用率，超过阈值时触发压缩
    2. 将消息分为轮次（user → assistant 循环）
    3. 保留最近的轮次，压缩旧轮次为摘要
    4. 使用LLM生成摘要，合并已有摘要
    """

    SUMMARY_RESERVE = 500

    def __init__(self, threshold: float = 0.8):
        """初始化压缩策略

        Args:
            threshold: 压缩阈值（当使用率超过此值时触发压缩）
        """
        self._threshold = threshold

    async def compress(
            self,
            messages: list["ChatMessage"],
            current_query: str,
            max_tokens: int,
    ) -> CompressionResult:
        """压缩消息列表"""
        if not messages:
            return CompressionResult(
                compressed_messages=[],
                original_count=0,
                compressed_count=0,
            )

        # 1. 先过滤已压缩的消息（即使不需要压缩也要过滤）
        sys_msg, existing_summary, content_msgs = self._separate_messages(messages)

        # 2. 评估是否需要压缩
        total_tokens = self._estimate_total_tokens(messages)
        if total_tokens <= max_tokens * self._threshold:
            # 不需要压缩，但仍需返回过滤后的消息
            result_messages = []
            if sys_msg:
                result_messages.append(sys_msg)
            if existing_summary:
                result_messages.append(existing_summary)
            result_messages.extend(content_msgs)

            return CompressionResult(
                compressed_messages=result_messages,
                original_count=len(messages),
                compressed_count=len(result_messages),
            )

        # 3. 分割为轮次
        turns = self._split_turns(content_msgs)
        if not turns:
            result_messages = []
            if sys_msg:
                result_messages.append(sys_msg)
            if existing_summary:
                result_messages.append(existing_summary)

            return CompressionResult(
                compressed_messages=result_messages,
                original_count=len(messages),
                compressed_count=len(result_messages),
            )

        # 4. 计算保留轮次数（至少保留1轮，即当前对话轮次）
        sys_tokens = self._estimate_tokens(sys_msg) if sys_msg else 0
        available = max_tokens - sys_tokens - self.SUMMARY_RESERVE
        keep_turns = self._calculate_keep_turns(turns, available)
        keep_turns = max(1, keep_turns)  # 至少保留当前轮次

        # 5. 检查上下文是否已满：即使只保留1轮也超出限制
        if keep_turns >= len(turns):
            # 需要保留所有轮次，无法再压缩
            result_messages = []
            if sys_msg:
                result_messages.append(sys_msg)
            if existing_summary:
                result_messages.append(existing_summary)
            for turn in turns:
                result_messages.extend(turn)

            # 检查是否仍然超出限制
            result_tokens = self._estimate_total_tokens(result_messages)
            context_exhausted = result_tokens > max_tokens * self._threshold

            return CompressionResult(
                compressed_messages=result_messages,
                original_count=len(messages),
                compressed_count=len(result_messages),
                context_exhausted=context_exhausted,
            )

        # 6. 分离旧轮次和保留轮次
        old_turns = turns[:-keep_turns] if keep_turns > 0 else turns
        recent_turns = turns[-keep_turns:] if keep_turns > 0 else []

        # 7. 生成摘要
        summary_content = await self._generate_summary(old_turns, existing_summary)

        # 8. 构建压缩后的消息列表
        result_messages = []
        if sys_msg:
            result_messages.append(sys_msg)

        if summary_content:
            from src._shared.domain import ChatMessage
            result_messages.append(
                ChatMessage.system(f"{HISTORY_SUMMARY_PREFIX}\n{summary_content}")
            )

        for turn in recent_turns:
            result_messages.extend(turn)

        return CompressionResult(
            compressed_messages=result_messages,
            original_count=len(messages),
            compressed_count=len(result_messages),
            compression_summary=summary_content,
        )

    def _estimate_total_tokens(self, messages: list["ChatMessage"]) -> int:
        """估算总token数"""
        return sum(count_message_tokens(msg.content) for msg in messages)

    def _estimate_tokens(self, msg: "ChatMessage") -> int:
        """估算单条消息的token数"""
        return count_message_tokens(msg.content) if msg else 0

    def _separate_messages(
            self, messages: list["ChatMessage"]
    ) -> tuple["ChatMessage | None", "ChatMessage | None", list["ChatMessage"]]:
        """分离系统消息、已有摘要和内容消息

        使用 ChatMessage.is_compressible() 方法判断消息是否可压缩，
        避免重复压缩已摘要的内容。
        """
        from src._shared.domain.messages import ContentType

        sys_msg = None
        existing_summary = None
        content_msgs = []

        for msg in messages:
            if msg.role == "system":
                # 检查是否是历史摘要
                if msg.content and msg.content.startswith(HISTORY_SUMMARY_PREFIX):
                    existing_summary = msg
                elif msg.content_type == ContentType.SUMMARY:
                    existing_summary = msg
                elif sys_msg is None:
                    sys_msg = msg
                else:
                    content_msgs.append(msg)
            else:
                # 使用 is_compressible 判断是否应该加入可压缩列表
                # 不可压缩的消息（如工具摘要）仍然需要保留在上下文中
                content_msgs.append(msg)

        return sys_msg, existing_summary, content_msgs

    def _split_turns(self, messages: list["ChatMessage"]) -> list[list["ChatMessage"]]:
        """将消息按轮次分组

        一轮 = 从 user 消息到 assistant 最终回复（不含 tool_calls）的所有消息
        """
        turns = []
        current_turn = []
        for msg in messages:
            current_turn.append(msg)
            if msg.role == "assistant" and not msg.has_tool_calls():
                turns.append(current_turn)
                current_turn = []
        if current_turn:
            turns.append(current_turn)
        return turns

    def _calculate_keep_turns(
            self, turns: list[list["ChatMessage"]], available_tokens: int
    ) -> int:
        """计算可以保留的轮次数"""
        keep_turns = 0
        accumulated = 0

        for turn in reversed(turns):
            turn_tokens = sum(self._estimate_tokens(msg) for msg in turn)
            if accumulated + turn_tokens <= available_tokens:
                accumulated += turn_tokens
                keep_turns += 1
            else:
                break

        return keep_turns

    async def _generate_summary(
            self,
            old_turns: list[list["ChatMessage"]],
            existing_summary: "ChatMessage | None",
    ) -> str:
        """生成摘要

        使用结构化摘要格式，并智能合并已有摘要，防止摘要膨胀。
        """
        if not old_turns:
            if existing_summary:
                return existing_summary.content[len(HISTORY_SUMMARY_PREFIX):].strip()
            return ""

        # 格式化旧轮次
        history_text = self._format_turns(old_turns)

        # 使用LLM生成结构化摘要
        try:
            from src._infrastructure.llm import LLMRequest
            from src._shared.domain import ChatMessage

            # 使用结构化摘要 prompt
            prompt = f"""请总结以下对话历史，输出结构化摘要：

<history>
{history_text}
</history>

请按以下格式输出：

## 任务目标
[用户的核心目标，1-2句话]

## 关键决策
- [决策1]
- [决策2]

## 重要结果
- [工具名]: [关键结果]

## 待处理
- [未完成的任务]

要求：
1. 总长度控制在 2000 字以内
2. 保留文件路径、函数名等具体信息
3. 保留错误信息和异常情况
4. 如果某个部分没有内容，可以省略该部分"""

            request = LLMRequest(
                model="default",
                messages=[ChatMessage.user(prompt)],
                temperature=0.3,
                max_tokens=800,
            )
            response = await model_client.chat(request)
            new_summary = response.content.strip()

            # 智能合并已有摘要
            if existing_summary and existing_summary.content:
                old_content = existing_summary.content[len(HISTORY_SUMMARY_PREFIX):].strip()
                return await self._merge_summaries(old_content, new_summary)

            return new_summary

        except Exception as e:
            logger.error(f"生成摘要失败: {e}", exc_info=True)
            # 降级：返回简单的文本截断
            return history_text[:500] + "..."

    async def _merge_summaries(self, old_summary: str, new_summary: str) -> str:
        """智能合并摘要，防止膨胀

        当合并后的摘要超过最大长度时，使用 LLM 重新生成精简摘要。
        """
        if not old_summary:
            return new_summary
        if not new_summary:
            return old_summary

        combined = f"{old_summary}\n\n---\n\n{new_summary}"

        # 如果合并后长度在限制内，直接返回
        if len(combined) <= MAX_SUMMARY_LENGTH:
            return combined

        # 超长时重新摘要
        logger.info(f"摘要合并后超长({len(combined)}字符)，重新生成精简摘要")

        try:
            from src._infrastructure.llm import LLMRequest
            from src._shared.domain import ChatMessage

            merge_prompt = f"""请将以下两段摘要合并为一个精简的摘要，保留最重要的信息。

<old_summary>
{old_summary}
</old_summary>

<new_summary>
{new_summary}
</new_summary>

要求：
1. 合并后控制在 2000 字以内
2. 保留关键决策、错误信息和文件路径
3. 去除重复信息
4. 保持结构化格式"""

            request = LLMRequest(
                model="default",
                messages=[ChatMessage.user(merge_prompt)],
                temperature=0.3,
                max_tokens=600,
            )
            response = await model_client.chat(request)
            return response.content.strip()

        except Exception as e:
            logger.warning(f"摘要合并失败: {e}")
            # 降级：截断旧摘要
            return f"{old_summary[:200]}...\n\n---\n\n{new_summary}"

    def _format_turns(self, turns: list[list["ChatMessage"]]) -> str:
        """格式化轮次为文本"""
        lines = []
        for i, turn in enumerate(turns, 1):
            lines.append(f"--- 轮次 {i} ---")
            for msg in turn:
                role = msg.role
                content = msg.content or ""
                if msg.has_tool_calls():
                    lines.append(f"{role}: [调用工具]")
                else:
                    lines.append(f"{role}: {content[:200]}")
        return "\n".join(lines)


# 兼容性别名
SummaryCompressionStrategy = HistoryCompressionStrategy
