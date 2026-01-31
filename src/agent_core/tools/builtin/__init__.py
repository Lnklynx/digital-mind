"""内置工具模块"""
from .ask_user import AskUserTool
from .context_retrieve import ContextRetrieveTool
from .kb_search import KnowledgeBaseSearchTool
from .save_to_kb import SaveToKnowledgeBaseTool
from .web_search import WebSearchTool
from .web_fetch import WebFetchTool
from .code_execution import CodeExecutionTool
from .shell_execution import ShellExecutionTool
from .browser_use import BrowserUseTool
from .exa_search import ExaSearchTool
from .tavily_search import TavilySearchTool
from .you_search import YouSearchTool
from .file_read import ReadFileTool
from .file_write import WriteFileTool
from .file_list import ListFilesTool
from .file_delete import DeleteFileTool
from .image_analysis import ImageAnalysisTool
from .image_generation import ImageGenerationTool

# ============================================================================
# 交互类工具 (Interaction Tools)
# ============================================================================
INTERACTION_TOOLS = [
    AskUserTool,
]

# ============================================================================
# 搜索类工具 (Search Tools)
# ============================================================================
SEARCH_TOOLS = [
    WebSearchTool,           # search_web - 传统搜索
    ExaSearchTool,           # search_exa - 神经搜索
    TavilySearchTool,        # search_tavily - AI 答案搜索
    YouSearchTool,           # search_you - 统一搜索
    KnowledgeBaseSearchTool, # search_kb - 知识库搜索
]

# ============================================================================
# 网络类工具 (Web Tools)
# ============================================================================
WEB_TOOLS = [
    WebFetchTool,  # fetch_url - 获取 URL 内容
]

# ============================================================================
# 执行类工具 (Execution Tools)
# ============================================================================
EXECUTION_TOOLS = [
    CodeExecutionTool,   # execute_code - Python 代码执行
    ShellExecutionTool,  # execute_shell - Shell 命令执行
    BrowserUseTool,      # automate_browser - 浏览器自动化
]

# ============================================================================
# 文件操作类工具 (File Operation Tools)
# ============================================================================
FILE_TOOLS = [
    ReadFileTool,    # read_file - 读取文件
    WriteFileTool,   # write_file - 写入文件
    ListFilesTool,   # list_files - 列出文件
    DeleteFileTool,  # delete_file - 删除文件
]

# ============================================================================
# 知识库类工具 (Knowledge Base Tools)
# ============================================================================
KNOWLEDGE_BASE_TOOLS = [
    KnowledgeBaseSearchTool,  # search_kb - 搜索知识库
    SaveToKnowledgeBaseTool,  # save_to_kb - 保存到知识库
]

# ============================================================================
# 上下文类工具 (Context Tools)
# ============================================================================
CONTEXT_TOOLS = [
    ContextRetrieveTool,  # retrieve_context - 检索外部上下文
]

# ============================================================================
# 图像类工具 (Image Tools)
# ============================================================================
IMAGE_TOOLS = [
    ImageAnalysisTool,    # analyze_image - 图像分析/识图
    ImageGenerationTool,  # generate_image - 图像生成/生图
]

# 所有工具
BUILTIN_TOOLS = (
    INTERACTION_TOOLS +
    SEARCH_TOOLS +
    WEB_TOOLS +
    EXECUTION_TOOLS +
    FILE_TOOLS +
    KNOWLEDGE_BASE_TOOLS +
    CONTEXT_TOOLS +
    IMAGE_TOOLS
)

# 工具名称映射（使用新名称）
TOOL_NAME_MAP = {
    # 交互类
    "ask_user": AskUserTool,

    # 搜索类
    "search_web": WebSearchTool,
    "search_exa": ExaSearchTool,
    "search_tavily": TavilySearchTool,
    "search_you": YouSearchTool,
    "search_kb": KnowledgeBaseSearchTool,

    # 网络类
    "fetch_url": WebFetchTool,

    # 执行类
    "execute_code": CodeExecutionTool,
    "execute_shell": ShellExecutionTool,
    "automate_browser": BrowserUseTool,

    # 文件操作类
    "read_file": ReadFileTool,
    "write_file": WriteFileTool,
    "list_files": ListFilesTool,
    "delete_file": DeleteFileTool,

    # 知识库类
    "save_to_kb": SaveToKnowledgeBaseTool,

    # 上下文类
    "retrieve_context": ContextRetrieveTool,

    # 图像类
    "analyze_image": ImageAnalysisTool,
    "generate_image": ImageGenerationTool,
}


def get_builtin_tool(
        tool_name: str,
        context_service=None,
        conversation_id: str | None = None,
):
    """根据名称获取内置工具实例

    Args:
        tool_name: 工具名称（使用新的命名规范）
        context_service: 上下文服务（注入到需要的工具）
        conversation_id: 会话ID（沙箱工具必需）

    Returns:
        工具实例或None
    """
    tool_class = TOOL_NAME_MAP.get(tool_name)
    if not tool_class:
        return None

    # 特殊处理需要context_service的工具
    if tool_name == "retrieve_context" and context_service:
        return tool_class(context_service)

    # 特殊处理需要sandbox的工具
    if tool_name in ["execute_code", "execute_shell", "automate_browser", "read_file", "write_file", "list_files", "delete_file"]:
        if conversation_id:
            return tool_class(conversation_id=conversation_id)
        return None

    # 其他工具不需要额外参数
    return tool_class()


__all__ = [
    "AskUserTool",
    "ContextRetrieveTool",
    "KnowledgeBaseSearchTool",
    "SaveToKnowledgeBaseTool",
    "WebSearchTool",
    "WebFetchTool",
    "CodeExecutionTool",
    "ShellExecutionTool",
    "BrowserUseTool",
    "ExaSearchTool",
    "TavilySearchTool",
    "YouSearchTool",
    "ReadFileTool",
    "WriteFileTool",
    "ListFilesTool",
    "DeleteFileTool",
    "ImageAnalysisTool",
    "ImageGenerationTool",
    "BUILTIN_TOOLS",
    "INTERACTION_TOOLS",
    "SEARCH_TOOLS",
    "WEB_TOOLS",
    "EXECUTION_TOOLS",
    "FILE_TOOLS",
    "KNOWLEDGE_BASE_TOOLS",
    "CONTEXT_TOOLS",
    "IMAGE_TOOLS",
    "TOOL_NAME_MAP",
    "get_builtin_tool",
]
