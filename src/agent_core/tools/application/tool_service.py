"""工具管理服务"""
from typing import List, Optional

from sqlmodel import select

from src._infrastructure.database import async_session
from src.agent_core.tools.infrastructure.models import AgentTool, ToolType, ToolAuthType
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

# 内置工具名称（禁止用户创建同名工具）
BUILTIN_TOOL_NAMES = {"ask_user", "kb_search", "save_to_knowledge_base", "web_search", "web_fetch"}


class ToolService:
    """自定义工具服务"""

    async def get_tool_by_id(self, tool_id: str) -> Optional[AgentTool]:
        async with async_session() as db:
            stmt = select(AgentTool).where(AgentTool.tool_id == tool_id, AgentTool.is_deleted == False)
            result = await db.execute(stmt)
            return result.scalar_one_or_none()

    async def get_tool_by_name(self, user_id: str, name: str) -> Optional[AgentTool]:
        async with async_session() as db:
            stmt = select(AgentTool).where(
                AgentTool.user_id == user_id,
                AgentTool.name == name,
                AgentTool.is_deleted == False
            )
            result = await db.execute(stmt)
            return result.scalar_one_or_none()

    async def list_enabled_tools(self, user_id: str) -> List[AgentTool]:
        async with async_session() as db:
            stmt = select(AgentTool).where(
                AgentTool.user_id == user_id,
                AgentTool.is_enabled == True,
                AgentTool.is_deleted == False
            ).order_by(AgentTool.name)
            result = await db.execute(stmt)
            return list(result.scalars().all())

    async def list_all_tools(self, user_id: str) -> List[AgentTool]:
        async with async_session() as db:
            stmt = select(AgentTool).where(
                AgentTool.user_id == user_id,
                AgentTool.is_deleted == False
            ).order_by(AgentTool.name)
            result = await db.execute(stmt)
            return list(result.scalars().all())

    async def create_tool(
            self,
            user_id: str,
            name: str,
            display_name: str,
            description: str,
            tool_type: ToolType,
            input_schema: dict,
            config: dict,
            auth_type: ToolAuthType = ToolAuthType.NONE,
            auth_config: dict = None,
            response_selector: Optional[str] = None,
            is_enabled: bool = True,
            extra: dict = None,
    ) -> AgentTool:
        # 校验：禁止使用内置工具名称
        if name in BUILTIN_TOOL_NAMES:
            raise ValueError(f"工具名称 '{name}' 是系统保留名称，请使用其他名称")

        async with async_session() as db:
            stmt = select(AgentTool).where(
                AgentTool.user_id == user_id,
                AgentTool.name == name,
                AgentTool.is_deleted == False
            )
            result = await db.execute(stmt)
            if result.scalar_one_or_none():
                raise ValueError(f"工具名称 '{name}' 已存在")

            new_tool = AgentTool(
                user_id=user_id,
                name=name,
                display_name=display_name,
                description=description,
                tool_type=tool_type,
                input_schema=input_schema,
                config=config or {},
                auth_type=auth_type,
                auth_config=auth_config or {},
                response_selector=response_selector,
                is_enabled=is_enabled,
                extra=extra or {},
            )
            db.add(new_tool)
            await db.commit()
            await db.refresh(new_tool)
            logger.info(f"创建工具: {name}")
            return new_tool

    async def update_tool(
            self,
            tool_id: str,
            display_name: Optional[str] = None,
            description: Optional[str] = None,
            input_schema: Optional[dict] = None,
            config: Optional[dict] = None,
            auth_type: Optional[ToolAuthType] = None,
            auth_config: Optional[dict] = None,
            response_selector: Optional[str] = None,
            is_enabled: Optional[bool] = None,
    ) -> Optional[AgentTool]:
        async with async_session() as db:
            stmt = select(AgentTool).where(AgentTool.tool_id == tool_id, AgentTool.is_deleted == False)
            result = await db.execute(stmt)
            tool = result.scalar_one_or_none()
            if not tool:
                return None

            if display_name is not None:
                tool.display_name = display_name
            if description is not None:
                tool.description = description
            if input_schema is not None:
                tool.input_schema = input_schema
            if config is not None:
                tool.config = config
            if auth_type is not None:
                tool.auth_type = auth_type
            if auth_config is not None:
                tool.auth_config = auth_config
            if response_selector is not None:
                tool.response_selector = response_selector
            if is_enabled is not None:
                tool.is_enabled = is_enabled

            db.add(tool)
            await db.commit()
            await db.refresh(tool)
            logger.info(f"更新工具: {tool.name}")
            return tool

    async def delete_tool(self, tool_id: str) -> bool:
        async with async_session() as db:
            stmt = select(AgentTool).where(AgentTool.tool_id == tool_id, AgentTool.is_deleted == False)
            result = await db.execute(stmt)
            tool = result.scalar_one_or_none()
            if not tool:
                return False

            tool.is_deleted = True
            db.add(tool)
            await db.commit()
            logger.info(f"删除工具: {tool.name}")
            return True

    async def toggle_tool_enabled(self, tool_id: str) -> Optional[AgentTool]:
        async with async_session() as db:
            stmt = select(AgentTool).where(AgentTool.tool_id == tool_id, AgentTool.is_deleted == False)
            result = await db.execute(stmt)
            tool = result.scalar_one_or_none()
            if not tool:
                return None

            tool.is_enabled = not tool.is_enabled
            db.add(tool)
            await db.commit()
            await db.refresh(tool)
            logger.info(f"切换工具状态: {tool.name} -> {'启用' if tool.is_enabled else '禁用'}")
            return tool


# 全局唯一实例
tool_service = ToolService()
