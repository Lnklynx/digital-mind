"""文件写入工具 - 向沙箱环境中写入文件"""

import json

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class WriteFileTool(Tool):
    """向沙箱中写入文件内容"""

    name = "write_file"
    description = """Write content to a file in the sandboxed environment.

Capabilities:
- Write text files with specified encoding
- Create parent directories automatically
- Support append mode
- Path validation (restricted to /home/workspace)

Constraints:
- Only files under /home/workspace can be written
- Parent directories will be created if needed"""

    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File path (relative to /home/workspace or absolute path under /home/workspace)"
            },
            "content": {
                "type": "string",
                "description": "File content to write"
            },
            "encoding": {
                "type": "string",
                "description": "File encoding (default: utf-8)",
                "default": "utf-8"
            },
            "mode": {
                "type": "string",
                "description": "Write mode: 'write' (overwrite) or 'append' (default: write)",
                "enum": ["write", "append"],
                "default": "write"
            }
        },
        "required": ["path", "content"]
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
            content: str,
            encoding: str = "utf-8",
            mode: str = "write",
            **kwargs
    ) -> ToolResult:
        """写入文件内容"""
        logger.info(f"写入文件 | conversation={self._conversation_id}, path={path}, mode={mode}")

        try:
            # 验证路径
            _, normalized_path = self._validate_path(path)

            sandbox_service = await SandboxCompositionRoot.get_service()

            # 1. 创建父目录
            parent_dir = normalized_path.rsplit('/', 1)[0]
            if parent_dir:
                mkdir_result = await sandbox_service.execute_in_session(
                    conversation_id=self._conversation_id,
                    command=f"mkdir -p {parent_dir}",
                    timeout=5,
                    allow_network=False,
                )

                if not mkdir_result.success:
                    return ToolResult(output=f"[错误] 创建父目录失败: {mkdir_result.error}")

            # 2. 写入文件
            # 使用 cat 和 heredoc 写入文件，避免引号转义问题
            redirect_op = ">>" if mode == "append" else ">"
            write_command = f"""cat {redirect_op} {normalized_path} << 'FILE_CONTENT_EOF'
{content}
FILE_CONTENT_EOF"""

            write_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=write_command,
                timeout=30,
                allow_network=False,
            )

            if not write_result.success:
                return ToolResult(output=f"[错误] 写入文件失败: {write_result.error}")

            # 3. 验证写入
            verify_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"test -f {normalized_path} && echo 'success' || echo 'failed'",
                timeout=5,
                allow_network=False,
            )

            if not verify_result.success or 'failed' in (verify_result.stdout or ''):
                return ToolResult(output=f"[错误] 文件写入验证失败")

            return ToolResult(
                output=f"文件已成功写入: {normalized_path}",
                raw_output=json.dumps({
                    "success": True,
                    "path": normalized_path,
                    "mode": mode,
                    "size": len(content.encode(encoding)),
                }, ensure_ascii=False)
            )

        except ValueError as e:
            logger.error(f"路径验证失败: {e}")
            return ToolResult(output=f"[错误] {e}")
        except Exception as e:
            logger.error(f"写入文件异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["WriteFileTool"]
