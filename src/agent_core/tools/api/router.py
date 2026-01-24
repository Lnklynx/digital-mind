from fastapi import APIRouter, Depends, HTTPException

from src._interfaces.api.dependencies import get_tool_service, get_current_user_id
from src._interfaces.api.schemas.request import (
    ToolCreateRequest,
    ToolUpdateRequest,
    ToolInfo,
    ToolListResponse,
)
from src._shared.kernel.responses import success_response
from src.agent_core.tools.infrastructure.models import ToolType, ToolAuthType
from src.agent_core.tools.application.tool_service import ToolService
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


def _tool_to_info(tool) -> ToolInfo:
    """将数据库模型转换为 API 响应模型"""
    return ToolInfo(
        tool_uid=tool.tool_uid,
        name=tool.name,
        display_name=tool.display_name,
        description=tool.description,
        tool_type=tool.tool_type.value,
        input_schema=tool.input_schema,
        config=tool.config,
        auth_type=tool.auth_type.value,
        auth_config=tool.auth_config,
        response_selector=tool.response_selector,
        is_enabled=tool.is_enabled,
        created_at=tool.created_at,
        updated_at=tool.updated_at,
    )


@router.get("/tools/list", summary="获取工具列表", description="获取所有工具列表")
async def list_tools(
        user_id: int = Depends(get_current_user_id),
        service: ToolService = Depends(get_tool_service),
):
    """获取所有工具列表"""
    tools = await service.list_all_tools(user_id)
    items = [_tool_to_info(tool) for tool in tools]
    return success_response(data=ToolListResponse(items=items))


@router.get("/tools/{tool_uid}", summary="获取工具详情", description="根据 tool_uid 获取工具详情")
async def get_tool_detail(
        tool_uid: str,
        service: ToolService = Depends(get_tool_service),
):
    """获取指定工具的详情"""
    tool = await service.get_tool_by_uid(tool_uid)
    if not tool:
        raise HTTPException(status_code=404, detail=f"工具不存在: {tool_uid}")
    return success_response(data=_tool_to_info(tool))


@router.post("/tools", summary="创建工具", description="创建新的工具配置")
async def create_tool(
        tool_in: ToolCreateRequest,
        user_id: int = Depends(get_current_user_id),
        service: ToolService = Depends(get_tool_service),
):
    """创建新工具"""
    try:
        tool_type = ToolType(tool_in.tool_type)
        auth_type = ToolAuthType(tool_in.auth_type)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"无效的工具类型或认证类型: {e}")

    try:
        tool = await service.create_tool(
            user_id=user_id,
            name=tool_in.name,
            display_name=tool_in.display_name,
            description=tool_in.description,
            tool_type=tool_type,
            input_schema=tool_in.input_schema,
            config=tool_in.config,
            auth_type=auth_type,
            auth_config=tool_in.auth_config,
            response_selector=tool_in.response_selector,
            is_enabled=tool_in.is_enabled,
        )
        # 工具注册表会在下次请求时自动刷新
        return success_response(data=_tool_to_info(tool), message=f"工具 '{tool_in.name}' 创建成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/tools/{tool_uid}", summary="更新工具", description="更新工具配置")
async def update_tool(
        tool_uid: str,
        tool_in: ToolUpdateRequest,
        service: ToolService = Depends(get_tool_service),
):
    """更新工具配置"""
    auth_type = None
    if tool_in.auth_type:
        try:
            auth_type = ToolAuthType(tool_in.auth_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"无效的认证类型: {tool_in.auth_type}")

    try:
        tool = await service.update_tool(
            tool_uid=tool_uid,
            display_name=tool_in.display_name,
            description=tool_in.description,
            input_schema=tool_in.input_schema,
            config=tool_in.config,
            auth_type=auth_type,
            auth_config=tool_in.auth_config,
            response_selector=tool_in.response_selector,
            is_enabled=tool_in.is_enabled,
        )
        if not tool:
            raise HTTPException(status_code=404, detail=f"工具不存在: {tool_uid}")
        return success_response(data=_tool_to_info(tool), message=f"工具 '{tool.name}' 更新成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/tools/{tool_uid}", summary="删除工具", description="删除工具配置")
