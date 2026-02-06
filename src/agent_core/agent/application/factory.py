"""Agent 构建器 - 简化版

只负责加载配置，Agent 构建变得极简：Agent(config)
工具注册在应用启动时完成，不再在每次创建 Agent 时注册。
"""
from typing import Protocol

from src._shared.utils.logger import get_logger
from src.agent_core.agent.application.agent import Agent
from src.agent_core.agent.config.schema import AgentConfig
from src.agent_core.agent.infrastructure.persistence.agent_config_repo import (
    AgentConfigRepositoryImpl,
)

logger = get_logger(__name__)


class AgentConfigRepository(Protocol):
    """Agent 配置仓库协议"""

    async def find_by_id(self, agent_id: str) -> AgentConfig | None:
        ...

    async def find_default(self) -> AgentConfig | None:
        ...


# ========== 公开 API ==========


def build(config: AgentConfig) -> Agent:
    """从配置构建 Agent 实例（极简版）

    Args:
        config: Agent 配置

    Returns:
        Agent 实例
    """
    logger.info(f"构建 Agent | agent_id: {config.agent_id}")
    return Agent(config=config)


async def build_from_id(
    agent_id: str,
    config_repository: AgentConfigRepository | None = None,
) -> Agent:
    """从 agent_id 加载配置并构建 Agent

    Args:
        agent_id: Agent ID
        config_repository: 配置仓库（可选，用于测试时注入 mock）

    Returns:
        Agent 实例
    """
    repo = config_repository or AgentConfigRepositoryImpl()
    config = await load_config(repo, agent_id)
    return build(config)


async def load_config(
    repo: AgentConfigRepository,
    agent_id: str,
) -> AgentConfig:
    """加载 Agent 配置

    Args:
        repo: 配置仓库
        agent_id: Agent ID

    Returns:
        Agent 配置
    """
    # 1. 尝试通过 agent_id 加载配置
    config = await repo.find_by_id(agent_id)
    if config:
        logger.info(f"配置加载成功 | agent_id: {agent_id}")
        return config

    # 2. 尝试加载默认配置
    logger.warning(f"Agent 配置不存在，尝试使用默认配置 | agent_id: {agent_id}")
    default_config = await repo.find_default()
    if default_config:
        logger.info("使用默认 Agent 配置")
        return default_config

    # 3. 如果都没有，创建硬编码的默认配置
    logger.warning("默认 Agent 配置也不存在，使用硬编码默认配置")
    return AgentConfig.create_default(
        agent_id="default",
        name="Default Agent",
    )
