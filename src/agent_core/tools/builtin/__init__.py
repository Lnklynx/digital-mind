"""内置工具模块"""
from .ask_user import AskUserTool
from .context_retrieve import ContextRetrieveTool
from .kb_search import KnowledgeBaseSearchTool
from .save_to_kb import SaveToKnowledgeBaseTool
from .web_search import WebSearchTool
from .web_fetch import UrlFetchTool
from .code_execution import CodeExecutionTool, ShellExecutionTool

BUILTIN_TOOLS = [
    AskUserTool,
    ContextRetrieveTool,
    KnowledgeBaseSearchTool,
    SaveToKnowledgeBaseTool,
    WebSearchTool,
    UrlFetchTool,
    CodeExecutionTool,
    ShellExecutionTool,
]

# 工具名称映射
TOOL_NAME_MAP = {
    "ask_user": AskUserTool,
    "context_retrieve": ContextRetrieveTool,
    "kb_search": KnowledgeBaseSearchTool,
    "save_to_kb": SaveToKnowledgeBaseTool,
    # "web_search": WebSearchTool,
    # "url_fetch": UrlFetchTool,
    "code_execution": CodeExecutionTool,
    "shell_execution": ShellExecutionTool,
}


def get_builtin_tool(
    tool_name: str,
    context_manager=None,
    session_id: str | None = None,
    sandbox_service=None,
):
    """根据名称获取内置工具实例

    Args:
        tool_name: 工具名称
        context_manager: 上下文管理器（注入到需要的工具）
        session_id: 保留参数（兼容性）
        sandbox_service: 沙箱服务（注入到沙箱工具）

    Returns:
        工具实例或None
    """
    tool_class = TOOL_NAME_MAP.get(tool_name)
    if not tool_class:
        return None

    # 特殊处理需要context_manager的工具
    if tool_name == "context_retrieve" and context_manager:
        return tool_class(context_manager)

    # 特殊处理需要sandbox_service的工具
    if tool_name in ["code_execution", "shell_execution"] and sandbox_service:
        return tool_class(sandbox_service)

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
    "BUILTIN_TOOLS",
    "get_builtin_tool",
]
