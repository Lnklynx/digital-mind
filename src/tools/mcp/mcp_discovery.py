"""
MCP 工具发现模块：从 MCP 服务器自动发现可用工具
支持 streamable_http / sse / http 传输类型
"""
from typing import List, Dict, Any
from .mcp_client import McpClient, SUPPORTED_TRANSPORT_TYPES
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


async def discover_mcp_tools(server_name: str, server_url: str, transport_type: str = "streamable_http") -> List[Dict[str, Any]]:
    """
    从 MCP 服务器发现可用工具
    
    Args:
        server_name: MCP 服务器名称
        server_url: MCP 服务器 URL（必须是 HTTP/HTTPS）
        transport_type: 传输类型（支持 "streamable_http"、"sse"、"http"）
    
    Returns:
        工具列表，每个工具包含 name, method, description, input_schema 等信息
    """
    # 验证传输类型
    if transport_type not in SUPPORTED_TRANSPORT_TYPES:
        raise ValueError(
            f"不支持的传输类型: {transport_type}。仅支持 {', '.join(SUPPORTED_TRANSPORT_TYPES)}"
        )

    # 验证 URL 协议
    if not server_url.startswith(("http://", "https://")):
        raise ValueError(f"MCP 服务必须使用 HTTP/HTTPS URL，当前: {server_url}")

    client = None
    try:
        # 1. 创建 MCP 客户端
        client = McpClient(server_url, transport_type=transport_type)

        # 2. 初始化 MCP 连接
        logger.info(f"正在初始化 MCP 服务器 '{server_name}'...")
        init_result = await client.initialize()
        logger.debug(f"Initialize 响应: {init_result}")

        # 3. 列出可用工具
        logger.info(f"正在发现 MCP 服务器 '{server_name}' 的工具...")
        tools = await client.list_tools()
        logger.info(f"从 MCP 服务器 '{server_name}' 发现 {len(tools)} 个工具")

        # 4. 转换为标准格式
        discovered_tools = []
        for tool in tools:
            tool_name = tool.get("name", "")
            if not tool_name:
                continue

            # 提取工具描述信息
            tool_description = tool.get("description", {})
            if isinstance(tool_description, str):
                description_text = tool_description
                display_name = tool_name
            else:
                description_text = tool_description.get("description", "")
                display_name = tool_description.get("name", tool_name)

            discovered_tools.append({
                "name": tool_name,  # 直接使用原始名称
                "method": tool_name,
                "display_name": display_name,
                "description": description_text,
                "input_schema": tool.get("inputSchema", {
                    "type": "object",
                    "properties": {},
                    "required": [],
                }),
            })

        return discovered_tools

    except Exception as e:
        logger.error(f"发现 MCP 工具失败 '{server_name}': {e}", exc_info=True)
        raise Exception(f"发现 MCP 工具失败: {str(e)}")
    finally:
        if client:
            await client.close()
