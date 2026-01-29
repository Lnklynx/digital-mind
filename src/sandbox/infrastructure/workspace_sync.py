"""工作区同步服务

负责将容器内工作区文件同步到 MinIO 对象存储。
"""

import io
import tarfile
from typing import Optional, List

from opensandbox import Sandbox
from opensandbox.models.filesystem import SearchEntry, EntryInfo

from src._shared.utils.logger import get_logger
from src._infrastructure.storage.minio import MinIOStorage

logger = get_logger(__name__)

# 工作区存储配置
WORKSPACE_PREFIX = "workspaces"
WORKSPACE_ARCHIVE_NAME = "workspace.tar.gz"
MAX_WORKSPACE_SIZE_MB = 100  # 最大工作区大小（MB）
MAX_FILE_COUNT = 1000  # 最大文件数量


class WorkspaceSyncService:
    """工作区同步服务

    职责：
    - 将容器内工作区文件打包上传到 MinIO
    - 从 MinIO 下载工作区文件并解压到容器
    - 管理工作区存储生命周期
    """

    def __init__(self, storage: MinIOStorage):
        """初始化工作区同步服务

        Args:
            storage: MinIO 存储客户端
        """
        self._storage = storage

    def _get_archive_key(self, conversation_id: str) -> str:
        """获取工作区归档的存储 key"""
        return f"{WORKSPACE_PREFIX}/{conversation_id}/{WORKSPACE_ARCHIVE_NAME}"

    async def upload_workspace(
            self,
            sandbox: Sandbox,
            conversation_id: str,
            workspace_path: str,
    ) -> bool:
        """将容器内工作区上传到 MinIO

        Args:
            sandbox: OpenSandbox 实例
            conversation_id: 会话 ID
            workspace_path: 容器内工作区路径

        Returns:
            bool: 是否成功
        """
        try:
            # 1. 列出工作区内所有文件
            files = await self._list_workspace_files(sandbox, workspace_path)

            if not files:
                logger.info(f"工作区为空，跳过上传 | conversation_id={conversation_id}")
                return True

            if len(files) > MAX_FILE_COUNT:
                logger.warning(
                    f"工作区文件数量超限 | count={len(files)}, max={MAX_FILE_COUNT}"
                )
                files = files[:MAX_FILE_COUNT]

            logger.info(
                f"开始上传工作区 | conversation_id={conversation_id}, "
                f"file_count={len(files)}"
            )

            # 2. 打包文件为 tar.gz
            archive_data = await self._pack_workspace(
                sandbox, files, workspace_path
            )

            if archive_data is None:
                logger.warning(f"工作区打包失败 | conversation_id={conversation_id}")
                return False

            # 检查大小限制
            size_mb = len(archive_data) / (1024 * 1024)
            if size_mb > MAX_WORKSPACE_SIZE_MB:
                logger.warning(
                    f"工作区大小超限 | size_mb={size_mb:.2f}, max={MAX_WORKSPACE_SIZE_MB}"
                )
                return False

            # 3. 上传到 MinIO
            key = self._get_archive_key(conversation_id)
            self._storage.put_object(
                key=key,
                data=archive_data,
                content_type="application/gzip",
            )

            logger.info(
                f"工作区上传成功 | conversation_id={conversation_id}, "
                f"size_mb={size_mb:.2f}, key={key}"
            )
            return True

        except Exception as e:
            logger.error(f"工作区上传失败: {e}", exc_info=True)
            return False

    async def download_workspace(
            self,
            sandbox: Sandbox,
            conversation_id: str,
            workspace_path: str,
    ) -> bool:
        """从 MinIO 下载工作区到容器

        Args:
            sandbox: OpenSandbox 实例
            conversation_id: 会话 ID
            workspace_path: 容器内工作区路径

        Returns:
            bool: 是否成功
        """
        try:
            key = self._get_archive_key(conversation_id)

            # 检查是否存在
            if not self._storage.exists(key):
                logger.debug(f"工作区不存在 | conversation_id={conversation_id}")
                return False

            logger.info(f"开始下载工作区 | conversation_id={conversation_id}")

            # 1. 从 MinIO 下载
            archive_data = self._storage.get_object(key)

            # 2. 解压到容器
            await self._unpack_workspace(sandbox, archive_data, workspace_path)

            logger.info(f"工作区下载成功 | conversation_id={conversation_id}")
            return True

        except Exception as e:
            logger.error(f"工作区下载失败: {e}", exc_info=True)
            return False

    def workspace_exists(self, conversation_id: str) -> bool:
        """检查工作区是否存在于 MinIO

        Args:
            conversation_id: 会话 ID

        Returns:
            bool: 是否存在
        """
        key = self._get_archive_key(conversation_id)
        return self._storage.exists(key)

    def delete_workspace(self, conversation_id: str) -> bool:
        """删除 MinIO 中的工作区

        Args:
            conversation_id: 会话 ID

        Returns:
            bool: 是否成功
        """
        try:
            key = self._get_archive_key(conversation_id)
            if self._storage.exists(key):
                self._storage.delete(key)
                logger.info(f"工作区已删除 | conversation_id={conversation_id}")
            return True
        except Exception as e:
            logger.error(f"删除工作区失败: {e}")
            return False

    async def _list_workspace_files(
            self,
            sandbox: Sandbox,
            workspace_path: str,
    ) -> List[EntryInfo]:
        """列出工作区内所有文件

        Args:
            sandbox: OpenSandbox 实例
            workspace_path: 工作区路径

        Returns:
            List[EntryInfo]: 文件信息列表
        """
        try:
            # 使用 search API 递归查找所有文件
            search_entry = SearchEntry(path=workspace_path, pattern="**/*")
            entries = await sandbox.files.search(search_entry)

            # 过滤出文件（排除目录）
            files = [e for e in entries if not e.is_dir]
            return files

        except Exception as e:
            logger.error(f"列出工作区文件失败: {e}")
            return []

    async def _pack_workspace(
            self,
            sandbox: Sandbox,
            files: List[EntryInfo],
            workspace_path: str,
    ) -> Optional[bytes]:
        """将工作区文件打包为 tar.gz

        Args:
            sandbox: OpenSandbox 实例
            files: 文件信息列表
            workspace_path: 工作区根路径

        Returns:
            Optional[bytes]: 打包后的数据
        """
        try:
            buffer = io.BytesIO()

            with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
                for file_info in files:
                    try:
                        # 读取文件内容
                        content = await sandbox.files.read_bytes(file_info.path)

                        # 计算相对路径
                        rel_path = file_info.path
                        if rel_path.startswith(workspace_path):
                            rel_path = rel_path[len(workspace_path):].lstrip("/")

                        # 添加到 tar
                        file_data = io.BytesIO(content)
                        info = tarfile.TarInfo(name=rel_path)
                        info.size = len(content)
                        tar.addfile(info, file_data)

                    except Exception as e:
                        logger.warning(f"打包文件失败: {file_info.path}, error={e}")
                        continue

            return buffer.getvalue()

        except Exception as e:
            logger.error(f"打包工作区失败: {e}")
            return None

    async def _unpack_workspace(
            self,
            sandbox: Sandbox,
            archive_data: bytes,
            workspace_path: str,
    ) -> None:
        """解压工作区文件到容器

        Args:
            sandbox: OpenSandbox 实例
            archive_data: tar.gz 数据
            workspace_path: 目标工作区路径
        """
        buffer = io.BytesIO(archive_data)

        with tarfile.open(fileobj=buffer, mode="r:gz") as tar:
            for member in tar.getmembers():
                if member.isfile():
                    try:
                        # 提取文件内容
                        f = tar.extractfile(member)
                        if f is None:
                            continue
                        content = f.read()

                        # 构建目标路径
                        target_path = f"{workspace_path}/{member.name}"

                        # 确保目录存在
                        dir_path = "/".join(target_path.split("/")[:-1])
                        if dir_path:
                            await sandbox.commands.run(f"mkdir -p {dir_path}")

                        # 写入文件
                        await sandbox.files.write_file(target_path, content)

                    except Exception as e:
                        logger.warning(f"解压文件失败: {member.name}, error={e}")
                        continue


# 模块级单例
_workspace_sync_service: Optional[WorkspaceSyncService] = None


def get_workspace_sync_service() -> Optional[WorkspaceSyncService]:
    """获取工作区同步服务单例"""
    global _workspace_sync_service
    if _workspace_sync_service is None:
        try:
            from src._infrastructure.storage.minio import get_minio_storage
            storage = get_minio_storage()
            _workspace_sync_service = WorkspaceSyncService(storage)
        except Exception as e:
            logger.warning(f"初始化工作区同步服务失败: {e}")
            return None
    return _workspace_sync_service
