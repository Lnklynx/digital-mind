"""全局工具注册表

工具定义是全局的，agent 只需要 enabled_tools: list[str] 来选择使用哪些工具。
"""
from src.agent_core.tools.core.tool import Tool
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """全局工具注册表

    职责：
    1. 注册工具
    2. 获取工具（支持按名称过滤）
    3. 转换为LangGraph可用的格式
    """

    def __init__(self):
        """初始化工具注册表"""
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """注册工具

        Args:
            tool: 工具实例
        """
        self._tools[tool.name] = tool
        logger.info(f"注册工具: {tool.name}")

    def register_class(self, tool_cls: type[Tool]) -> None:
        """注册工具类（自动实例化）

        Args:
            tool_cls: 工具类
        """
        tool = tool_cls()
        self.register(tool)

    def unregister(self, tool_name: str) -> None:
        """注销工具

        Args:
            tool_name: 工具名称
        """
        if tool_name in self._tools:
            del self._tools[tool_name]
            logger.info(f"注销工具: {tool_name}")

    def get(self, name: str) -> Tool | None:
        """获取工具

        Args:
            name: 工具名称

        Returns:
            工具实例，如果不存在则返回None
        """
        return self._tools.get(name)

    def get_all(self) -> list[Tool]:
        """获取所有工具

        Returns:
            工具列表
        """
        return list(self._tools.values())

    def get_tools(self, enabled_tools: list[str] | None = None) -> list[Tool]:
        """获取工具列表（支持按名称过滤）

        Args:
            enabled_tools: 启用的工具名称列表，None 表示获取所有工具

        Returns:
            工具列表
        """
        if enabled_tools is None:
            return list(self._tools.values())
        return [
            tool for name, tool in self._tools.items() if name in enabled_tools
        ]

    def has_tool(self, name: str) -> bool:
        """检查工具是否存在

        Args:
            name: 工具名称

        Returns:
            是否存在
        """
        return name in self._tools

    def get_tool_schemas(self, enabled_tools: list[str] | None = None) -> list[dict]:
        """获取工具的 JSON Schema（用于 LLM 调用）

        Args:
            enabled_tools: 启用的工具名称列表，None 表示获取所有工具

        Returns:
            工具 schema 列表，格式符合 OpenAI function calling 规范
        """
        tools = self.get_tools(enabled_tools)
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in tools
        ]

    def __len__(self) -> int:
        """返回工具数量"""
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        """支持 'tool_name' in registry 语法"""
        return name in self._tools


# 全局单例
_tool_registry: ToolRegistry | None = None


def get_tool_registry() -> ToolRegistry:
    """获取全局工具注册表单例

    Returns:
        ToolRegistry 实例
    """
    global _tool_registry
    if _tool_registry is None:
        _tool_registry = ToolRegistry()
    return _tool_registry


def init_tool_registry() -> ToolRegistry:
    """初始化全局工具注册表（用于应用启动）

    Returns:
        ToolRegistry 实例
    """
    global _tool_registry
    _tool_registry = ToolRegistry()
    return _tool_registry


def register_builtin_tools(registry: ToolRegistry | None = None) -> None:
    """注册所有内置工具到注册表

    Args:
        registry: 工具注册表，如果为 None 则使用全局单例
    """
    from src.agent_core.tools.builtin import TOOL_NAME_MAP, get_builtin_tool

    registry = registry or get_tool_registry()

    for tool_name in TOOL_NAME_MAP.keys():
        try:
            tool = get_builtin_tool(tool_name)
            if tool:
                registry.register(tool)
        except Exception as e:
            logger.error(f"注册内置工具失败: {tool_name} | error: {e}", exc_info=True)

    logger.info(f"内置工具注册完成 | tool_count: {len(registry)}")
