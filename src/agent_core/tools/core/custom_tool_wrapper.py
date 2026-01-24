"""自定义工具包装器

将数据库中的 AgentTool 包装为 Tool 接口，使其可以注册到 ToolRegistry。
"""
from typing import Any

from src.agent_core.tools.infrastructure.models import AgentTool, ToolType
from src.agent_core.tools.base import ToolExecutionRequest, ToolExecutionResponse
from src.agent_core.tools.context import ToolResult
from src.agent_core.tools.core.tool import Tool
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class CustomToolWrapper(Tool):
    """自定义工具包装器

    将 AgentTool（数据库模型）包装为 Tool 接口。
    根据工具类型（API/MCP）使用对应的适配器执行。
    """

    def __init__(self, agent_tool: AgentTool):
        """初始化包装器

        Args:
            agent_tool: 数据库中的工具配置
        """
        self._agent_tool = agent_tool
        self._adapter = self._create_adapter()

    @property
    def name(self) -> str:
        return self._agent_tool.name

    @property
    def description(self) -> str:
        return self._agent_tool.description

    @property
    def parameters(self) -> dict[str, Any]:
        """返回标准 JSON Schema 格式"""
        return self._agent_tool.input_schema

    @property
    def category(self) -> str:
        return "custom"

    def _create_adapter(self):
        """根据工具类型创建对应的适配器"""
        tool_type = self._agent_tool.tool_type

        if tool_type == ToolType.API:
            from src.agent_core.tools.adapter.http_tool_adapter import HttpToolAdapter
            return HttpToolAdapter()
        elif tool_type == ToolType.MCP:
            from src.agent_core.tools.adapter.mcp_tool_adapter import McpToolAdapter
            return McpToolAdapter()
        else:
            logger.warning(f"不支持的工具类型: {tool_type}")
            return None

    async def execute(self, **kwargs) -> ToolResult:
        """执行工具

        Args:
            **kwargs: 工具参数

        Returns:
            ToolResult对象
        """
        # 过滤掉内部参数，只保留工具实际需要的参数
        kwargs.pop("ctx", None)

        if not self._adapter:
            return ToolResult(output=f"错误: 工具类型 '{self._agent_tool.tool_type}' 不支持")

        request = ToolExecutionRequest(
            tool_name=self.name,
            arguments=kwargs,
        )

        try:
            response: ToolExecutionResponse = await self._adapter.execute(
                self._agent_tool,
                request,
            )

            if response.status == "success":
                return ToolResult(output=response.content or "")
            else:
                return ToolResult(output=f"工具执行失败: {response.error_message}")

        except Exception as e:
            logger.error(f"执行自定义工具失败: {self.name} | error: {e}", exc_info=True)
            return ToolResult(output=f"工具执行异常: {str(e)}")
