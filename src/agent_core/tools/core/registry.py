"""简化的工具注册表

移除了适配器层，简化为直接管理Tool实例。
"""
from src.agent_core.tools.core.tool import Tool
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """工具注册表 - 简化版

    职责：
    1. 注册工具
    2. 获取工具
    3. 转换为LangGraph可用的格式
    4. 注入ContextManager到需要的工具
    """

    def __init__(self, context_manager: "ContextManager | None" = None):
        """初始化工具注册表

        Args:
            context_manager: 上下文管理器（注入到需要的工具）
        """
        self._tools: dict[str, Tool] = {}
        self._context_manager = context_manager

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

    def has_tool(self, name: str) -> bool:
        """检查工具是否存在

        Args:
            name: 工具名称

        Returns:
            是否存在
        """
        return name in self._tools

    def get_tool_schemas(self) -> list[dict]:
        """获取所有工具的 JSON Schema（用于 LLM 调用）

        Returns:
            工具 schema 列表，格式符合 OpenAI function calling 规范
        """
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in self._tools.values()
        ]

    @property
    def context_manager(self) -> "ContextManager | None":
        """提供给工具访问上下文管理器

        Returns:
            上下文管理器实例
        """
        return self._context_manager

    def __len__(self) -> int:
        """返回工具数量"""
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        """支持 'tool_name' in registry 语法"""
        return name in self._tools
