"""上下文服务

门面模式，统一管理 Hot Context 与 Warm Context。
"""
from src.agent_core.context.domain.summarization import SummarizationResult
from src.agent_core.context.types import ContextConfig, ContentRef, WarmContent
from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_CONFIG = ContextConfig()


class ContextService:
    """上下文服务（门面）

    统一管理 Hot Context（历史摘要）与 Warm Context（内容存储）。
    """

    def __init__(
            self,
            hot: "HotContextService | None" = None,
            warm: "WarmContextService | None" = None,
    ):
        from .hot_context_service import HotContextService
        from .warm_context_service import WarmContextService

        self._hot = hot or HotContextService()
        self._warm = warm or WarmContextService()

        logger.info("ContextService 初始化完成")

    # ==================== Hot Context ====================

    async def summarize(
            self,
            messages: list[ChatMessage],
            current_task_id: str,
            config: ContextConfig | None = None,
    ) -> SummarizationResult:
        """按需摘要历史上下文

        当 token 超过阈值时，对历史消息（非当前任务）进行摘要。

        Args:
            messages: 消息列表
            current_task_id: 当前任务ID（该任务的消息将被保留）
            config: 上下文配置

        Returns:
            摘要结果
        """
        return await self._hot.summarize(
            messages=messages,
            current_task_id=current_task_id,
            config=config or DEFAULT_CONFIG,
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
