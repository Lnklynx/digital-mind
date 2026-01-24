"""Tools模块

职责：工具注册、工具管理、工具执行

架构：
- agent/: 核心工具抽象
- builtin/: 内置工具
- mcp/: MCP工具集成
- application/: 应用层（ToolService）
"""

# Application exports
from .application import ToolService

__all__ = ["ToolService"]
