"""Warm Context 服务

存储大型内容到 Warm 层，提供摘要放入主上下文，完整内容按需检索。
"""
import uuid
from src.agent_core.context.domain.compression import (
    CompressionStrategy,
    ToolResultCompressionStrategy,
)
from src.agent_core.context.types import (
    ContextConfig,
    ContentRef,
    ContextTier,
    WarmContent,
    get_tool_compression_config,
    DEFAULT_COMPRESSION_CONFIG,
)
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_MODEL = "qwen3.5-plus"


class WarmContextService:
    """Warm Context 服务

    存储超过阈值的大型内容到 Warm 层，
    返回摘要供主上下文使用，完整内容按需检索。
    """

    def __init__(self, compression: CompressionStrategy | None = None):
        self._compression = compression or ToolResultCompressionStrategy()

    @property
    def _warm_store(self):
        """获取 Warm 存储后端"""
        from src.agent_core.context.infrastructure.store.redis import get_warm_store
        return get_warm_store()

    async def store(
            self,
            conversation_id: str,
            ref_id_prefix: str,
            content: str,
            content_type: str,
            source: str | None = None,
            metadata: dict | None = None,
            config: ContextConfig | None = None,
    ) -> ContentRef:
        """存储内容并返回引用

        Args:
            conversation_id: 会话ID
            ref_id_prefix: 引用ID前缀（如 tool_call_id 或 resource_id）
            content: 完整内容
            content_type: 内容类型（tool_result / resource）
            source: 来源标识（工具名或 upload）
            metadata: 元数据
            config: 上下文配置

        Returns:
            内容引用，包含摘要
        """
        config = config or ContextConfig()
        metadata = metadata or {}

        compression_config = (
            get_tool_compression_config(source or "")
            if content_type == "tool_result"
            else DEFAULT_COMPRESSION_CONFIG
        )
        max_output = compression_config.get("max_output", 600)

        # 无后端存储时，直接返回截断摘要
        if not self._warm_store:
            return self._create_fallback_ref(
                ref_id_prefix, content, content_type, max_output, metadata
            )

        # 生成引用ID和存储键
        ref_id = f"ref_{ref_id_prefix}_{uuid.uuid4().hex[:8]}"
        key = f"{conversation_id}:{ref_id}"

        # 创建 WarmContent 并存储
        warm_content = WarmContent.create(
            content=content,
            content_type=content_type,
            source_type=self._infer_source_type(source),
            source_tool=source if content_type == "tool_result" else None,
            filename=metadata.get("filename"),
            metadata=metadata,
            build_line_index=len(content) > 5000,
        )
        await self._warm_store.put(key, warm_content, config.session_ttl_seconds)

        # 生成摘要
        summary = await self._generate_summary(
            content, source, max_output, ref_id, config
        )

        return ContentRef(
            ref_id=ref_id,
            tier=ContextTier.WARM,
            content_type=content_type,
            summary=summary,
            metadata=metadata,
        )

    async def get(self, conversation_id: str, ref_id: str) -> WarmContent | None:
        """获取完整内容"""
        if not self._warm_store:
            return None
        key = f"{conversation_id}:{ref_id}"
        return await self._warm_store.get(key)

    async def list(self, conversation_id: str) -> list[tuple[str, WarmContent]]:
        """列出会话的所有存储内容"""
        if not self._warm_store:
            return []
        return await self._warm_store.list_refs(conversation_id)

    async def search(self, conversation_id: str, keyword: str) -> list:
        """搜索内容"""
        if not self._warm_store:
            return []
        return await self._warm_store.search(conversation_id, keyword)

    async def clear(self, conversation_id: str) -> None:
        """清理会话的所有存储内容"""
        if not self._warm_store:
            return
        await self._warm_store.clear_session(conversation_id)

    # ==================== 私有方法 ====================

    def _create_fallback_ref(
            self,
            ref_id_prefix: str,
            content: str,
            content_type: str,
            max_output: int,
            metadata: dict,
    ) -> ContentRef:
        """创建降级引用（无后端存储时）"""
        summary = content[:max_output] + "..." if len(content) > max_output else content
        return ContentRef(
            ref_id=f"ref_{ref_id_prefix}",
            tier=ContextTier.WARM,
            content_type=content_type,
            summary=summary,
            metadata=metadata,
        )

    async def _generate_summary(
            self,
            content: str,
            source: str | None,
            max_output: int,
            ref_id: str,
            config: ContextConfig,
    ) -> str:
        """生成内容摘要"""
        if len(content) <= max_output:
            return content

        if self._compression:
            model = config.model or DEFAULT_MODEL
            summary = await self._compression.compress(
                content, tool_name=source, model=model
            )
            if len(summary) > max_output:
                summary = summary[:max_output] + "..."
        else:
            summary = content[:max_output] + "..."

        return (
            f"{summary}\n"
            f'[完整内容可通过 retrieve_context(action="get", ref_id="{ref_id}") 查询]'
        )

    @staticmethod
    def _infer_source_type(source: str | None) -> str | None:
        """推断来源类型"""
        if not source:
            return None
        if source == "upload":
            return "upload"
        source_map = {
            "web_fetch": "web",
            "search_web": "web",
            "file_read": "file",
            "shell": "shell",
            "python": "shell",
            "http_request": "api",
        }
        return source_map.get(source)
