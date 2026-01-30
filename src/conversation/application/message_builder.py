"""消息构建器 - 领域服务

负责构建各种类型的消息，包括用户消息、附件引用、知识库范围等。
"""

from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class MessageBuilder:
    """消息构建器 - 领域服务

    职责：
    1. 构建用户消息（含附件、知识库范围）
    2. 构建系统消息
    3. 处理消息格式化

    特点：
    - 纯领域逻辑，无外部依赖
    - 专注于消息构建
    - 清晰表达业务含义
    """

    @staticmethod
    def build_user_message(
            user_input: str,
            attachment_ids: list[str] | None = None,
            knowledge_scope: dict | None = None,
            conversation_id: str | None = None,
            task_id: str | None = None,
    ) -> ChatMessage:
        """构建用户消息（含附件引用和知识库范围）

        Args:
            user_input: 用户输入的问题
            attachment_ids: 用户上传的附件ID列表（可选）
            knowledge_scope: 知识库检索范围配置（可选）
                - mode: 检索模式（documents/knowledge_base/all/auto）
                - kb_ids: 知识库ID列表
                - document_ids: 文档ID列表
                - filters: 元数据过滤条件
            conversation_id: 会话ID（可选）
            task_id: 任务ID（可选）

        Returns:
            ChatMessage实例
        """
        # 构建消息内容
        content_parts = [user_input]

        # 添加附件引用
        if attachment_ids:
            attachment_section = MessageBuilder._build_attachment_section(attachment_ids)
            if attachment_section:
                content_parts.append(attachment_section)

        # 添加知识库范围配置
        if knowledge_scope:
            kb_scope_section = MessageBuilder._build_knowledge_scope_section(knowledge_scope)
            if kb_scope_section:
                content_parts.append(kb_scope_section)

        # 组合内容
        content = "\n\n".join(content_parts)

        # 创建用户消息
        message = ChatMessage.user(content)

        logger.info(
            f"构建用户消息完成 | "
            f"length: {len(content)}, "
            f"has_attachments: {bool(attachment_ids)}, "
            f"has_kb_scope: {bool(knowledge_scope)}"
        )

        return message

    @staticmethod
    def _build_attachment_section(attachment_ids: list[str]) -> str:
        """构建附件引用部分

        Args:
            attachment_ids: 附件ID列表

        Returns:
            附件引用文本
        """
        if not attachment_ids:
            return ""

        lines = ["## 📎 Attached Files"]
        lines.append("The user has attached the following files for reference:")
        for idx, attachment_id in enumerate(attachment_ids, 1):
            lines.append(f"{idx}. Attachment ID: {attachment_id}")

        return "\n".join(lines)

    @staticmethod
    def _build_knowledge_scope_section(knowledge_scope: dict) -> str:
        """构建知识库范围配置部分

        将知识库检索范围配置转换为清晰的指令文本，
        告诉Agent应该在哪个范围内检索知识。

        Args:
            knowledge_scope: 知识库范围配置
                - mode: 检索模式
                - kb_ids: 知识库ID列表
                - document_ids: 文档ID列表
                - filters: 过滤条件

        Returns:
            知识库范围配置文本
        """
        if not knowledge_scope:
            return ""

        # 提取实质性内容
        kb_ids = knowledge_scope.get("kb_ids", [])
        document_ids = knowledge_scope.get("document_ids", [])
        filters = knowledge_scope.get("filters")

        # 如果没有任何实质性内容，不返回任何内容
        if not kb_ids and not document_ids and not filters:
            return ""

        lines = ["## 📚 Knowledge Retrieval Scope"]

        # 检索模式
        mode = knowledge_scope.get("mode", "auto")
        mode_descriptions = {
            "documents": "Search only in the specified documents",
            "knowledge_base": "Search in the specified knowledge bases",
            "all": "Search across all available knowledge sources",
            "auto": "Automatically determine the search scope"
        }
        mode_desc = mode_descriptions.get(mode, mode)
        lines.append(f"**Mode**: {mode} - {mode_desc}")

        # 知识库ID列表
        if kb_ids:
            lines.append(f"**Knowledge Bases**: {', '.join(kb_ids)}")

        # 文档ID列表
        if document_ids:
            lines.append(f"**Documents**: {', '.join(document_ids)}")

        # 过滤条件
        if filters:
            lines.append("**Filters**:")
            for key, value in filters.items():
                lines.append(f"  - {key}: {value}")

        return "\n".join(lines)

    @staticmethod
    def build_system_message(content: str) -> ChatMessage:
        """构建系统消息

        Args:
            content: 系统消息内容

        Returns:
            ChatMessage实例
        """
        return ChatMessage.system(content)

    @staticmethod
    def build_assistant_message(
            content: str,
            tool_calls: list | None = None,
    ) -> ChatMessage:
        """构建助手消息

        Args:
            content: 助手消息内容
            tool_calls: 工具调用列表（可选）

        Returns:
            ChatMessage实例
        """
        return ChatMessage.assistant(content, tool_calls=tool_calls)

    @staticmethod
    def build_tool_message(
            content: str,
            tool_call_id: str,
    ) -> ChatMessage:
        """构建工具消息

        Args:
            content: 工具结果内容
            tool_call_id: 工具调用ID

        Returns:
            ChatMessage实例
        """
        return ChatMessage.tool(content, tool_call_id=tool_call_id)
