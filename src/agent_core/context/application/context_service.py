"""全局上下文服务

全局单例服务，配置作为方法参数传入。
"""
from src.agent_core.context.domain.compression import (
    CompressionStrategy,
    CompressionResult,
)
from src.agent_core.context.domain.summarization import SummarizationStrategy
from src.agent_core.context.types import ContextConfig
from src._shared.utils.logger import get_logger

from src._shared.domain import ChatMessage

logger = get_logger(__name__)

# 默认配置（用于未指定配置时）
DEFAULT_CONTEXT_CONFIG = ContextConfig()


class ContextService:
    """全局上下文服务

    全局单例服务，配置作为方法参数传入。
    """

    def __init__(
            self,
            compression_strategy: CompressionStrategy | None = None,
            tool_summarization_strategy: SummarizationStrategy | None = None,
    ):
        """初始化上下文服务

        Args:
            compression_strategy: 压缩策略（可选）
            tool_summarization_strategy: 工具结果摘要策略（可选）
        """
        self._compression = compression_strategy
        self._tool_summarization = tool_summarization_strategy

        logger.info("ContextService 全局单例初始化完成")

    @property
    def _warm_store(self):
        """获取全局 WarmStore 实例"""
        from src.agent_core.context.infrastructure.store.redis import get_warm_store
        return get_warm_store()

    async def compress_if_needed(
            self,
            messages: list["ChatMessage"],
            current_query: str = "",
            config: ContextConfig | None = None,
    ) -> CompressionResult:
        """压缩上下文（如果需要）

        Args:
            messages: 消息列表
            current_query: 当前查询
            config: 上下文配置（可选，默认使用 DEFAULT_CONTEXT_CONFIG）

        Returns:
            压缩结果
        """
        config = config or DEFAULT_CONTEXT_CONFIG

        if not config.compression_enabled or not self._compression:
            return CompressionResult(
                compressed_messages=messages,
                original_count=len(messages),
                compressed_count=len(messages),
            )

        result = await self._compression.compress(
            messages=messages,
            current_query=current_query,
            max_tokens=config.max_hot_tokens,
        )

        logger.info(
            f"上下文压缩完成 | "
            f"original: {result.original_count}, "
            f"compressed: {result.compressed_count}"
        )

        return result

    async def store_tool_result(
            self,
            conversation_id: str,
            tool_call_id: str,
            full_content: str,
            source_tool: str | None = None,
            config: ContextConfig | None = None,
    ):
        """存储工具结果到Warm存储

        使用工具特定的压缩配置生成摘要。

        Args:
            conversation_id: 会话UID
            tool_call_id: 工具调用ID
            full_content: 完整内容
            source_tool: 源工具名称
            config: 上下文配置（可选）

        Returns:
            ContentRef对象
        """
        config = config or DEFAULT_CONTEXT_CONFIG
        from src.agent_core.context.types import get_tool_compression_config

        compression_config = get_tool_compression_config(source_tool or "")
        max_summary = compression_config.get("max_summary", 600)

        if not self._warm_store:
            from src.agent_core.context.types import ContentRef, ContextTier
            summary = (
                full_content[:max_summary] + "..."
                if len(full_content) > max_summary
                else full_content
            )
            return ContentRef(
                ref_id=f"ref_{tool_call_id}",
                tier=ContextTier.WARM,
                content_type="tool_result",
                summary=summary,
            )

        import uuid
        from src.agent_core.context.types import ContentRef, ContextTier, WarmContent

        ref_id = f"ref_{tool_call_id}_{uuid.uuid4().hex[:8]}"
        key = f"{conversation_id}:{ref_id}"

        warm_content = WarmContent.create(
            content=full_content,
            content_type="tool_result",
            source_tool=source_tool,
            metadata={"tool_call_id": tool_call_id},
            build_line_index=len(full_content) > 5000,
        )
        await self._warm_store.put(key, warm_content, config.session_ttl_seconds)

        if len(full_content) <= max_summary:
            summary = full_content
        elif self._tool_summarization:
            summary = await self._tool_summarization.summarize(
                full_content, tool_name=source_tool
            )
            if len(summary) > max_summary:
                summary = summary[:max_summary] + "..."
            summary = (
                f"{summary}\n"
                f'[完整内容可通过 retrieve_context(action="get", ref_id="{ref_id}") 查询]'
            )
        else:
            summary = (
                    full_content[:max_summary]
                    + f'...\n[完整内容可通过 retrieve_context(action="get", ref_id="{ref_id}") 查询]'
            )

        return ContentRef(
            ref_id=ref_id,
            tier=ContextTier.WARM,
            content_type="tool_result",
            summary=summary,
        )

    async def resolve_ref(self, conversation_id: str, ref_id: str):
        """解析引用ID获取完整内容"""
        if not self._warm_store:
            return None
        key = f"{conversation_id}:{ref_id}"
        return await self._warm_store.get(key)

    async def list_refs(self, conversation_id: str):
        """列出会话的所有引用"""
        if not self._warm_store:
            return []
        return await self._warm_store.list_refs(conversation_id)

    async def search_refs(self, conversation_id: str, keyword: str):
        """搜索引用内容"""
        if not self._warm_store:
            return []
        return await self._warm_store.search(conversation_id, keyword)

    async def resolve_ref_content(
            self, conversation_id: str, ref_id: str
    ) -> str | None:
        """解析引用ID获取内容文本

        Args:
            conversation_id: 会话UID
            ref_id: 引用ID

        Returns:
            内容文本，不存在返回None
        """
        if not self._warm_store:
            return None
        key = f"{conversation_id}:{ref_id}"
        return await self._warm_store.get_content(key)

    async def cleanup_session(self, conversation_id: str) -> None:
        """清理会话的所有Warm存储内容

        Args:
            conversation_id: 会话UID
        """
        if not self._warm_store:
            return
        await self._warm_store.clear_session(conversation_id)

    def should_split(
            self, content: str, config: ContextConfig | None = None
    ) -> bool:
        """判断内容是否应该分流到Warm存储

        Args:
            content: 内容文本
            config: 上下文配置（可选）

        Returns:
            是否应该分流
        """
        config = config or DEFAULT_CONTEXT_CONFIG
        return len(content) > config.split_threshold

    async def store_resource(
            self,
            conversation_id: str,
            resource_id: str,
            filename: str,
            full_content: str,
            task_id: str | None = None,
            config: ContextConfig | None = None,
    ):
        """存储资源到Warm存储

        Args:
            conversation_id: 会话UID
            resource_id: 资源ID
            filename: 文件名
            full_content: 完整内容
            task_id: 任务ID
            config: 上下文配置（可选）

        Returns:
            ContentRef对象
        """
        config = config or DEFAULT_CONTEXT_CONFIG

        if not self._warm_store:
            from src.agent_core.context.types import ContentRef, ContextTier

            summary = (
                full_content[:600] + "..."
                if len(full_content) > 600
                else full_content
            )
            return ContentRef(
                ref_id=f"ref_resource_{resource_id}",
                tier=ContextTier.WARM,
                content_type="resource",
                summary=summary,
                metadata={"filename": filename, "resource_id": resource_id},
            )

        import uuid
        from src.agent_core.context.types import ContentRef, ContextTier, WarmContent

        ref_id = f"ref_resource_{resource_id}_{uuid.uuid4().hex[:8]}"
        key = f"{conversation_id}:{ref_id}"

        warm_content = WarmContent.create(
            content=full_content,
            content_type="resource",
            source_type="upload",
            filename=filename,
            metadata={"filename": filename, "resource_id": resource_id},
            build_line_index=len(full_content) > 5000,
        )
        await self._warm_store.put(key, warm_content, config.session_ttl_seconds)

        if len(full_content) <= 600:
            summary = full_content
        elif self._tool_summarization:
            summary = await self._tool_summarization.summarize(
                full_content, tool_name="resource_upload"
            )
        else:
            summary = full_content[:600] + "..."

        return ContentRef(
            ref_id=ref_id,
            tier=ContextTier.WARM,
            content_type="resource",
            summary=summary,
            metadata={"filename": filename, "resource_id": resource_id},
        )


# 全局单例
_context_service: ContextService | None = None


def get_context_service() -> ContextService:
    """获取全局 ContextService 单例

    Returns:
        ContextService 实例
    """
    global _context_service
    if _context_service is None:
        _context_service = ContextService()
    return _context_service


def init_context_service(
        compression_strategy: CompressionStrategy | None = None,
        tool_summarization_strategy: SummarizationStrategy | None = None,
) -> ContextService:
    """初始化全局 ContextService（用于应用启动）

    Args:
        compression_strategy: 压缩策略
        tool_summarization_strategy: 工具结果摘要策略

    Returns:
        ContextService 实例
    """
    global _context_service
    _context_service = ContextService(
        compression_strategy=compression_strategy,
        tool_summarization_strategy=tool_summarization_strategy,
    )
    return _context_service


# 兼容性别名
ContextManager = ContextService
