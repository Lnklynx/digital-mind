"""文件交付服务

在任务完成时收集沙箱中生成的文件，上传到存储服务，并发送文件交付事件。
"""

from __future__ import annotations

import mimetypes
from datetime import datetime
from pathlib import Path
from typing import List, Optional, TYPE_CHECKING
from uuid import uuid4

from src._shared.utils.logger import get_logger
from src._infrastructure.event import EventType, TaskEvent, FilesDeliveryData, DeliveryFile, event_bus
from src._infrastructure.storage import get_storage

if TYPE_CHECKING:
    from src.sandbox.application.sandbox_application_service import SandboxApplicationService

logger = get_logger(__name__)

# 文件类型映射
FILE_TYPE_MAP = {
    # Markdown
    '.md': 'markdown',
    '.markdown': 'markdown',
    # JSON
    '.json': 'json',
    # HTML
    '.html': 'html',
    '.htm': 'html',
    # 代码文件
    '.py': 'code',
    '.js': 'code',
    '.ts': 'code',
    '.tsx': 'code',
    '.jsx': 'code',
    '.css': 'code',
    '.scss': 'code',
    '.less': 'code',
    '.java': 'code',
    '.go': 'code',
    '.rs': 'code',
    '.c': 'code',
    '.cpp': 'code',
    '.h': 'code',
    '.hpp': 'code',
    '.rb': 'code',
    '.php': 'code',
    '.swift': 'code',
    '.kt': 'code',
    '.sql': 'code',
    '.sh': 'code',
    '.bash': 'code',
    '.yaml': 'code',
    '.yml': 'code',
    '.xml': 'code',
    '.toml': 'code',
    # 文本
    '.txt': 'text',
    '.log': 'text',
    '.csv': 'text',
    # 归档
    '.tar': 'archive',
    '.tar.gz': 'archive',
    '.tgz': 'archive',
    '.zip': 'archive',
    '.rar': 'archive',
    '.7z': 'archive',
    '.gz': 'archive',
    # 图片
    '.png': 'image',
    '.jpg': 'image',
    '.jpeg': 'image',
    '.gif': 'image',
    '.webp': 'image',
    '.svg': 'image',
    '.ico': 'image',
    # PDF
    '.pdf': 'pdf',
}

# 可以直接返回内容的文件类型（小于阈值时）
PREVIEWABLE_TYPES = {'markdown', 'json', 'html', 'code', 'text'}

# 内容大小阈值（字节），小于此值的文件直接返回内容
CONTENT_SIZE_THRESHOLD = 50 * 1024  # 50KB


def get_file_type(filename: str) -> str:
    """根据文件名获取文件类型"""
    filename_lower = filename.lower()

    # 检查复合扩展名（如 .tar.gz）
    for ext, file_type in FILE_TYPE_MAP.items():
        if filename_lower.endswith(ext):
            return file_type

    # 检查单一扩展名
    ext = Path(filename).suffix.lower()
    return FILE_TYPE_MAP.get(ext, 'other')


def get_mime_type(filename: str) -> str:
    """根据文件名获取 MIME 类型"""
    # 特殊处理一些常见类型
    ext = Path(filename).suffix.lower()
    special_mimes = {
        '.md': 'text/markdown',
        '.markdown': 'text/markdown',
        '.ts': 'text/typescript',
        '.tsx': 'text/typescript',
        '.jsx': 'text/javascript',
        '.yaml': 'text/yaml',
        '.yml': 'text/yaml',
    }
    if ext in special_mimes:
        return special_mimes[ext]

    mime_type, _ = mimetypes.guess_type(filename)
    return mime_type or 'application/octet-stream'


