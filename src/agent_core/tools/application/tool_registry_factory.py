"""请求级工具注册表工厂

根据 builtin_filter 和 user_id 构建包含内置工具 + 用户 MCP 工具的注册表。
"""
from src._shared.utils.logger import get_logger
from src.agent_core.tools.core.registry import ToolRegistry
from src.agent_core.tools.core.wrapper import CustomToolWrapper
from src.agent_core.tools.infrastructure.models import ToolType

logger = get_logger(__name__)


async def build_request_registry(
        builtin_filter: list[str],
        user_id: str,
) -> ToolRegistry:
    """构建请求级工具注册表

    包含：
    1. 内置工具（按 builtin_filter 过滤，空则全部）
    2. 用户启用的 MCP 工具（名称冲突时内置优先）

    Args:
        builtin_filter: 内置工具名称列表，空表示全部
        user_id: 用户ID，用于查询 MCP 工具

    Returns:
        请求级 ToolRegistry
    """
    registry = ToolRegistry(builtin_filter=builtin_filter or None)

    # 获取用户启用的 MCP 工具
    from src.agent_core.tools.application.tool_service import tool_service

    mcp_tools = await tool_service.list_enabled_tools(user_id)

    for agent_tool in mcp_tools:
        if agent_tool.tool_type != ToolType.MCP:
            continue

        if agent_tool.name in registry:
            logger.warning(
                f"MCP 工具 '{agent_tool.name}' 与内置工具同名，已跳过（内置优先）"
            )
            continue

        wrapper = CustomToolWrapper(agent_tool)
        registry.register(wrapper)
        logger.debug(f"注册 MCP 工具: {agent_tool.name}")

    return registry
