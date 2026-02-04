"""工作区同步服务

负责将容器内工作区文件同步到 MinIO 对象存储。
"""

import asyncio
import io
import tarfile
from datetime import datetime
from typing import Optional, List, Dict, Set
from enum import Enum

from opensandbox import Sandbox
from opensandbox.models.filesystem import SearchEntry, EntryInfo

from src._infrastructure.storage import get_storage
from src._shared.utils.logger import get_logger
from .file_manifest import FileManifest, FileMetadata, compute_file_hash

logger = get_logger(__name__)

# 工作区存储配置
WORKSPACE_PREFIX = "workspaces"
WORKSPACE_ARCHIVE_NAME = "workspace.tar.gz"
MANIFEST_NAME = "manifest.json"
FILES_DIR = "files"
MAX_WORKSPACE_SIZE_MB = 100  # 最大工作区大小（MB）
MAX_FILE_COUNT = 1000  # 最大文件数量


class ChangeType(Enum):
    """文件变更类型"""
    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"


class WorkspaceSyncService:
    """工作区同步服务

    职责：
    - 将容器内工作区文件打包上传到 MinIO
    - 从 MinIO 下载工作区文件并解压到容器
    - 管理工作区存储生命周期
    """

    def __init__(self, ):
        """初始化工作区同步服务"""
        self._storage = get_storage()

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

    # ==================== 增量同步方法 ====================

    def _get_manifest_key(self, conversation_id: str) -> str:
        """获取清单文件的存储 key"""
        return f"{WORKSPACE_PREFIX}/{conversation_id}/{MANIFEST_NAME}"

    def _get_file_key(self, conversation_id: str, rel_path: str) -> str:
        """获取单个文件的存储 key"""
        return f"{WORKSPACE_PREFIX}/{conversation_id}/{FILES_DIR}/{rel_path}"

    async def _load_manifest(self, conversation_id: str) -> FileManifest:
        """从 MinIO 加载文件清单

        Args:
            conversation_id: 会话 ID

        Returns:
            FileManifest: 文件清单,如果不存在则返回空清单
        """
        try:
            key = self._get_manifest_key(conversation_id)
            if not self._storage.exists(key):
                logger.debug(f"清单不存在,返回空清单 | conversation_id={conversation_id}")
                return FileManifest.empty()

            manifest_data = self._storage.get_object(key)
            manifest_json = manifest_data.decode("utf-8")
            return FileManifest.from_json(manifest_json)

        except Exception as e:
            logger.warning(f"加载清单失败: {e}, 返回空清单")
            return FileManifest.empty()

    async def _save_manifest(
        self,
        conversation_id: str,
        manifest: FileManifest,
    ) -> bool:
        """保存文件清单到 MinIO

        Args:
            conversation_id: 会话 ID
            manifest: 文件清单

        Returns:
            bool: 是否成功
        """
        try:
            key = self._get_manifest_key(conversation_id)
            manifest_json = manifest.to_json()
            manifest_data = manifest_json.encode("utf-8")

            self._storage.put_object(
                key=key,
                data=manifest_data,
                content_type="application/json",
            )
            logger.debug(f"清单保存成功 | conversation_id={conversation_id}")
            return True

        except Exception as e:
            logger.error(f"保存清单失败: {e}")
            return False

    async def _compute_file_metadata(
        self,
        sandbox: Sandbox,
        file_info: EntryInfo,
        workspace_path: str,
    ) -> Optional[FileMetadata]:
        """计算文件元数据

        Args:
            sandbox: OpenSandbox 实例
            file_info: 文件信息
            workspace_path: 工作区根路径

        Returns:
            Optional[FileMetadata]: 文件元数据,失败返回 None
        """
        try:
            # 读取文件内容
            content = await sandbox.files.read_bytes(file_info.path)

            # 计算相对路径
            rel_path = file_info.path
            if rel_path.startswith(workspace_path):
                rel_path = rel_path[len(workspace_path):].lstrip("/")

            # 计算哈希
            file_hash = compute_file_hash(content)

            return FileMetadata(
                path=rel_path,
                size=len(content),
                hash=file_hash,
                modified_at=datetime.utcnow().isoformat(),
            )

        except Exception as e:
            logger.warning(f"计算文件元数据失败: {file_info.path}, error={e}")
            return None

    async def _compute_changes(
        self,
        current_files: Dict[str, FileMetadata],
        old_manifest: FileManifest,
    ) -> Dict[ChangeType, Set[str]]:
        """计算文件变更

        Args:
            current_files: 当前文件元数据映射
            old_manifest: 旧的文件清单

        Returns:
            Dict[ChangeType, Set[str]]: 变更类型到文件路径集合的映射
        """
        changes: Dict[ChangeType, Set[str]] = {
            ChangeType.ADDED: set(),
            ChangeType.MODIFIED: set(),
            ChangeType.DELETED: set(),
        }

        old_files = old_manifest.files

        # 检查新增和修改的文件
        for path, current_meta in current_files.items():
            if path not in old_files:
                changes[ChangeType.ADDED].add(path)
            elif old_files[path].hash != current_meta.hash:
                changes[ChangeType.MODIFIED].add(path)

        # 检查删除的文件
        for path in old_files:
            if path not in current_files:
                changes[ChangeType.DELETED].add(path)

        return changes

    async def _upload_single_file(
        self,
        sandbox: Sandbox,
        conversation_id: str,
        file_path: str,
        workspace_path: str,
    ) -> bool:
        """上传单个文件到 MinIO

        Args:
            sandbox: OpenSandbox 实例
            conversation_id: 会话 ID
            file_path: 文件相对路径
            workspace_path: 工作区根路径

        Returns:
            bool: 是否成功
        """
        try:
            # 构建完整路径
            full_path = f"{workspace_path}/{file_path}".replace("//", "/")

            # 读取文件内容
            content = await sandbox.files.read_bytes(full_path)

            # 上传到 MinIO
            key = self._get_file_key(conversation_id, file_path)
            self._storage.put_object(
                key=key,
                data=content,
                content_type="application/octet-stream",
            )

            logger.debug(f"文件上传成功 | path={file_path}, size={len(content)}")
            return True

        except Exception as e:
            logger.warning(f"上传文件失败: {file_path}, error={e}")
            return False

    async def _delete_single_file(
        self,
        conversation_id: str,
        file_path: str,
    ) -> bool:
        """删除 MinIO 中的单个文件

        Args:
            conversation_id: 会话 ID
            file_path: 文件相对路径

        Returns:
            bool: 是否成功
        """
        try:
            key = self._get_file_key(conversation_id, file_path)
            if self._storage.exists(key):
                self._storage.delete(key)
                logger.debug(f"文件删除成功 | path={file_path}")
            return True

        except Exception as e:
            logger.warning(f"删除文件失败: {file_path}, error={e}")
            return False

    async def sync_workspace_incremental(
        self,
        sandbox: Sandbox,
        conversation_id: str,
        workspace_path: str,
    ) -> bool:
        """增量同步工作区到 MinIO

        Args:
            sandbox: OpenSandbox 实例
            conversation_id: 会话 ID
            workspace_path: 容器内工作区路径

        Returns:
            bool: 是否成功
        """
        try:
            # 1. 列出当前工作区所有文件
            file_entries = await self._list_workspace_files(sandbox, workspace_path)

            if not file_entries:
                logger.info(f"工作区为空,跳过同步 | conversation_id={conversation_id}")
                # 清空清单
                empty_manifest = FileManifest.empty()
                await self._save_manifest(conversation_id, empty_manifest)
                return True

            if len(file_entries) > MAX_FILE_COUNT:
                logger.warning(
                    f"工作区文件数量超限 | count={len(file_entries)}, max={MAX_FILE_COUNT}"
                )
                file_entries = file_entries[:MAX_FILE_COUNT]

            logger.info(
                f"开始增量同步工作区 | conversation_id={conversation_id}, "
                f"file_count={len(file_entries)}"
            )

            # 2. 计算当前文件元数据
            current_files: Dict[str, FileMetadata] = {}
            for file_info in file_entries:
                metadata = await self._compute_file_metadata(
                    sandbox, file_info, workspace_path
                )
                if metadata:
                    current_files[metadata.path] = metadata

            # 3. 加载旧清单
            old_manifest = await self._load_manifest(conversation_id)

            # 4. 计算差异
            changes = await self._compute_changes(current_files, old_manifest)

            added_count = len(changes[ChangeType.ADDED])
            modified_count = len(changes[ChangeType.MODIFIED])
            deleted_count = len(changes[ChangeType.DELETED])

            logger.info(
                f"文件变更统计 | added={added_count}, "
                f"modified={modified_count}, deleted={deleted_count}"
            )

            # 5. 上传新增和修改的文件
            upload_tasks = []
            for path in changes[ChangeType.ADDED] | changes[ChangeType.MODIFIED]:
                task = self._upload_single_file(
                    sandbox, conversation_id, path, workspace_path
                )
                upload_tasks.append(task)

            if upload_tasks:
                upload_results = await asyncio.gather(*upload_tasks, return_exceptions=True)
                failed_uploads = sum(1 for r in upload_results if not r or isinstance(r, Exception))
                if failed_uploads > 0:
                    logger.warning(f"部分文件上传失败 | failed={failed_uploads}")

            # 6. 删除已删除的文件
            delete_tasks = []
            for path in changes[ChangeType.DELETED]:
                task = self._delete_single_file(conversation_id, path)
                delete_tasks.append(task)

            if delete_tasks:
                await asyncio.gather(*delete_tasks, return_exceptions=True)

            # 7. 更新清单
            new_manifest = FileManifest(
                files=current_files,
                last_sync_at=datetime.utcnow().isoformat(),
            )
            await self._save_manifest(conversation_id, new_manifest)

            logger.info(
                f"增量同步完成 | conversation_id={conversation_id}, "
                f"total_files={len(current_files)}"
            )
            return True

        except Exception as e:
            logger.error(f"增量同步失败: {e}", exc_info=True)
            return False

    async def _download_single_file(
        self,
        sandbox: Sandbox,
        conversation_id: str,
        file_path: str,
        workspace_path: str,
    ) -> bool:
        """从 MinIO 下载单个文件到容器

        Args:
            sandbox: OpenSandbox 实例
            conversation_id: 会话 ID
            file_path: 文件相对路径
            workspace_path: 工作区根路径

        Returns:
            bool: 是否成功
        """
        try:
            # 从 MinIO 下载
            key = self._get_file_key(conversation_id, file_path)
            if not self._storage.exists(key):
                logger.warning(f"文件不存在于 MinIO | path={file_path}")
                return False

            content = self._storage.get_object(key)

            # 构建目标路径
            target_path = f"{workspace_path}/{file_path}".replace("//", "/")

            # 确保目录存在
            dir_path = "/".join(target_path.split("/")[:-1])
            if dir_path:
                await sandbox.commands.run(f"mkdir -p {dir_path}")

            # 写入文件
            await sandbox.files.write_file(target_path, content)

            logger.debug(f"文件下载成功 | path={file_path}, size={len(content)}")
            return True

        except Exception as e:
            logger.warning(f"下载文件失败: {file_path}, error={e}")
            return False

    async def download_workspace_incremental(
        self,
        sandbox: Sandbox,
        conversation_id: str,
        workspace_path: str,
    ) -> bool:
        """从 MinIO 增量下载工作区到容器

        Args:
            sandbox: OpenSandbox 实例
            conversation_id: 会话 ID
            workspace_path: 容器内工作区路径

        Returns:
            bool: 是否成功
        """
        try:
            # 1. 加载清单
            manifest = await self._load_manifest(conversation_id)

            if not manifest.files:
                logger.debug(f"清单为空,无需下载 | conversation_id={conversation_id}")
                return True

            logger.info(
                f"开始增量下载工作区 | conversation_id={conversation_id}, "
                f"file_count={len(manifest.files)}"
            )

            # 2. 并行下载所有文件
            download_tasks = []
            for file_path in manifest.files.keys():
                task = self._download_single_file(
                    sandbox, conversation_id, file_path, workspace_path
                )
                download_tasks.append(task)

            download_results = await asyncio.gather(*download_tasks, return_exceptions=True)

            # 3. 统计结果
            success_count = sum(1 for r in download_results if r is True)
            failed_count = len(download_results) - success_count

            if failed_count > 0:
                logger.warning(
                    f"部分文件下载失败 | success={success_count}, failed={failed_count}"
                )

            logger.info(
                f"增量下载完成 | conversation_id={conversation_id}, "
                f"success={success_count}, failed={failed_count}"
            )

            return failed_count == 0

        except Exception as e:
            logger.error(f"增量下载失败: {e}", exc_info=True)
            return False


# 模块级单例
_workspace_sync_service: Optional[WorkspaceSyncService] = None


def get_workspace_sync_service() -> Optional[WorkspaceSyncService]:
    """获取工作区同步服务单例"""
    global _workspace_sync_service
    if _workspace_sync_service is None:
        try:
            _workspace_sync_service = WorkspaceSyncService()
        except Exception as e:
            logger.warning(f"初始化工作区同步服务失败: {e}")
            return None
    return _workspace_sync_service
