"""摘要器 - 工具结果和历史轮次摘要"""
from src.llm.domain.messages import ChatMessage
from src.llm.domain.requests import LLMRequest
from src.llm import get_model_client
from src.usage import UsageService
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

TOOL_RESULT_SUMMARY_PROMPT = """请提取以下工具返回结果的关键信息，生成简洁摘要。

<tool_result>
{content}
</tool_result>

要求：
1. 保留核心数据、关键结论和重要数值
2. 去除冗余格式和重复信息
3. 保持原文语言
4. 控制在 300 字以内"""

HISTORY_SUMMARY_PROMPT = """请总结以下对话历史的关键信息。

<history>
{content}
</history>

要求：
1. 保留用户的核心意图和目标
2. 保留关键决策和结论
3. 保留重要的工具调用结果
4. 记录未完成的任务状态
5. 控制在 500 字以内"""


class ToolResultSummarizer:
    """工具结果摘要器"""

    def __init__(self, model: str = "qwen-turbo", max_input_chars: int = 4000):
        self._model = model
        self._max_input_chars = max_input_chars

    async def summarize(
            self,
            content: str,
            conversation_uid: str | None = None,
            task_id: str | None = None,
    ) -> str:
        if len(content) <= 300:
            return content

        try:
            request = LLMRequest(
                model=self._model,
                messages=[ChatMessage.user(
                    TOOL_RESULT_SUMMARY_PROMPT.format(content=content[:self._max_input_chars])
                )],
                temperature=0.3,
                max_tokens=500,
            )
            response = await get_model_client().chat(request)

            if response.usage and conversation_uid:
                await UsageService.record(
                    conversation_uid=conversation_uid,
                    model=self._model,
                    usage=response.usage,
                    task_id=task_id,
                    scene="tool_summary"
                )

            return response.content.strip()
        except Exception as e:
            logger.warning(f"工具结果摘要失败: {e}")
            return content[:300] + "..."

    async def summarize_history(
            self,
            turns: list[list[ChatMessage]],
            conversation_uid: str | None = None,
            task_id: str | None = None,
    ) -> str:
        """对历史轮次生成摘要"""
        if not turns:
            return ""

        history_text = self._format_turns(turns)

        try:
            request = LLMRequest(
                model=self._model,
                messages=[ChatMessage.user(
                    HISTORY_SUMMARY_PROMPT.format(content=history_text[:self._max_input_chars * 2])
                )],
                temperature=0.3,
                max_tokens=800,
            )
            response = await get_model_client().chat(request)

            if response.usage and conversation_uid:
                await UsageService.record(
                    conversation_uid=conversation_uid,
                    model=self._model,
                    usage=response.usage,
                    task_id=task_id,
                    scene="history_summary"
                )

            return response.content.strip()
        except Exception as e:
            logger.warning(f"历史摘要失败: {e}")
            return self._fallback_summary(turns)

    def _format_turns(self, turns: list[list[ChatMessage]]) -> str:
        lines = []
        for i, turn in enumerate(turns, 1):
            lines.append(f"=== 轮次 {i} ===")
            for msg in turn:
                role = msg.role.upper()
                content = msg.content or ""
                if msg.has_tool_calls():
                    tool_names = [tc.name for tc in msg.tool_calls]
                    lines.append(f"{role}: [调用工具: {', '.join(tool_names)}]")
                elif content:
                    lines.append(f"{role}: {content[:500]}")
        return "\n".join(lines)

    def _fallback_summary(self, turns: list[list[ChatMessage]]) -> str:
        """降级摘要：提取每轮的用户问题"""
        summaries = []
        for turn in turns[-3:]:
            for msg in turn:
                if msg.role == "user" and msg.content:
                    summaries.append(f"- {msg.content[:100]}")
                    break
        return "历史要点:\n" + "\n".join(summaries) if summaries else ""
