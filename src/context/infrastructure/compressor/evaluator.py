"""压缩评估器 - 评估驱动的压缩决策"""
from dataclasses import dataclass
from src.llm.domain.messages import ChatMessage
from src._shared.utils.token_counter import count_message_tokens

HISTORY_SUMMARY_PREFIX = "[历史摘要]"


@dataclass
class CompressionPlan:
    total_tokens: int
    budget: int
    need_compress: bool
    keep_turns: int
    compress_turns: int
    estimated_after: int
    has_existing_summary: bool
    context_exhausted: bool = False


class CompressionEvaluator:
    SUMMARY_RESERVE = 500

    def __init__(self, budget: int = 40000, threshold: float = 0.8):
        self._budget = budget
        self._threshold = threshold

    def evaluate(self, messages: list[ChatMessage], current_turn_count: int = 1) -> CompressionPlan:
        if not messages:
            return CompressionPlan(0, self._budget, False, 0, 0, 0, False)

        sys_msg = None
        existing_summary = None
        content_msgs = []

        for msg in messages:
            if msg.role == "system":
                if msg.content and msg.content.startswith(HISTORY_SUMMARY_PREFIX):
                    existing_summary = msg
                elif sys_msg is None:
                    sys_msg = msg
                else:
                    content_msgs.append(msg)
            else:
                content_msgs.append(msg)

        sys_tokens = self._estimate_tokens(sys_msg) if sys_msg else 0
        summary_tokens = self._estimate_tokens(existing_summary) if existing_summary else 0
        turns = self._split_turns(content_msgs)
        turn_tokens = [self._estimate_turn_tokens(turn) for turn in turns]
        total_tokens = sys_tokens + summary_tokens + sum(turn_tokens)

        compressible_turns = len(turns) - current_turn_count
        if compressible_turns <= 0:
            is_exhausted = total_tokens > self._budget * self._threshold
            return CompressionPlan(
                total_tokens=total_tokens,
                budget=self._budget,
                need_compress=False,
                keep_turns=len(turns),
                compress_turns=0,
                estimated_after=total_tokens,
                has_existing_summary=existing_summary is not None,
                context_exhausted=is_exhausted
            )

        need_compress = total_tokens > self._budget * self._threshold

        if not need_compress:
            return CompressionPlan(
                total_tokens=total_tokens,
                budget=self._budget,
                need_compress=False,
                keep_turns=len(turns),
                compress_turns=0,
                estimated_after=total_tokens,
                has_existing_summary=existing_summary is not None
            )

        available = self._budget - sys_tokens - self.SUMMARY_RESERVE
        keep_turns = 0
        accumulated = 0
        for tokens in reversed(turn_tokens):
            if accumulated + tokens <= available:
                accumulated += tokens
                keep_turns += 1
            else:
                break

        keep_turns = max(current_turn_count, keep_turns)

        return CompressionPlan(
            total_tokens=total_tokens,
            budget=self._budget,
            need_compress=True,
            keep_turns=keep_turns,
            compress_turns=len(turns) - keep_turns,
            estimated_after=sys_tokens + self.SUMMARY_RESERVE + accumulated,
            has_existing_summary=existing_summary is not None
        )

    def _estimate_tokens(self, msg: ChatMessage) -> int:
        return count_message_tokens(msg.content)

    def _estimate_turn_tokens(self, turn: list[ChatMessage]) -> int:
        return sum(self._estimate_tokens(msg) for msg in turn)

    def _split_turns(self, messages: list[ChatMessage]) -> list[list[ChatMessage]]:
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
