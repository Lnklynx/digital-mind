"""简化的工具系统核心模块"""
from src.agent_core.tools.core.tool import Tool
from src.agent_core.tools.core.registry import (
    ToolRegistry,
    get_tool_registry,
    init_tool_registry,
    register_builtin_tools,
)

__all__ = [
    "Tool",
    "ToolRegistry",
    "get_tool_registry",
    "init_tool_registry",
    "register_builtin_tools",
]
