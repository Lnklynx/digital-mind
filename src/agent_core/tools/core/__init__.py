"""简化的工具系统核心模块"""
from src.agent_core.tools.core.tool import Tool
from src.agent_core.tools.core.registry import ToolRegistry, tool_registry

__all__ = [
    "Tool",
    "ToolRegistry",
    "tool_registry",
]
