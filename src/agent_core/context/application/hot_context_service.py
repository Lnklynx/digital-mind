"""Hot Context 服务

管理主上下文窗口，当历史消息超过 token 阈值时进行摘要压缩。
"""
from src.agent_core.context.domain.summarization import (
    SummarizationStrategy,
    SummarizationResult,
    HistorySummarizationStrategy,
)
from src.agent_core.context.types import ContextConfig
from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_MODEL = "qwen3.5-plus"


class HotContextService:
    """Hot Context 服务

    当消息历史超过 token 阈值时，对历史消息（非当前任务）进行摘要。
    当前任务的消息完整保留。
    """

    def __init__(self, strategy: SummarizationStrategy | None = None):
        self._strategy = strategy or HistorySummarizationStrategy(threshold=0.8)

    async def summarize(
            self,
            messages: list[ChatMessage],
            current_task_id: str,
            config: ContextConfig,
    ) -> SummarizationResult:
        """按需摘要历史上下文

        Args:
            messages: 消息列表
            current_task_id: 当前任务ID（该任务的消息将被保留）
            config: 上下文配置

        Returns:
            摘要结果
        """
        if not config.compression_enabled or not self._strategy:
            return SummarizationResult(
                messages=messages,
                summarized=False,
                original_count=len(messages),
                result_count=len(messages),
            )

        model = config.model or DEFAULT_MODEL

        result = await self._strategy.summarize(
            messages=messages,
            current_task_id=current_task_id,
            max_tokens=config.max_hot_tokens,
            model=model,
        )

        if result.summarized:
            logger.info(
                f"历史摘要完成 | model: {model}, "
                f"original: {result.original_count}, "
                f"result: {result.result_count}"
            )

        return result
