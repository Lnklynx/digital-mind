"""Agent配置加载器

负责从不同来源加载Agent配置：
- 数据库
- 文件
- 字典
"""
from typing import Any
from sqlalchemy import select

from src.agent_core.agent.config.schema import AgentConfig
from src.agent_core.agent.infrastructure.persistence.models import AgentConfigModel
from src._shared.kernel.exceptions import ResourceNotFoundError
from src._infrastructure.database.session import async_session


class AgentConfigLoader:
    """Agent配置加载器（内部管理 db session）"""

    @staticmethod
    async def load_by_id(agent_id: str) -> AgentConfig:
        """从数据库加载配置（通过agent_id）

        Args:
            agent_id: Agent ID

        Returns:
            AgentConfig实例
        """
        async with async_session() as db:
            stmt = select(AgentConfigModel).where(
                AgentConfigModel.agent_id == agent_id,
                AgentConfigModel.enabled == True
            )
            result = await db.execute(stmt)
            model = result.scalar_one_or_none()

            if not model:
                raise ResourceNotFoundError(f"Agent配置不存在: {agent_id}")

            return AgentConfig.from_db_model(model)

    @staticmethod
    async def load_default() -> AgentConfig:
        """加载默认配置

        Returns:
            AgentConfig实例
        """
        async with async_session() as db:
            stmt = select(AgentConfigModel).where(
                AgentConfigModel.agent_type == "default",
                AgentConfigModel.enabled == True
            ).limit(1)
            result = await db.execute(stmt)
            model = result.scalar_one_or_none()

            if not model:
                # 如果没有默认配置，返回一个硬编码的默认配置
                return AgentConfig.create_default(
                    agent_id="default",
                    name="Default Agent",
                )

            return AgentConfig.from_db_model(model)

    @staticmethod
    async def load_all(enabled_only: bool = True) -> list[AgentConfig]:
        """加载所有配置

        Args:
            enabled_only: 是否仅加载启用的配置

        Returns:
            AgentConfig列表
        """
        async with async_session() as db:
            stmt = select(AgentConfigModel)
            if enabled_only:
                stmt = stmt.where(AgentConfigModel.enabled == True)

            result = await db.execute(stmt)
            models = result.scalars().all()

            return [AgentConfig.from_db_model(model) for model in models]

    @staticmethod
    def from_dict(data: dict[str, Any]) -> AgentConfig:
        """从字典加载配置"""
        return AgentConfig(**data)

    @staticmethod
    def from_json_file(file_path: str) -> AgentConfig:
        """从JSON文件加载配置"""
        import json
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return AgentConfig(**data)

    @staticmethod
    def from_yaml_file(file_path: str) -> AgentConfig:
        """从YAML文件加载配置"""
        import yaml
        with open(file_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return AgentConfig(**data)
