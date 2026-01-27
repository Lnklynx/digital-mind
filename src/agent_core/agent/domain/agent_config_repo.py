"""AgentConfigRepository 接口

定义Agent配置数据访问的抽象接口（Repository模式）。
"""

from abc import ABC, abstractmethod
from typing import Optional

from src.agent_core.agent.config.schema import AgentConfig


class AgentConfigRepository(ABC):
    """Agent配置仓储接口

    职责：定义Agent配置持久化的契约
    特点：
    - 面向领域对象（AgentConfig）而非数据模型
    - 隔离领域层与基础设施层
    - 便于测试（可Mock）
    """

    @abstractmethod
    async def find_by_id(self, agent_id: str) -> Optional[AgentConfig]:
        """根据agent_id查找配置

        Args:
            agent_id: Agent ID

        Returns:
            AgentConfig实例，不存在则返回None
        """
        pass

    @abstractmethod
    async def find_default(self) -> Optional[AgentConfig]:
        """查找默认配置

        Returns:
            默认的AgentConfig实例，不存在则返回None
        """
        pass

    @abstractmethod
    async def find_all(self, enabled_only: bool = True) -> list[AgentConfig]:
        """查找所有配置

        Args:
            enabled_only: 是否仅返回启用的配置

        Returns:
            AgentConfig列表
        """
        pass

    @abstractmethod
    async def save(self, config: AgentConfig) -> AgentConfig:
        """保存配置（创建或更新）

        Args:
            config: Agent配置

        Returns:
            保存后的AgentConfig实例
        """
        pass

    @abstractmethod
    async def delete(self, agent_id: str) -> bool:
        """删除配置

        Args:
            agent_id: Agent ID

        Returns:
            是否删除成功
        """
        pass
