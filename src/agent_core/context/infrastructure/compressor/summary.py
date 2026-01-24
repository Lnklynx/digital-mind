"""评估驱动的历史压缩器"""
from src._shared.domain import ChatMessage
from src.agent_core.context.infrastructure.summarizer import ToolResultSummarizer
from .base import HistoryCompressor, CompressionResult
from .evaluator import CompressionEvaluator, HISTORY_SUMMARY_PREFIX


class SummaryCompressor(HistoryCompressor):
    """历史消息压缩器（评估驱动）
    
    压缩流程：
    1. 评估是否需要压缩（基于 token 使用率）
    2. 计算可保留的轮次数
    3. 将旧轮次生成 LLM 摘要
    4. 返回压缩结果，包含被压缩消息的数据库 ID
    
    调用方负责：
    - 持久化摘要消息到数据库
    - 标记被压缩的消息为 compressed=True
    """

    def __init__(
            self,
            model: str = "default",
            max_tokens: int = 40000,
            threshold: float = 0.8,
            summarizer: ToolResultSummarizer | None = None,
    ):
        self._model = model
        self._evaluator = CompressionEvaluator(budget=max_tokens, threshold=threshold)
        self._summarizer = summarizer

    def set_summarizer(self, summarizer: ToolResultSummarizer):
        self._summarizer = summarizer

    async def compress(
            self,
            messages: list[ChatMessage],
            current_query: str = "",
            max_tokens: int = 0,
            conversation_uid: str | None = None,
            task_id: str | None = None,
    ) -> CompressionResult:
        """压缩历史消息
        
        Returns:
            CompressionResult:
                - messages: 压缩后的消息列表
                - compressed_ids: 被压缩消息的数据库 ID（用于标记 compressed=True）
                - summary_content: 摘要内容（用于持久化）
                - did_compress: 是否执行了压缩
        """
        if not messages:
            return CompressionResult(messages=[])

        plan = self._evaluator.evaluate(messages, current_turn_count=1)

        if plan.context_exhausted:
            return CompressionResult(messages=messages, context_exhausted=True)

        if not plan.need_compress:
            return CompressionResult(messages=messages)

        # 分离 system 消息、已有摘要、内容消息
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

        turns = self._split_turns(content_msgs)

        # 保留轮次数 >= 总轮次，无需压缩
        if plan.keep_turns >= len(turns):
            return CompressionResult(messages=messages)

        # 分离旧轮次和保留轮次
        old_turns = turns[:-plan.keep_turns] if plan.keep_turns > 0 else turns
        recent_turns = turns[-plan.keep_turns:] if plan.keep_turns > 0 else []

        # 收集被压缩消息的数据库 ID
        compressed_ids = []
        for turn in old_turns:
            for msg in turn:
                if msg.db_id is not None:
                    compressed_ids.append(msg.db_id)

        # 构建压缩后的消息列表
        result_messages = []
        if sys_msg:
            result_messages.append(sys_msg)

        # 生成新摘要并合并已有摘要
        summary_content = None
        if old_turns and self._summarizer:
            new_summary = await self._summarizer.summarize_history(
                old_turns, conversation_uid, task_id
            )
            # 合并已有摘要和新摘要
            if existing_summary and existing_summary.content:
                old_content = existing_summary.content[len(HISTORY_SUMMARY_PREFIX):].strip()
                summary_content = f"{old_content}\n\n---\n\n{new_summary}"
            else:
                summary_content = new_summary

            if summary_content:
                result_messages.append(
                    ChatMessage.system(f"{HISTORY_SUMMARY_PREFIX}\n{summary_content}")
                )
        elif existing_summary:
            # 没有新压缩但有已有摘要，保留它
            result_messages.append(existing_summary)

        # 添加保留的轮次
        for turn in recent_turns:
            result_messages.extend(turn)

        return CompressionResult(
            messages=result_messages,
            compressed_ids=compressed_ids,
            summary_content=f"{HISTORY_SUMMARY_PREFIX}\n{summary_content}" if summary_content else None,
            did_compress=bool(compressed_ids),
        )

    def _split_turns(self, messages: list[ChatMessage]) -> list[list[ChatMessage]]:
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