async def delete_tool(
        tool_uid: str,
        service: ToolService = Depends(get_tool_service),
):
    """删除工具"""
    try:
        deleted = await service.delete_tool(tool_uid)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"工具不存在: {tool_uid}")
        return success_response(message=f"工具 {tool_uid} 已成功删除")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tools/{tool_uid}/toggle", summary="切换工具状态", description="启用或禁用工具")
async def toggle_tool(
        tool_uid: str,
        service: ToolService = Depends(get_tool_service),
):
    """切换工具的启用状态"""
    tool = await service.toggle_tool_enabled(tool_uid)
    if not tool:
        raise HTTPException(status_code=404, detail=f"工具不存在: {tool_uid}")
    return success_response(
        data=_tool_to_info(tool),
        message=f"工具 '{tool.name}' 已{'启用' if tool.is_enabled else '禁用'}"
    )


@router.post("/tools/discover-mcp", summary="发现 MCP 工具", description="从 MCP 服务器发现可用工具")
async def discover_mcp(server_url: str, server_name: str = "mcp_server"):
    """
    发现 MCP 服务器上的可用工具（不创建，仅返回列表供用户选择）
    """
    from src.agent_core.tools.mcp.mcp_discovery import discover_mcp_tools

    if not server_url:
        raise HTTPException(status_code=400, detail="请提供 MCP 服务器地址")

    transport_type = "sse" if "/sse" in server_url else "streamable_http"

    try:
        tools = await discover_mcp_tools(server_name, server_url, transport_type)
        return success_response(
            data={"tools": tools, "server_url": server_url},
            message=f"发现 {len(tools)} 个工具"
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"发现工具失败: {str(e)}")


@router.post("/tools/import-mcp", summary="批量导入 MCP 工具", description="根据 MCP 服务器配置批量创建工具")
async def import_mcp_tools(
        mcp_config: dict,
        user_id: int = Depends(get_current_user_id),
        service: ToolService = Depends(get_tool_service),
):
    """
    批量导入 MCP 工具
    
    请求格式：
    {
        "mcpServers": {
            "server-name": {
                "type": "streamable_http" | "websocket",
                "url": "https://..."
            }
        }
    }
    """
    from src.agent_core.tools.mcp.mcp_discovery import discover_mcp_tools

    mcp_servers = mcp_config.get("mcpServers", {})
    if not mcp_servers:
        raise HTTPException(status_code=400, detail="配置中缺少 'mcpServers' 字段")

    created_tools = []
    errors = []

    for server_name, server_config in mcp_servers.items():
        try:
            server_type = server_config.get("type", "").lower()
            server_url = server_config.get("url")

            if not server_url:
                errors.append(f"服务器 '{server_name}' 缺少 URL")
                continue

            # 发现该 MCP 服务器的可用工具
            try:
                discovered_tools = await discover_mcp_tools(server_name, server_url, server_type)
            except Exception as e:
                error_msg = str(e)
                errors.append(f"服务器 '{server_name}' 工具发现失败: {error_msg}")
                logger.warning(f"跳过服务器 '{server_name}': {error_msg}")
                continue

            for tool_info in discovered_tools:
                try:
                    # 检查工具是否已存在
                    existing = await service.get_tool_by_name(user_id, tool_info["name"])
                    if existing:
                        errors.append(f"工具 '{tool_info['name']}' 已存在，跳过创建")
                        continue

                    # 创建工具
                    tool = await service.create_tool(
                        user_id=user_id,
                        name=tool_info["name"],
                        display_name=tool_info.get("display_name", tool_info["name"]),
                        description=tool_info.get("description", ""),
                        tool_type=ToolType.MCP,
                        input_schema=tool_info.get("input_schema", {
                            "type": "object",
                            "properties": {},
                            "required": [],
                        }),
                        config={
                            "server_url": server_url,
                            "mcp_tool_name": tool_info["method"],
                            "transport_type": server_type,
                            "server_name": server_name,
                        },
                        is_enabled=True,
                    )
                    created_tools.append(_tool_to_info(tool))
                except Exception as e:
                    errors.append(f"创建工具 '{tool_info.get('name', 'unknown')}' 失败: {str(e)}")
        except Exception as e:
            errors.append(f"处理服务器 '{server_name}' 失败: {str(e)}")

    return success_response(
        data={
            "created_count": len(created_tools),
            "created_tools": created_tools,
            "errors": errors,
        },
        message=f"成功创建 {len(created_tools)} 个工具，{len(errors)} 个错误",
    )
