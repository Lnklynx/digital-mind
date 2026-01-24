from src.agent_core.tools.infrastructure.models import AgentTool
from src.agent_core.tools.base import AbstractToolAdapter, ToolExecutionRequest, ToolExecutionResponse
from src.agent_core.tools.mcp.mcp_client import McpClient, SUPPORTED_TRANSPORT_TYPES
from src._shared.utils.logger import get_logger
from src._shared.utils import to_json

logger = get_logger(__name__)


class McpToolAdapter(AbstractToolAdapter):
    """
    MCP (Model Context Protocol) 工具适配器。
    支持 streamable_http / sse / http 类型的 MCP 服务。
    使用标准的 MCP Python SDK 实现。
    """

    def __init__(self):
        logger.info("McpToolAdapter 初始化完成（支持 streamable_http/sse/http）。")

    async def execute(
            self,
            tool_config: AgentTool,
            request: ToolExecutionRequest,
    ) -> ToolExecutionResponse:
        mcp_config = tool_config.config
        server_url = mcp_config.get("server_url") or mcp_config.get("url")
        mcp_tool_name = mcp_config.get("mcp_tool_name") or mcp_config.get("method")
        transport_type = (mcp_config.get("transport_type") or "streamable_http").lower()

        if not server_url or not mcp_tool_name:
            return ToolExecutionResponse(
                status="error",
                content="",
                error_message=f"MCP 工具 '{tool_config.name}' 的配置缺少 'server_url' 或 'mcp_tool_name'。",
            )

        if transport_type not in SUPPORTED_TRANSPORT_TYPES:
            return ToolExecutionResponse(
                status="error",
                content="",
                error_message=(
                    f"MCP 工具 '{tool_config.name}' 的传输类型不受支持: {transport_type}。"
                    f" 支持类型: {', '.join(SUPPORTED_TRANSPORT_TYPES)}"
                ),
            )

        # 验证 URL 协议（仅支持 HTTP/HTTPS）
        if not server_url.startswith(("http://", "https://")):
            return ToolExecutionResponse(
                status="error",
                content="",
                error_message=f"MCP 工具 '{tool_config.name}' 的 URL 必须是 HTTP/HTTPS。",
            )

        try:
            # 使用官方 MCP SDK 调用工具
            # 注意：官方 SDK 使用上下文管理器，每次调用都会创建新连接
            client = McpClient(server_url, transport_type=transport_type)

            logger.info(f"调用 MCP 工具 '{tool_config.name}' | 方法: {mcp_tool_name}, 参数: {request.arguments}")
            result = await client.call_tool(mcp_tool_name, request.arguments)

            # 使用通用对象序列化工具处理结果
            content = to_json(result, ensure_ascii=False)

            return ToolExecutionResponse(status="success", content=content)

        except Exception as e:
            logger.error(
                f"MCP 工具 '{tool_config.name}' 执行时发生错误: {e}", exc_info=True
            )
            return ToolExecutionResponse(
                status="error",
                content="",
                error_message=f"MCP 工具执行失败: {str(e)}",
            )
