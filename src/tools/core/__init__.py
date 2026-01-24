"""简化的工具系统核心模块"""
from src.tools.core.tool import Tool
from src.tools.core.registry import ToolRegistry

__all__ = [
    "Tool",
    "ToolRegistry",
]