class FileDeliveryService:
    """文件交付服务

    职责：
    - 收集沙箱工作区中的文件
    - 上传文件到对象存储
    - 发送文件交付事件
    """

    def __init__(self, sandbox_service: "SandboxApplicationService"):
        self._sandbox_service = sandbox_service
        self._storage = None

    @property
    def storage(self):
        """懒加载存储服务"""
        if self._storage is None:
            try:
                self._storage = get_storage()
            except Exception as e:
                logger.warning(f"无法获取存储服务: {e}")
        return self._storage

    async def collect_and_deliver_files(
            self,
            task_id: str,
            conversation_id: str,
            user_id: Optional[str] = None,
            message: Optional[str] = None,
    ) -> List[DeliveryFile]:
        """收集并交付沙箱中的文件

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
            user_id: 用户ID
            message: 交付说明消息

        Returns:
            交付的文件列表
        """

        # ToDo 每次都从沙箱中下载文件，并上传OSS肯定是不合理的。
        logger.info(f"[文件交付] 开始收集文件 | task_id={task_id}, conversation_id={conversation_id}")

        delivery_files = []

        try:
            # 1. 获取沙箱会话
            session = self._sandbox_service._sessions.get(conversation_id)
            if session is None:
                logger.info(f"[文件交付] 会话不存在，跳过文件收集 | conversation_id={conversation_id}")
            elif not session.has_bound_container:
                logger.info(f"[文件交付] 会话没有绑定的沙箱容器，跳过文件收集 | conversation_id={conversation_id}")
            else:
                logger.info(f"[文件交付] 沙箱会话存在，开始列出文件 | conversation_id={conversation_id}")

                # 2. 列出工作区中的文件
                files = await self._list_workspace_files(conversation_id, session)
                if not files:
                    logger.info(f"[文件交付] 沙箱中没有找到用户文件 | conversation_id={conversation_id}")
                else:
                    logger.info(f"[文件交付] 发现 {len(files)} 个文件待交付 | conversation_id={conversation_id}, files={[f['name'] for f in files]}")

                    # 3. 上传文件并生成交付信息
                    for file_info in files:
                        try:
                            delivery_file = await self._process_file(
                                conversation_id=conversation_id,
                                user_id=user_id,
                                file_info=file_info,
                            )
                            if delivery_file:
                                delivery_files.append(delivery_file)
                                logger.info(f"[文件交付] 文件处理成功 | filename={file_info.get('name')}")
                        except Exception as e:
                            logger.warning(f"[文件交付] 处理文件失败: {file_info.get('path')}, error: {e}")

        except Exception as e:
            logger.error(f"[文件交付] 文件收集失败: {e}", exc_info=True)

        # 4. 无论是否有文件，都发送文件交付事件
        logger.info(f"[文件交付] 准备发送文件交付事件 | task_id={task_id}, file_count={len(delivery_files)}")
        await self._emit_delivery_event(
            task_id=task_id,
            conversation_id=conversation_id,
            files=delivery_files,
            message=message,
        )

        logger.info(f"[文件交付] 文件交付完成 | task_id={task_id}, file_count={len(delivery_files)}")
        return delivery_files

    async def _list_workspace_files(
            self,
            conversation_id: str,
            session,
    ) -> List[dict]:
        """列出沙箱中用户创建的文件

        搜索 /home/workspace 目录下的所有用户创建的文件，排除系统目录和临时文件。

        Returns:
            文件信息列表，每个元素包含 path, name, size
        """
        try:
            sandbox = session.bound_sandbox
            if sandbox is None:
                return []

            # 使用简单的 find 命令列出 /home/workspace 下的文件
            find_cmd = (
                'find /home/workspace -maxdepth 4 -type f ! -name ".*" '
                '! -path "*/__pycache__/*" '
                '! -path "*/node_modules/*" '
                '! -path "*/.git/*" '
                '-exec stat -c "%n|%s" {} \\; 2>/dev/null'
            )

            result = await sandbox.commands.run(find_cmd)

            # OpenSandbox SDK 返回的 Execution 对象使用 error 属性判断是否成功
            # 提取 stdout
            stdout = ""
            if result.logs and result.logs.stdout:
                stdout_parts = []
                for msg in result.logs.stdout:
                    if hasattr(msg, 'text') and msg.text:
                        stdout_parts.append(msg.text)
                    elif hasattr(msg, 'line') and msg.line:
                        stdout_parts.append(msg.line)
                    elif isinstance(msg, str):
                        stdout_parts.append(msg)
                    else:
                        stdout_parts.append(str(msg))
                stdout = "\n".join(stdout_parts)

            logger.debug(f"[文件交付] find 命令输出: {stdout[:500] if stdout else '(empty)'}")

            if not stdout.strip():
                logger.info(f"[文件交付] 沙箱中没有找到用户文件 | conversation_id={conversation_id}")
                return []

            files = []
            for line in stdout.strip().split('\n'):
                if not line or '|' not in line:
                    continue
                try:
                    path, size_str = line.rsplit('|', 1)
                    size = int(size_str)
                    name = Path(path).name

                    # 跳过空文件和过大的文件（超过 100MB）
                    if size == 0 or size > 100 * 1024 * 1024:
                        continue

                    # 跳过系统文件
                    if name.startswith('.') or name.endswith('.pyc'):
                        continue

                    files.append({
                        'path': path,
                        'name': name,
                        'size': size,
                    })
                except (ValueError, IndexError):
                    continue

            logger.info(f"[文件交付] 在沙箱中找到 {len(files)} 个用户文件 | conversation_id={conversation_id}")
            return files

        except Exception as e:
            logger.error(f"[文件交付] 列出沙箱文件失败: {e}", exc_info=True)
            return []

    async def _process_file(
            self,
            conversation_id: str,
            user_id: Optional[str],
            file_info: dict,
    ) -> Optional[DeliveryFile]:
        """处理单个文件：读取、上传、生成交付信息"""
        try:
            path = file_info['path']
            name = file_info['name']
            size = file_info['size']

            file_type = get_file_type(name)
            mime_type = get_mime_type(name)

            # 读取文件内容
            content_bytes = await self._sandbox_service.read_file_from_session(
                conversation_id=conversation_id,
                path=path,
            )

            # 生成存储 key（同一 conversation 的文件放在同一目录，支持 HTML 相对路径引用）
            file_id = uuid4().hex
            storage_key = f"deliveries/{conversation_id}/{name}"

            # 上传到存储
            download_url = ""
            preview_url = None
            content = None

            if self.storage:
                self.storage.put_object(storage_key, content_bytes, mime_type)
                download_url = self.storage.presign_get(storage_key, expires=7 * 24 * 3600)  # 7天有效
                preview_url = download_url

            # 对于可预览的小文件，直接返回内容
            if file_type in PREVIEWABLE_TYPES and size < CONTENT_SIZE_THRESHOLD:
                try:
                    content = content_bytes.decode('utf-8')
                except UnicodeDecodeError:
                    pass

            return DeliveryFile(
                file_id=file_id,
                filename=name,
                file_type=file_type,
                size=size,
                mime_type=mime_type,
                download_url=download_url,
                preview_url=preview_url,
                content=content,
                created_at=datetime.now().isoformat(),
            )

        except Exception as e:
            logger.warning(f"处理文件失败: {file_info}, error: {e}")
            return None

    async def _emit_delivery_event(
            self,
            task_id: str,
            conversation_id: str,
            files: List[DeliveryFile],
            message: Optional[str] = None,
    ) -> None:
        """发送文件交付事件（无论是否有文件都发送）"""
        file_count = len(files)
        default_message = f"已生成 {file_count} 个文件" if file_count > 0 else "任务完成，没有生成文件"

        logger.info(f"[文件交付] 发送事件 | task_id={task_id}, conversation_id={conversation_id}, file_count={file_count}")

        try:
            await event_bus.emit(
                TaskEvent(
                    task_id=task_id,
                    conversation_id=conversation_id,
                    event_type=EventType.CONTENT_FILES_DELIVERY,
                    data=FilesDeliveryData(
                        task_id=task_id,
                        files=files,
                        message=message or default_message,
                    ),
                )
            )
            logger.info(f"[文件交付] 事件发送成功 | task_id={task_id}")
        except Exception as e:
            logger.error(f"[文件交付] 事件发送失败: {e}", exc_info=True)


# 全局实例（懒加载）
_file_delivery_service: Optional[FileDeliveryService] = None


async def get_file_delivery_service() -> Optional[FileDeliveryService]:
    """获取文件交付服务实例"""
    global _file_delivery_service

    if _file_delivery_service is not None:
        return _file_delivery_service

    try:
        from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
        sandbox_service = await SandboxCompositionRoot.get_service()

        if sandbox_service is None:
            logger.info("[文件交付] 沙箱服务不可用，无法创建文件交付服务")
            return None

        _file_delivery_service = FileDeliveryService(sandbox_service)
        logger.info("[文件交付] 文件交付服务创建成功")
        return _file_delivery_service

    except Exception as e:
        logger.warning(f"[文件交付] 无法创建文件交付服务: {e}")
        return None
