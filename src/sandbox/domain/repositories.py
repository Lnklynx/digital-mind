"""沙箱仓储接口（Repository抽象类）

Repository接口定义在领域层，实现在基础设施层。
这遵循依赖倒置原则（DIP）。
"""
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .container import Container
    from .workspace import Workspace
    from .value_objects import ResourceUsage, ResourceLimits


class IContainerRepository(ABC):
    """容器仓储接口

    职责：管理容器的持久化和生命周期
    """

    @abstractmethod
    async def create_container(self, config: dict) -> "Container":
        """创建容器

        Args:
            config: 容器配置

        Returns:
            Container: 创建的容器实体
        """
        pass

    @abstractmethod
    async def get_container(self, container_id: str) -> "Container | None":
        """获取容器

        Args:
            container_id: 容器ID

        Returns:
            Container | None: 容器实体
        """
        pass

    @abstractmethod
    async def list_available_containers(self) -> list["Container"]:
        """列出可用容器

        Returns:
            list[Container]: 可用容器列表
        """
        pass

    @abstractmethod
    async def destroy_container(self, container_id: str) -> None:
        """销毁容器

        Args:
            container_id: 容器ID
        """
        pass

    @abstractmethod
    async def health_check_container(self, container_id: str) -> bool:
        """检查容器健康状态

        Args:
            container_id: 容器ID

        Returns:
            bool: 是否健康
        """
        pass


class IWorkspaceRepository(ABC):
    """工作区仓储接口

    职责：管理工作区的创建、查询和清理
    """

    @abstractmethod
    async def create_workspace(self, session_id: str, base_dir: str) -> "Workspace":
        """创建工作区

        Args:
            session_id: 会话ID
            base_dir: 基础目录

        Returns:
            Workspace: 创建的工作区实体
        """
        pass

    @abstractmethod
    async def get_workspace(self, session_id: str) -> "Workspace | None":
        """获取工作区

        Args:
            session_id: 会话ID

        Returns:
            Workspace | None: 工作区实体
        """
        pass

    @abstractmethod
    async def list_workspaces(self) -> list["Workspace"]:
        """列出所有工作区

        Returns:
            list[Workspace]: 工作区列表
        """
        pass

    @abstractmethod
    async def delete_workspace(self, session_id: str) -> None:
        """删除工作区

        Args:
            session_id: 会话ID
        """
        pass

    @abstractmethod
    async def calculate_workspace_size(self, session_id: str) -> int:
        """计算工作区大小

        Args:
            session_id: 会话ID

        Returns:
            int: 大小（字节）
        """
        pass


class IResourceMonitor(ABC):
    """资源监控接口

    职责：监控系统资源使用情况
    """

    @abstractmethod
    async def get_current_usage(self) -> "ResourceUsage":
        """获取当前资源使用情况

        Returns:
            ResourceUsage: 资源使用情况
        """
        pass

    @abstractmethod
    async def check_available(
            self, limits: "ResourceLimits"
    ) -> tuple[bool, str | None]:
        """检查资源是否可用

        Args:
            limits: 资源限制

        Returns:
            tuple[bool, str | None]: (是否可用, 不可用原因)
        """
        pass

    @abstractmethod
    async def check_rate_limit(
            self, session_id: str | None = None
    ) -> tuple[bool, str | None]:
        """检查限流

        Args:
            session_id: 会话ID（可选）

        Returns:
            tuple[bool, str | None]: (是否允许, 限流原因)
        """
        pass
