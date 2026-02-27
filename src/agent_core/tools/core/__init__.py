"""简化的工具系统核心模块

Tool 与 Registry 分离导入，避免 builtin 加载时的循环依赖。
"""
from src.agent_core.tools.core.registry import ToolRegistry
from src.agent_core.tools.core.tool import Tool

__all__ = ["Tool", "ToolRegistry"]
