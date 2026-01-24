"""ResourceContextBuilder - 资源上下文构建器领域服务

封装资源上下文构建的业务规则，将资源内容转换为LLM可用的上下文。
"""
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.resource.infrastructure.persistence.models import Resource
    from src.context.application.context_service import ContextManager

logger = get_logger(__name__)


@dataclass
class ResourceContextConfig:
    """资源上下文配置

    Attributes:
        split_threshold: 分流阈值（字符数），超过此值的文档存入Warm Context
        enable_warm_storage: 是否启用Warm存储
        max_inline_size: 最大内联大小（字符数）
    """
    split_threshold: int = 1000
    enable_warm_storage: bool = True
    max_inline_size: int = 5000


@dataclass
class ResourceContextItem:
    """单个资源的上下文项

    Attributes:
        resource_uid: 资源UID
        filename: 文件名
        content: 内容（如果是内联的）
        ref_id: 引用ID（如果存储在Warm Context）
        summary: 摘要（如果存储在Warm Context）
        error: 错误信息（如果处理失败）
        is_inline: 是否内联
        content_type: 内容类型
    """
    resource_uid: str
    filename: str
    content: str | None = None
    ref_id: str | None = None
    summary: str | None = None
    error: str | None = None
    is_inline: bool = True
    content_type: str = "unknown"

    def format_for_context(self) -> str:
        """格式化为上下文字符串

        Returns:
            格式化的字符串
        """
        if self.error:
            return f"[文档: {self.filename}] (处理失败: {self.error})"

        if self.is_inline and self.content:
            return f"[文档: {self.filename}]\n{self.content}"

        if not self.is_inline and self.ref_id and self.summary:
            return (
                f"[文档: {self.filename}]\n"
                f"摘要: {self.summary}\n"
                f"引用: {self.ref_id} (如需完整内容，使用 context_retrieve 工具获取)"
            )

        return f"[文档: {self.filename}] (内容为空)"


@dataclass
class ResourceContext:
    """资源上下文

    封装构建的资源上下文信息。

    Attributes:
        items: 资源上下文项列表
        total_resources: 资源总数
        inline_count: 内联资源数
        warm_count: Warm存储资源数
        error_count: 错误资源数
    """
    items: list[ResourceContextItem]

    @property
    def total_resources(self) -> int:
        """资源总数"""
        return len(self.items)

    @property
    def inline_count(self) -> int:
        """内联资源数"""
        return sum(1 for item in self.items if item.is_inline and not item.error)

    @property
    def warm_count(self) -> int:
        """Warm存储资源数"""
        return sum(1 for item in self.items if not item.is_inline and not item.error)

    @property
    def error_count(self) -> int:
        """错误资源数"""
        return sum(1 for item in self.items if item.error)

    def format(self) -> str:
        """格式化为完整的上下文字符串

        Returns:
            格式化的字符串
        """
        if not self.items:
            return ""

        parts = [item.format_for_context() for item in self.items]
        return "\n\n".join(parts)

    def is_empty(self) -> bool:
        """是否为空

        Returns:
            是否为空
        """
        return len(self.items) == 0


