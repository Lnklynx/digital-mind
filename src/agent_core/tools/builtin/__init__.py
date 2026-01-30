"""内置工具模块"""
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from .ask_user import AskUserTool
from .context_retrieve import ContextRetrieveTool
from .kb_search import KnowledgeBaseSearchTool
from .save_to_kb import SaveToKnowledgeBaseTool
from .web_search import WebSearchTool
from .web_fetch import UrlFetchTool
from .code_execution import CodeExecutionTool
from .shell_execution import ShellExecutionTool
from .browser_use import BrowserUseTool

BUILTIN_TOOLS = [
    AskUserTool,
    ContextRetrieveTool,
    KnowledgeBaseSearchTool,
    SaveToKnowledgeBaseTool,
    WebSearchTool,
    UrlFetchTool,
    CodeExecutionTool,
    ShellExecutionTool,
    BrowserUseTool,
]

# 工具名称映射
TOOL_NAME_MAP = {
    "ask_user": AskUserTool,
    "context_retrieve": ContextRetrieveTool,
    "kb_search": KnowledgeBaseSearchTool,
    "save_to_kb": SaveToKnowledgeBaseTool,
    # "web_search": WebSearchTool,
    # "url_fetch": UrlFetchTool,
    "browser_use": BrowserUseTool,
    "code_execution": CodeExecutionTool,
    "shell_execution": ShellExecutionTool,
}


def get_builtin_tool(
        tool_name: str,
        context_service=None,
        session_id: str | None = None,
        conversation_id: str | None = None,
):
    """根据名称获取内置工具实例

    Args:
        tool_name: 工具名称
        context_service: 上下文服务（注入到需要的工具）
        session_id: 保留参数（兼容性）
        conversation_id: 会话ID（沙箱工具必需）

    Returns:
        工具实例或None
    """
    tool_class = TOOL_NAME_MAP.get(tool_name)
    if not tool_class:
        return None

    # 特殊处理需要context_service的工具
    if tool_name == "context_retrieve" and context_service:
        return tool_class(context_service)

    # 特殊处理需要sandbox的工具
    if tool_name in ["code_execution", "shell_execution", "browser_use"]:
        if conversation_id:
            return tool_class(conversation_id=conversation_id, )
        # 如果都没有，跳过这些工具
        return None

    # 其他工具不需要额外参数
    return tool_class()


__all__ = [
    "AskUserTool",
    "ContextRetrieveTool",
    "KnowledgeBaseSearchTool",
    "SaveToKnowledgeBaseTool",
    "WebSearchTool",
    "UrlFetchTool",
    "CodeExecutionTool",
    "ShellExecutionTool",
    "BrowserUseTool",
    "BUILTIN_TOOLS",
    "get_builtin_tool",
]
