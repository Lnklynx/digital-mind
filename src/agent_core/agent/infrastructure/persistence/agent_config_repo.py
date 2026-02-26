"""AgentConfigRepository 实现

实现 AgentConfigRepository 接口，提供数据库访问功能。
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import select

from src.agent_core.agent.config.schema import AgentConfig
from src.agent_core.agent.domain.agent_config_repo import AgentConfigRepository
from src.agent_core.agent.infrastructure.persistence.models import AgentConfigModel
from src._infrastructure.database.session import async_session
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class AgentConfigRepositoryImpl(AgentConfigRepository):
    """Agent配置仓储实现

    职责：
    - 实现 AgentConfigRepository 接口
    - AgentConfig <-> AgentConfigModel 转换
    - 数据库访问逻辑
    """

    async def find_by_id(self, agent_id: str) -> Optional[AgentConfig]:
        """根据agent_id查找配置"""
        async with async_session() as db:
            stmt = select(AgentConfigModel).where(
                AgentConfigModel.agent_id == agent_id,
                AgentConfigModel.enabled == True,  # noqa: E712
            )
            result = await db.execute(stmt)
            model = result.scalar_one_or_none()

            if not model:
                logger.debug(f"Agent配置不存在 | agent_id: {agent_id}")
                return None

            logger.info(f"加载Agent配置成功 | agent_id: {agent_id}")
            return AgentConfig.from_db_model(model)

    async def find_default(self) -> Optional[AgentConfig]:
        """查找默认配置"""
        async with async_session() as db:
            stmt = (
                select(AgentConfigModel)
                .where(
                    AgentConfigModel.agent_type == "default",
                    AgentConfigModel.enabled == True,  # noqa: E712
                )
                .limit(1)
            )
            result = await db.execute(stmt)
            model = result.scalar_one_or_none()

            if not model:
                logger.debug("默认Agent配置不存在")
                return None

            logger.info("加载默认Agent配置成功")
            return AgentConfig.from_db_model(model)

    async def find_all(self, enabled_only: bool = True) -> list[AgentConfig]:
        """查找所有配置"""
        async with async_session() as db:
            stmt = select(AgentConfigModel)
            if enabled_only:
                stmt = stmt.where(AgentConfigModel.enabled == True)  # noqa: E712

            result = await db.execute(stmt)
            models = result.scalars().all()

            configs = [AgentConfig.from_db_model(model) for model in models]

            logger.info(
                f"查询Agent配置列表 | enabled_only: {enabled_only}, count: {len(configs)}"
            )

            return configs

    async def save(self, config: AgentConfig) -> AgentConfig:
        """保存配置（创建或更新）"""
        async with async_session() as db:
            # 查找是否已存在
            result = await db.execute(
                select(AgentConfigModel).where(
                    AgentConfigModel.agent_id == config.agent_id
                )
            )
            existing = result.scalar_one_or_none()

            if existing:
                # 更新现有配置
                existing.name = config.name
                existing.description = config.description
                existing.agent_type = config.agent_type
                existing.llm_config = config.llm_config.model_dump()
                existing.builtin_tools = config.builtin_tools
                existing.max_iterations = config.max_iterations
                existing.system_prompt = config.system_prompt
                existing.enabled = config.enabled
                existing.updated_at = datetime.now()

                # UI配置
                if config.ui_config:
                    existing.ui_config = config.ui_config.model_dump()

                # 扩展配置
                existing.config_data = {
                    "context": config.context.model_dump(),
                    "features": config.features.model_dump(),
                }

                db.add(existing)
                await db.commit()
                await db.refresh(existing)

                logger.info(f"Agent配置已更新 | agent_id: {config.agent_id}")
                return AgentConfig.from_db_model(existing)
            else:
                # 创建新配置
                model = AgentConfigModel(
                    agent_id=config.agent_id,
                    name=config.name,
                    description=config.description,
                    agent_type=config.agent_type,
                    llm_config=config.llm_config.model_dump(),
                    builtin_tools=config.builtin_tools,
                    max_iterations=config.max_iterations,
                    system_prompt=config.system_prompt,
                    enabled=config.enabled,
                    ui_config=config.ui_config.model_dump() if config.ui_config else None,
                    config_data={
                        "context": config.context.model_dump(),
                        "features": config.features.model_dump(),
                    },
                )

                db.add(model)
                await db.commit()
                await db.refresh(model)

                logger.info(f"Agent配置已创建 | agent_id: {config.agent_id}")
                return AgentConfig.from_db_model(model)

    async def get_or_default(self, agent_id: str) -> AgentConfig:
        """获取配置，带回退策略：指定ID → 默认配置 → 硬编码默认"""
        config = await self.find_by_id(agent_id)
        if config:
            return config

        logger.warning(f"Agent配置不存在，尝试默认配置 | agent_id: {agent_id}")
        default = await self.find_default()
        if default:
            return default

        logger.warning("默认配置也不存在，使用硬编码默认")
        return AgentConfig.create_default(agent_id="default", name="Default Agent")

    async def delete(self, agent_id: str) -> bool:
        """删除配置（软删除）"""
        async with async_session() as db:
            result = await db.execute(
                select(AgentConfigModel).where(
                    AgentConfigModel.agent_id == agent_id
                )
            )
            model = result.scalar_one_or_none()

            if not model:
                logger.warning(f"Agent配置不存在，无法删除 | agent_id: {agent_id}")
                return False

            # 软删除：设置enabled为False
            model.enabled = False
            model.updated_at = datetime.now()

            db.add(model)
            await db.commit()

            logger.info(f"Agent配置已删除 | agent_id: {agent_id}")
            return True


# 全局单例
agent_config_repo = AgentConfigRepositoryImpl()
