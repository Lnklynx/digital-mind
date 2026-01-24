"""滑动窗口压缩策略

按「轮次」保留最近 N 轮对话，丢弃更早的历史。
一个轮次 = user 消息 + 可能的工具调用 + assistant 最终回复
"""
from src.llm.domain.messages import ChatMessage
from .base import HistoryCompressor


class SlidingWindowCompressor(HistoryCompressor):
    def __init__(self, max_turns: int = 6):
        self._max_turns = max_turns

    async def compress(
            self,
            messages: list[ChatMessage],
            current_query: str,
            max_tokens: int,
    ) -> list[ChatMessage]:
        if not messages:
            return []

        result = []

        # 保留 system prompt
        if messages and messages[0].role == "system":
            result.append(messages[0])
            messages = messages[1:]

        # 按轮次分组：一轮以 assistant 无工具调用的回复结束
        turns = []
        current_turn = []
        for msg in messages:
            current_turn.append(msg)
            # assistant 回复且无后续工具调用 = 轮次结束
            if msg.role == "assistant" and not msg.has_tool_calls():
                turns.append(current_turn)
                current_turn = []
        if current_turn:  # 未完成的轮次（当前进行中）
            turns.append(current_turn)

        # 只保留最近 N 轮
        recent_turns = turns[-self._max_turns:] if len(turns) > self._max_turns else turns
        for turn in recent_turns:
            result.extend(turn)

        return result