class ResourceContextBuilder:
    """资源上下文构建器 - 领域服务

    职责：
    1. 根据资源类型和大小决定存储策略（Hot Context vs Warm Context）
    2. 处理文档内容提取
    3. 格式化资源上下文字符串
    4. 协调Warm存储服务

    业务规则：
    - 小文档（< split_threshold）：直接注入Hot Context
    - 大文档（> split_threshold）：存入Warm Context，摘要+引用注入Hot Context
    - 图片：暂不支持解析
    - 错误处理：解析失败的资源标记为错误但不影响其他资源
    """

    def __init__(
        self,
        config: ResourceContextConfig | None = None,
    ):
        """初始化构建器

        Args:
            config: 资源上下文配置
        """
        self._config = config or ResourceContextConfig()

    async def build(
        self,
        resources: list["Resource"],
        conversation_uid: str,
        task_id: str,
        context_service: "ContextManager | None" = None,
        document_extractor=None,
    ) -> ResourceContext:
        """构建资源上下文

        Args:
            resources: 资源列表
            conversation_uid: 会话UID
            task_id: 任务ID
            context_service: 上下文服务（用于Warm存储）
            document_extractor: 文档提取器（可选，用于提取文档内容）

        Returns:
            资源上下文
        """
        if not resources:
            return ResourceContext(items=[])

        items = []
        for resource in resources:
            item = await self._process_resource(
                resource=resource,
                conversation_uid=conversation_uid,
                task_id=task_id,
                context_service=context_service,
                document_extractor=document_extractor,
            )
            items.append(item)

        logger.info(
            f"资源上下文构建完成 | "
            f"total: {len(items)}, inline: {sum(1 for i in items if i.is_inline)}, "
            f"warm: {sum(1 for i in items if not i.is_inline)}, "
            f"errors: {sum(1 for i in items if i.error)}"
        )

        return ResourceContext(items=items)

    async def _process_resource(
        self,
        resource: "Resource",
        conversation_uid: str,
        task_id: str,
        context_service: "ContextManager | None",
        document_extractor,
    ) -> ResourceContextItem:
        """处理单个资源

        Args:
            resource: 资源对象
            conversation_uid: 会话UID
            task_id: 任务ID
            context_service: 上下文服务
            document_extractor: 文档提取器

        Returns:
            资源上下文项
        """
        from src.resource.infrastructure.persistence.models import ResourceType

        # 1. 处理图片
        if resource.resource_type == ResourceType.IMAGE:
            return ResourceContextItem(
                resource_uid=resource.resource_uid,
                filename=resource.filename,
                error="暂不支持图片解析",
                is_inline=True,
                content_type="image",
            )

        # 2. 处理文档
        if resource.resource_type == ResourceType.DOCUMENT:
            try:
                # 提取文档内容
                content = self._extract_document_content(
                    resource, document_extractor
                )

                # 根据大小决定存储策略
                should_inline = self._should_inline(content)

                if should_inline:
                    # 小文档：直接内联
                    logger.info(
                        f"小文档直接注入 | filename: {resource.filename}, "
                        f"size: {len(content)}"
                    )
                    return ResourceContextItem(
                        resource_uid=resource.resource_uid,
                        filename=resource.filename,
                        content=content,
                        is_inline=True,
                        content_type="document",
                    )
                else:
                    # 大文档：存入Warm Context
                    if context_service and self._config.enable_warm_storage:
                        return await self._store_in_warm_context(
                            resource=resource,
                            content=content,
                            conversation_uid=conversation_uid,
                            context_service=context_service,
                        )
                    else:
                        # 如果没有Warm存储，截断内容
                        truncated = content[:self._config.split_threshold]
                        logger.warning(
                            f"无Warm存储，截断内容 | filename: {resource.filename}, "
                            f"original: {len(content)}, truncated: {len(truncated)}"
                        )
                        return ResourceContextItem(
                            resource_uid=resource.resource_uid,
                            filename=resource.filename,
                            content=f"{truncated}\n\n[内容已截断...]",
                            is_inline=True,
                            content_type="document",
                        )

            except Exception as e:
                logger.warning(
                    f"文档处理失败 | filename: {resource.filename}, error: {e}"
                )
                return ResourceContextItem(
                    resource_uid=resource.resource_uid,
                    filename=resource.filename,
                    error=str(e),
                    is_inline=True,
                    content_type="document",
                )

        # 3. 其他类型
        return ResourceContextItem(
            resource_uid=resource.resource_uid,
            filename=resource.filename,
            content=f"[附件: {resource.filename}] ({resource.content_type})",
            is_inline=True,
            content_type=resource.content_type or "unknown",
        )

    def _extract_document_content(
        self, resource: "Resource", document_extractor
    ) -> str:
        """提取文档内容

        Args:
            resource: 资源对象
            document_extractor: 文档提取器

        Returns:
            提取的文本内容
        """
        # 1. 优先使用已提取的文本
        if hasattr(resource, "extracted_text") and resource.extracted_text:
            return resource.extracted_text

        # 2. 使用文档提取器实时解析
        if document_extractor:
            return document_extractor(resource)

        # 3. 降级：返回空内容
        logger.warning(f"无法提取文档内容 | filename: {resource.filename}")
        return f"[无法提取文档内容: {resource.filename}]"

    def _should_inline(self, content: str) -> bool:
        """判断是否应该内联

        业务规则：内容长度小于split_threshold时内联

        Args:
            content: 内容

        Returns:
            是否应该内联
        """
        return len(content) <= self._config.split_threshold

    async def _store_in_warm_context(
        self,
        resource: "Resource",
        content: str,
        conversation_uid: str,
        context_service: "ContextManager",
    ) -> ResourceContextItem:
        """将大文档存入Warm Context

        Args:
            resource: 资源对象
            content: 文档内容
            conversation_uid: 会话UID
            context_service: 上下文服务

        Returns:
            资源上下文项（包含引用）
        """
        try:
            # 存储到Warm Context
            ref = await context_service.store_tool_result(
                conversation_uid=conversation_uid,
                tool_call_id=f"resource_{resource.resource_uid}",
                full_content=content,
                source_tool="resource_upload",
            )

            logger.info(
                f"大文档已存入Warm Context | "
                f"filename: {resource.filename}, "
                f"size: {len(content)}, "
                f"ref_id: {ref.ref_id}"
            )

            return ResourceContextItem(
                resource_uid=resource.resource_uid,
                filename=resource.filename,
                ref_id=ref.ref_id,
                summary=ref.summary,
                is_inline=False,
                content_type="document",
            )

        except Exception as e:
            logger.error(
                f"存储到Warm Context失败 | filename: {resource.filename}, error: {e}",
                exc_info=True,
            )
            # 降级：截断内容
            truncated = content[:self._config.split_threshold]
            return ResourceContextItem(
                resource_uid=resource.resource_uid,
                filename=resource.filename,
                content=f"{truncated}\n\n[内容已截断，Warm存储失败]",
                is_inline=True,
                content_type="document",
            )
