"""上下文管理器

与Agent绑定的服务对象，负责管理会话上下文数据。
不同Agent可以配置不同的管理策略。
"""
from typing import TYPE_CHECKING

from src.agent_core.context.domain.compression import CompressionStrategy, CompressionResult
from src.agent_core.context.infrastructure.summarizer import ToolResultSummarizer
from src.agent_core.context.types import ContextConfig
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src._shared.domain import ChatMessage

logger = get_logger(__name__)


class ContextManager:
    """上下文管理器

    与Agent绑定的服务对象，负责管理会话上下文数据。
    不同Agent可以配置不同的管理策略。
    """

    def __init__(
            self,
            config: ContextConfig,
            compression_strategy: CompressionStrategy,
            warm_store: "WarmStore | None" = None,
            tool_summarizer: ToolResultSummarizer | None = None,
    ):
        """初始化上下文管理器

        Args:
            config: 上下文配置
            compression_strategy: 压缩策略
            warm_store: Warm存储（可选）
            tool_summarizer: 工具结果摘要器（可选）
        """
        self._config = config
        self._compression = compression_strategy
        self._warm_store = warm_store
        self._tool_summarizer = tool_summarizer

        logger.info(
            f"ContextManager初始化完成 | "
            f"max_hot_tokens: {config.max_hot_tokens}, "
            f"compression_enabled: {config.compression_enabled}"
        )

    async def compress_if_needed(
            self,
            messages: list["ChatMessage"],
            current_query: str = "",
    ) -> CompressionResult:
        """压缩上下文（如果需要）

        Args:
            messages: 消息列表
            current_query: 当前查询

        Returns:
            压缩结果
        """
        if not self._config.compression_enabled:
            # 如果未启用压缩，直接返回原消息
            from src.agent_core.context.domain.compression import CompressionResult
            return CompressionResult(
                compressed_messages=messages,
                original_count=len(messages),
                compressed_count=len(messages),
            )

        # 委托给压缩策略
        result = await self._compression.compress(
            messages=messages,
            current_query=current_query,
            max_tokens=self._config.max_hot_tokens,
        )

        logger.info(
            f"上下文压缩完成 | "
            f"original: {result.original_count}, "
            f"compressed: {result.compressed_count}"
        )

        return result

    async def compress_context(
            self,
            conversation_uid: str,
            messages: list["ChatMessage"],
            current_query: str = "",
            task_id: str | None = None,
    ):
        """压缩上下文（兼容旧接口）

        Args:
            conversation_uid: 会话UID
            messages: 消息列表
            current_query: 当前查询
            task_id: 任务ID

        Returns:
            压缩结果（旧格式）
        """
        # 调用新接口
        result = await self.compress_if_needed(messages, current_query)

        # 转换为旧格式
        from src.agent_core.context.infrastructure.compressor.base import CompressionResult as OldCompressionResult
        return OldCompressionResult(
            messages=result.compressed_messages,
            compressed_ids=[],
            summary_content=result.compression_summary,
            did_compress=result.original_count != result.compressed_count,
            context_exhausted=result.context_exhausted,
        )

    async def store_tool_result(
            self,
            conversation_uid: str,
            tool_call_id: str,
            full_content: str,
            source_tool: str | None = None,
    ):
        """存储工具结果到Warm存储

        Args:
            conversation_uid: 会话UID
            tool_call_id: 工具调用ID
            full_content: 完整内容
            source_tool: 源工具名称

        Returns:
            ContentRef对象
        """
        if not self._warm_store:
            # 如果没有warm_store，返回简单的摘要
            from src.agent_core.context.types import ContentRef, ContextTier
            summary = full_content[:300] + "..." if len(full_content) > 300 else full_content
            return ContentRef(
                ref_id=f"ref_{tool_call_id}",
                tier=ContextTier.WARM,
                content_type="tool_result",
                summary=summary,
            )

        # 使用warm_store存储
        import uuid
        from src.agent_core.context.types import ContentRef, ContextTier, WarmContent

        ref_id = f"ref_{tool_call_id}_{uuid.uuid4().hex[:8]}"
        key = f"{conversation_uid}:{ref_id}"

        warm_content = WarmContent.create(
            content=full_content,
            content_type="tool_result",
            source_tool=source_tool,
            metadata={"tool_call_id": tool_call_id},
            build_line_index=len(full_content) > 5000,
        )
        await self._warm_store.put(key, warm_content, self._config.session_ttl_seconds)

        # 生成摘要
        if len(full_content) <= 300:
            summary = full_content
        elif self._tool_summarizer:
            summary = await self._tool_summarizer.summarize(full_content, conversation_uid, None)
            summary = f"{summary}\n[完整内容可通过 context_retrieve(action=\"get\", ref_id=\"{ref_id}\") 查询]"
        else:
            summary = full_content[:300] + f"...\n[完整内容可通过 context_retrieve(action=\"get\", ref_id=\"{ref_id}\") 查询]"

        return ContentRef(
            ref_id=ref_id,
            tier=ContextTier.WARM,
            content_type="tool_result",
            summary=summary,
        )

    async def resolve_ref(self, conversation_uid: str, ref_id: str):
        """解析引用ID获取完整内容"""
        if not self._warm_store:
            return None
        key = f"{conversation_uid}:{ref_id}"
        return await self._warm_store.get(key)

    async def list_refs(self, conversation_uid: str):
        """列出会话的所有引用"""
        if not self._warm_store:
            return []
        return await self._warm_store.list_refs(conversation_uid)

    async def search_refs(self, conversation_uid: str, keyword: str):
        """搜索引用内容"""
        if not self._warm_store:
            return []
        return await self._warm_store.search(conversation_uid, keyword)

    async def resolve_ref_content(self, conversation_uid: str, ref_id: str) -> str | None:
        """解析引用ID获取内容文本

        Args:
            conversation_uid: 会话UID
            ref_id: 引用ID

        Returns:
            内容文本，不存在返回None
        """
        if not self._warm_store:
            return None
        key = f"{conversation_uid}:{ref_id}"
        return await self._warm_store.get_content(key)

    async def cleanup_session(self, conversation_uid: str) -> None:
        """清理会话的所有Warm存储内容

        Args:
            conversation_uid: 会话UID
        """
        if not self._warm_store:
            return
        await self._warm_store.clear_session(conversation_uid)

    def should_split(self, content: str) -> bool:
        """判断内容是否应该分流到Warm存储

        Args:
            content: 内容文本

        Returns:
            是否应该分流
        """
        return len(content) > self._config.split_threshold

    async def store_resource(
            self,
            conversation_uid: str,
            resource_id: str,
            filename: str,
            full_content: str,
            task_id: str | None = None,
    ):
        """存储资源到Warm存储

        Args:
            conversation_uid: 会话UID
            resource_id: 资源ID
            filename: 文件名
            full_content: 完整内容
            task_id: 任务ID

        Returns:
            ContentRef对象
        """
        if not self._warm_store:
            from src.agent_core.context.types import ContentRef, ContextTier
            summary = full_content[:300] + "..." if len(full_content) > 300 else full_content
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
        key = f"{conversation_uid}:{ref_id}"

        warm_content = WarmContent.create(
            content=full_content,
            content_type="resource",
            source_type="upload",
            filename=filename,
            metadata={"filename": filename, "resource_id": resource_id},
            build_line_index=len(full_content) > 5000,
        )
        await self._warm_store.put(key, warm_content, self._config.session_ttl_seconds)

        # 生成摘要
        if len(full_content) <= 300:
            summary = full_content
        elif self._tool_summarizer:
            summary = await self._tool_summarizer.summarize(full_content, conversation_uid, task_id)
        else:
            summary = full_content[:300] + "..."

        return ContentRef(
            ref_id=ref_id,
            tier=ContextTier.WARM,
            content_type="resource",
            summary=summary,
            metadata={"filename": filename, "resource_id": resource_id},
        )
