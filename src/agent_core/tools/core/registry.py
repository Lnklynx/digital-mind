"""全局工具注册表

工具定义是全局的，agent 只需要 enabled_tools: list[str] 来选择使用哪些工具。
"""
from src._shared.utils.logger import get_logger
from src.agent_core.tools.builtin import BUILTIN_TOOLS
from src.agent_core.tools.core.tool import Tool

logger = get_logger(__name__)


class ToolRegistry:
    """全局工具注册表

    职责：
    1. 注册工具
    2. 获取工具（支持按名称过滤）
    3. 转换为LangGraph可用的格式

    支持两种初始化方式：
    - 无参：注册全部内置工具（全局单例用）
    - builtin_filter：仅注册指定名称的内置工具（请求级用，空列表表示全部）
    """

    def __init__(self, builtin_filter: list[str] | None = None):
        """初始化工具注册表

        Args:
            builtin_filter: 内置工具名称列表，None 或空表示全部；非空则仅注册列表中的工具
        """
        self._tools: dict[str, Tool] = {}
        if builtin_filter is None or len(builtin_filter) == 0:
            for tool_cls in BUILTIN_TOOLS:
                tool = tool_cls()
                self._tools[tool.name] = tool
        else:
            name_to_cls = {tool_cls.name: tool_cls for tool_cls in BUILTIN_TOOLS}
            for name in builtin_filter:
                if name in name_to_cls:
                    tool = name_to_cls[name]()
                    self._tools[tool.name] = tool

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
