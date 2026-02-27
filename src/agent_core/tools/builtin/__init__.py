"""内置工具模块"""
from .interaction import AskUserTool
from .search import WebSearchTool, ExaSearchTool, TavilySearchTool, YouSearchTool
from .web import WebFetchTool
from .execution import CodeExecutionTool, ShellExecutionTool, BrowserUseTool
from .file import ReadFileTool, WriteFileTool, ReadResourceTool
from .knowledge import KnowledgeBaseSearchTool, SaveToKnowledgeBaseTool
from .context import ContextRetrieveTool
from .image import ImageAnalysisTool, ImageGenerationTool

BUILTIN_TOOLS = [
    AskUserTool,
    WebSearchTool,
    ExaSearchTool,
    TavilySearchTool,
    YouSearchTool,
    KnowledgeBaseSearchTool,
    WebFetchTool,
    CodeExecutionTool,
    ShellExecutionTool,
    BrowserUseTool,
    ReadFileTool,
    WriteFileTool,
    ReadResourceTool,
    SaveToKnowledgeBaseTool,
    ContextRetrieveTool,
    ImageAnalysisTool,
    ImageGenerationTool,
]

TOOL_NAME_MAP = {cls.name: cls for cls in BUILTIN_TOOLS}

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
    "ReadResourceTool",
    "ImageAnalysisTool",
    "ImageGenerationTool",
    "BUILTIN_TOOLS",
    "TOOL_NAME_MAP",
]
