"""上下文服务

门面模式，统一管理 Hot Context（历史摘要）与 Warm Context（内容存储）。
"""
from src.agent_core.context.domain.summarization import (
    SummarizationResult,
    SummarizationStrategy,
    HistorySummarizationStrategy,
)
from src.agent_core.context.types import ContextConfig, ContentRef, WarmContent
from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_CONFIG = ContextConfig()
DEFAULT_SUMMARY_MODEL = "qwen3.5-plus"


class ContextService:
    """上下文服务（门面）

    统一管理 Hot Context（历史摘要）与 Warm Context（内容存储）。
    调用方应在外层完成快速判断（compression_enabled / token 阈值），
    到达本服务时即表示确实需要执行摘要。
    """

    def __init__(
            self,
            strategy: SummarizationStrategy | None = None,
            warm: "WarmContextService | None" = None,
    ):
        from .warm_context_service import WarmContextService

        self._strategy = strategy or HistorySummarizationStrategy(threshold=0.8)
        self._warm = warm or WarmContextService()

        logger.info("ContextService 初始化完成")

    # ==================== Hot Context ====================

    async def summarize(
            self,
            messages: list[ChatMessage],
            current_task_id: str,
            config: ContextConfig | None = None,
    ) -> SummarizationResult:
        """执行历史上下文摘要

        注意：调用方应已完成 compression_enabled 和 token 阈值的快速判断，
        到达此处时直接执行摘要逻辑。

        Args:
            messages: 消息列表
            current_task_id: 当前任务ID（该任务的消息将被保留）
            config: 上下文配置

        Returns:
            摘要结果
        """
        cfg = config or DEFAULT_CONFIG
        model = cfg.model or DEFAULT_SUMMARY_MODEL

        return await self._strategy.summarize(
            messages=messages,
            current_task_id=current_task_id,
            max_tokens=cfg.max_hot_tokens,
            model=model,
        )

    # ==================== Warm Context ====================

    def should_store(self, content: str, config: ContextConfig | None = None) -> bool:
        """判断内容是否应该存储到 Warm 层"""
        config = config or DEFAULT_CONFIG
        return len(content) > config.split_threshold

    async def store_tool_result(
            self,
            conversation_id: str,
            tool_call_id: str,
            content: str,
            tool_name: str | None = None,
            config: ContextConfig | None = None,
    ) -> ContentRef:
        """存储工具执行结果"""
        return await self._warm.store(
            conversation_id=conversation_id,
            ref_id_prefix=tool_call_id,
            content=content,
            content_type="tool_result",
            source=tool_name,
            metadata={"tool_call_id": tool_call_id},
            config=config,
        )

    async def store_resource(
            self,
            conversation_id: str,
            resource_id: str,
            filename: str,
            content: str,
            config: ContextConfig | None = None,
    ) -> ContentRef:
        """存储资源文件"""
        return await self._warm.store(
            conversation_id=conversation_id,
            ref_id_prefix=f"resource_{resource_id}",
            content=content,
            content_type="resource",
            source="upload",
            metadata={"filename": filename, "resource_id": resource_id},
            config=config,
        )

    async def retrieve(
            self,
            conversation_id: str,
            ref_id: str,
    ) -> WarmContent | None:
        """检索存储的完整内容"""
        return await self._warm.get(conversation_id, ref_id)

    async def list_stored(
            self,
            conversation_id: str,
    ) -> list[tuple[str, WarmContent]]:
        """列出会话的所有存储内容"""
        return await self._warm.list(conversation_id)

    async def search_stored(
            self,
            conversation_id: str,
            keyword: str,
    ) -> list:
        """搜索存储内容"""
        return await self._warm.search(conversation_id, keyword)

    async def clear_session(self, conversation_id: str) -> None:
        """清理会话的所有存储内容"""
        await self._warm.clear(conversation_id)


# 全局单例
context_service = ContextService()
