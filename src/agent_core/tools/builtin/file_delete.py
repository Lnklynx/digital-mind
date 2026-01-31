"""文件删除工具 - 删除沙箱环境中的文件"""

import json

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class DeleteFileTool(Tool):
    """删除沙箱中的文件或目录"""

    name = "delete_file"
    description = """Delete files or directories in the sandboxed environment.

Capabilities:
- Delete files or directories
- Support recursive deletion for directories
- Path validation (restricted to /tmp)
- Safety checks to prevent accidental deletion

Constraints:
- Only files/directories under /tmp can be deleted
- Cannot delete /tmp itself
- Recursive deletion requires explicit flag"""

    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File or directory path (relative to /tmp or absolute path under /tmp)"
            },
            "recursive": {
                "type": "boolean",
                "description": "Whether to delete directories recursively (default: false)",
                "default": False
            }
        },
        "required": ["path"]
    }

    def __init__(
            self,
            conversation_id: str,
    ):
        self._conversation_id = conversation_id

    def _validate_path(self, path: str) -> tuple[bool, str]:
        """验证文件路径

        Args:
            path: 文件路径

        Returns:
            (是否有效, 规范化后的路径)
        """
        # 移除开头的 /
        path = path.lstrip('/')

        # 检查是否包含 ..（防止目录遍历）
        if '..' in path:
            raise ValueError("路径不能包含 '..'")

        # 如果不是以 tmp 开头，添加 tmp 前缀
        if not path.startswith('tmp/'):
            path = f"tmp/{path}"

        # 不允许删除 /tmp 本身
        if path == 'tmp' or path == 'tmp/':
            raise ValueError("不能删除 /tmp 目录本身")

        # 返回绝对路径
        return True, f"/{path}"

    async def execute(
            self,
            path: str,
            recursive: bool = False,
            **kwargs
    ) -> ToolResult:
        """删除文件或目录"""
        logger.info(f"删除文件 | conversation={self._conversation_id}, path={path}, recursive={recursive}")

        try:
            # 验证路径
            _, normalized_path = self._validate_path(path)

            sandbox_service = await SandboxCompositionRoot.get_service()

            # 1. 检查文件/目录是否存在
            check_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"test -e {normalized_path} && echo 'exists' || echo 'not_found'",
                timeout=5,
                allow_network=False,
            )

            if not check_result.success or 'not_found' in (check_result.stdout or ''):
                return ToolResult(output=f"[错误] 文件或目录不存在: {normalized_path}")

            # 2. 检查是否为目录
            is_dir_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"test -d {normalized_path} && echo 'directory' || echo 'file'",
                timeout=5,
                allow_network=False,
            )

            is_directory = 'directory' in (is_dir_result.stdout or '')

            # 3. 构建删除命令
            if is_directory:
                if not recursive:
                    # 尝试删除空目录
                    command = f"rmdir {normalized_path}"
                else:
                    # 递归删除目录
                    command = f"rm -rf {normalized_path}"
            else:
                # 删除文件
                command = f"rm -f {normalized_path}"

            # 4. 执行删除
            delete_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=command,
                timeout=30,
                allow_network=False,
            )

            if not delete_result.success:
                error_msg = delete_result.error or delete_result.stderr or "删除失败"
                if "Directory not empty" in error_msg or "目录非空" in error_msg:
                    return ToolResult(
                        output=f"[错误] 目录非空，需要使用 recursive=true 进行递归删除"
                    )
                return ToolResult(output=f"[错误] 删除失败: {error_msg}")

            # 5. 验证删除
            verify_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"test -e {normalized_path} && echo 'still_exists' || echo 'deleted'",
                timeout=5,
                allow_network=False,
            )

            if 'still_exists' in (verify_result.stdout or ''):
                return ToolResult(output=f"[错误] 删除验证失败，文件仍然存在")

            file_type = "目录" if is_directory else "文件"
            return ToolResult(
                output=f"{file_type}已成功删除: {normalized_path}",
                raw_output=json.dumps({
                    "success": True,
                    "path": normalized_path,
                    "type": "directory" if is_directory else "file",
                    "recursive": recursive,
                }, ensure_ascii=False)
            )

        except ValueError as e:
            logger.error(f"路径验证失败: {e}")
            return ToolResult(output=f"[错误] {e}")
        except Exception as e:
            logger.error(f"删除文件异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["DeleteFileTool"]
