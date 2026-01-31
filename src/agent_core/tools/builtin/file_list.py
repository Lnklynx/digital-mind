"""文件列表工具 - 列出沙箱环境中的文件"""

import json

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class ListFilesTool(Tool):
    """列出沙箱中的文件和目录"""

    name = "list_files"
    description = """List files and directories in the sandboxed environment.

Capabilities:
- List files with details (name, size, modification time)
- Support file name pattern matching (e.g., *.py)
- Support recursive listing
- Path validation (restricted to /tmp)

Constraints:
- Only directories under /tmp are accessible"""

    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Directory path (relative to /tmp or absolute path under /tmp, default: /tmp)",
                "default": "/tmp"
            },
            "pattern": {
                "type": "string",
                "description": "File name pattern (optional, e.g., '*.py', '*.txt')"
            },
            "recursive": {
                "type": "boolean",
                "description": "Whether to list recursively (default: false)",
                "default": False
            }
        }
    }

    def __init__(
            self,
            conversation_id: str,
    ):
        self._conversation_id = conversation_id

    def _validate_path(self, path: str) -> tuple[bool, str]:
        """验证目录路径

        Args:
            path: 目录路径

        Returns:
            (是否有效, 规范化后的路径)
        """
        # 移除开头的 /
        path = path.lstrip('/')

        # 检查是否包含 ..（防止目录遍历）
        if '..' in path:
            raise ValueError("路径不能包含 '..'")

        # 如果不是以 tmp 开头，添加 tmp 前缀
        if not path.startswith('tmp'):
            path = f"tmp/{path}" if path else "tmp"

        # 返回绝对路径
        return True, f"/{path}"

    async def execute(
            self,
            path: str = "/tmp",
            pattern: str | None = None,
            recursive: bool = False,
            **kwargs
    ) -> ToolResult:
        """列出文件"""
        logger.info(f"列出文件 | conversation={self._conversation_id}, path={path}, pattern={pattern}, recursive={recursive}")

        try:
            # 验证路径
            _, normalized_path = self._validate_path(path)

            sandbox_service = await SandboxCompositionRoot.get_service()

            # 1. 检查目录是否存在
            check_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"test -d {normalized_path} && echo 'exists' || echo 'not_found'",
                timeout=5,
                allow_network=False,
            )

            if not check_result.success or 'not_found' in (check_result.stdout or ''):
                return ToolResult(output=f"[错误] 目录不存在: {normalized_path}")

            # 2. 构建列表命令
            if pattern:
                # 使用 find 命令进行模式匹配
                if recursive:
                    command = f"find {normalized_path} -name '{pattern}' -ls 2>/dev/null"
                else:
                    command = f"find {normalized_path} -maxdepth 1 -name '{pattern}' -ls 2>/dev/null"
            else:
                # 使用 ls 命令
                if recursive:
                    command = f"find {normalized_path} -ls 2>/dev/null"
                else:
                    command = f"ls -lah {normalized_path} 2>/dev/null"

            # 3. 执行列表命令
            list_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=command,
                timeout=30,
                allow_network=False,
            )

            if not list_result.success:
                return ToolResult(output=f"[错误] 列出文件失败: {list_result.error}")

            output = list_result.stdout or "(目录为空)"

            return ToolResult(
                output=output,
                raw_output=json.dumps({
                    "success": True,
                    "path": normalized_path,
                    "pattern": pattern,
                    "recursive": recursive,
                }, ensure_ascii=False)
            )

        except ValueError as e:
            logger.error(f"路径验证失败: {e}")
            return ToolResult(output=f"[错误] {e}")
        except Exception as e:
            logger.error(f"列出文件异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["ListFilesTool"]
