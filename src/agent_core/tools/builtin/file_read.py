"""文件读取工具 - 从沙箱环境中读取文件"""

import json

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class ReadFileTool(Tool):
    """从沙箱中读取文件内容"""

    name = "read_file"
    description = """Read file content from the sandboxed environment.

Capabilities:
- Read text files with specified encoding
- Size limit protection (default 1MB)
- Path validation (restricted to /home/workspace)

Constraints:
- Only files under /home/workspace are accessible
- Files larger than max_size will be rejected
- Binary files should use appropriate encoding"""

    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File path (relative to /home/workspace or absolute path under /home/workspace)"
            },
            "encoding": {
                "type": "string",
                "description": "File encoding (default: utf-8)",
                "default": "utf-8"
            },
            "max_size": {
                "type": "integer",
                "description": "Maximum file size in bytes (default: 1MB, max: 10MB)",
                "default": 1048576,
                "minimum": 1,
                "maximum": 10485760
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

        # 如果不是以 home/workspace 开头，添加前缀
        if not path.startswith('home/workspace/'):
            path = f"home/workspace/{path}"

        # 返回绝对路径
        return True, f"/{path}"

    async def execute(
            self,
            path: str,
            encoding: str = "utf-8",
            max_size: int = 1048576,
            **kwargs
    ) -> ToolResult:
        """读取文件内容"""
        logger.info(f"读取文件 | conversation={self._conversation_id}, path={path}")

        try:
            # 验证路径
            _, normalized_path = self._validate_path(path)

            sandbox_service = await SandboxCompositionRoot.get_service()

            # 1. 检查文件是否存在
            check_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"test -f {normalized_path} && echo 'exists' || echo 'not_found'",
                timeout=5,
                allow_network=False,
            )

            if not check_result.success or 'not_found' in (check_result.stdout or ''):
                return ToolResult(output=f"[错误] 文件不存在: {normalized_path}")

            # 2. 检查文件大小
            size_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"stat -c %s {normalized_path} 2>/dev/null || stat -f %z {normalized_path}",
                timeout=5,
                allow_network=False,
            )

            if size_result.success and size_result.stdout:
                try:
                    file_size = int(size_result.stdout.strip())
                    if file_size > max_size:
                        return ToolResult(
                            output=f"[错误] 文件过大: {file_size} 字节 (最大: {max_size} 字节)"
                        )
                except ValueError:
                    logger.warning(f"无法解析文件大小: {size_result.stdout}")

            # 3. 读取文件内容
            read_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"cat {normalized_path}",
                timeout=30,
                allow_network=False,
            )

            if not read_result.success:
                return ToolResult(output=f"[错误] 读取文件失败: {read_result.error}")

            content = read_result.stdout or ""

            return ToolResult(
                output=content,
                raw_output=json.dumps({
                    "success": True,
                    "path": normalized_path,
                    "size": len(content.encode(encoding)),
                    "encoding": encoding,
                }, ensure_ascii=False)
            )

        except ValueError as e:
            logger.error(f"路径验证失败: {e}")
            return ToolResult(output=f"[错误] {e}")
        except Exception as e:
            logger.error(f"读取文件异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["ReadFileTool"]
