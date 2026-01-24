"""内置工具模块"""
from .ask_user import AskUserTool
from .context_retrieve import ContextRetrieveTool
from .kb_search import KnowledgeBaseSearchTool
from .save_to_kb import SaveToKnowledgeBaseTool
from .web_search import WebSearchTool
from .web_fetch import UrlFetchTool
from src.cowork.tools.remote_bash import RemoteBashTool
from src.cowork.tools.remote_file import RemoteFileTool

BUILTIN_TOOLS = [
    AskUserTool,
    ContextRetrieveTool,
    KnowledgeBaseSearchTool,
    SaveToKnowledgeBaseTool,
    WebSearchTool,
    UrlFetchTool,
]

# 工具名称映射
TOOL_NAME_MAP = {
    "ask_user": AskUserTool,
    "context_retrieve": ContextRetrieveTool,
    "kb_search": KnowledgeBaseSearchTool,
    "save_to_kb": SaveToKnowledgeBaseTool,
    # "web_search": WebSearchTool,
    # "url_fetch": UrlFetchTool,
}


def get_builtin_tool(tool_name: str, context_manager=None, session_id: str | None = None):
    """根据名称获取内置工具实例

    Args:
        tool_name: 工具名称
        context_manager: 上下文管理器（注入到需要的工具）
        session_id: Cowork session ID（注入到 Cowork 工具）

    Returns:
        工具实例或None
    """
    tool_class = TOOL_NAME_MAP.get(tool_name)
    if not tool_class:
        # 检查是否是 Cowork 工具
        if tool_name == "remote_bash" and session_id:
            return RemoteBashTool(session_id)
        elif tool_name == "remote_file" and session_id:
            return RemoteFileTool(session_id)
        return None

    # 特殊处理需要context_manager的工具
    if tool_name == "context_retrieve" and context_manager:
        return tool_class(context_manager)

    # 其他工具不需要context_manager
    return tool_class()


__all__ = [
    "AskUserTool",
    "ContextRetrieveTool",
    "KnowledgeBaseSearchTool",
    "SaveToKnowledgeBaseTool",
    "WebSearchTool",
    "UrlFetchTool",
    "RemoteBashTool",
    "RemoteFileTool",
    "BUILTIN_TOOLS",
    "get_builtin_tool",
]
