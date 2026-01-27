"""工作区仓储实现

实现IWorkspaceRepository接口，管理文件系统工作区。
"""
import shutil
from pathlib import Path

from src._shared.utils.logger import get_logger
from src.sandbox.domain import Workspace, IWorkspaceRepository

logger = get_logger(__name__)


class FileSystemWorkspaceRepository(IWorkspaceRepository):
    """文件系统工作区仓储实现

    职责：
    - 创建和管理工作区目录
    - 计算工作区大小
    - 清理工作区
    """

    def __init__(self, base_dir: str = "/tmp/sandbox_workspaces"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    async def create_workspace(self, session_id: str, base_dir: str) -> Workspace:
        """创建工作区

        Args:
            session_id: 会话ID
            base_dir: 基础目录（可选，用于覆盖默认）

        Returns:
            Workspace: 工作区实体
        """
        workspace_path = Path(base_dir) if base_dir else self.base_dir / session_id
        workspace_path.mkdir(parents=True, exist_ok=True)

        workspace = Workspace(
            session_id=session_id,
            base_path=workspace_path,
        )

        logger.info(f"工作区创建成功: {session_id} -> {workspace_path}")
        return workspace

    async def get_workspace(self, session_id: str) -> Workspace | None:
        """获取工作区

        Args:
            session_id: 会话ID

        Returns:
            Workspace | None: 工作区实体
        """
        workspace_path = self.base_dir / session_id

        if not workspace_path.exists():
            return None

        # 计算大小
        size_bytes = await self.calculate_workspace_size(session_id)
        size_mb = size_bytes / (1024 * 1024)

        workspace = Workspace(
            session_id=session_id,
            base_path=workspace_path,
            size_mb=size_mb,
        )

        return workspace

    async def list_workspaces(self) -> list[Workspace]:
        """列出所有工作区

        Returns:
            list[Workspace]: 工作区列表
        """
        workspaces = []

        for workspace_dir in self.base_dir.iterdir():
            if workspace_dir.is_dir():
                workspace = await self.get_workspace(workspace_dir.name)
                if workspace:
                    workspaces.append(workspace)

        return workspaces

    async def delete_workspace(self, session_id: str) -> None:
        """删除工作区

        Args:
            session_id: 会话ID
        """
        workspace_path = self.base_dir / session_id

        if workspace_path.exists():
            try:
                shutil.rmtree(workspace_path)
                logger.info(f"工作区删除成功: {session_id}")
            except Exception as e:
                logger.error(f"删除工作区失败: {e}")
                raise

    async def calculate_workspace_size(self, session_id: str) -> int:
        """计算工作区大小

        Args:
            session_id: 会话ID

        Returns:
            int: 大小（字节）
        """
        workspace_path = self.base_dir / session_id

        if not workspace_path.exists():
            return 0

        total_size = 0
        try:
            for item in workspace_path.rglob("*"):
                if item.is_file():
                    total_size += item.stat().st_size
        except Exception as e:
            logger.warning(f"计算工作区大小失败: {e}")

        return total_size
