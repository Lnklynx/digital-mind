"""工作区管理领域服务

负责工作区生命周期管理的核心业务逻辑。
"""
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from .workspace import Workspace
    from .repositories import IWorkspaceRepository

logger = get_logger(__name__)


class WorkspaceManagementDomainService:
    """工作区管理领域服务

    职责：
    - 判断工作区清理策略
    - 查找需要清理的工作区
    """

    def __init__(
            self,
            workspace_repo: "IWorkspaceRepository",
            ttl_hours: int = 24,
            max_size_mb: int = 1024,
    ):
        self.workspace_repo = workspace_repo
        self.ttl_hours = ttl_hours
        self.max_size_mb = max_size_mb

    async def should_cleanup_workspace(self, workspace: "Workspace") -> bool:
        """判断工作区是否应该清理

        Args:
            workspace: 工作区实体

        Returns:
            bool: 是否应该清理
        """
        # 超过TTL
        if workspace.should_cleanup(self.ttl_hours):
            return True

        # 超过大小限制
        if workspace.size_mb > self.max_size_mb:
            return True

        return False

    async def find_workspaces_to_cleanup(self) -> list["Workspace"]:
        """查找需要清理的工作区

        Returns:
            list[Workspace]: 需要清理的工作区列表
        """
        workspaces = await self.workspace_repo.list_workspaces()

        to_cleanup = []
        for workspace in workspaces:
            if await self.should_cleanup_workspace(workspace):
                to_cleanup.append(workspace)

        return to_cleanup
