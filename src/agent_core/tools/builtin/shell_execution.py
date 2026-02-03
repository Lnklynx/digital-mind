"""Shell 执行工具 - 在沙箱环境中执行 Shell 命令"""

import json

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class ShellExecutionTool(Tool):
    """在隔离沙箱中执行 Shell 命令"""

    name = "execute_shell"
    description = """Execute shell commands in a sandboxed environment.

Capabilities:
- File operations (ls, mkdir, cp, mv, rm)
- Text processing (grep, sed, awk, cat)
- System queries (ps, df, env)
- Pipes and redirects supported
- Custom working directory (relative to /home/workspace)

Constraints:
- Network disabled by default (enable via allow_network)
- Working directory: /home/workspace (or custom path under /home/workspace)
- Auto-terminated on timeout"""

    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "Shell command to execute (supports pipes and redirects)"
            },
            "timeout": {
                "type": "integer",
                "description": "Execution timeout in seconds (default: 60, max: 300)",
                "default": 60,
                "minimum": 1,
                "maximum": 300
            },
            "allow_network": {
                "type": "boolean",
                "description": "Enable network access (default: false)",
                "default": False
            },
            "working_dir": {
                "type": "string",
                "description": "Working directory relative to /home/workspace (e.g., 'mydir' -> /home/workspace/mydir). Cannot contain '..'."
            }
        },
        "required": ["command"]
    }

    def __init__(self, conversation_id: str, ):
        self._conversation_id = conversation_id

    async def execute(
            self,
            command: str,
            timeout: int = 60,
            allow_network: bool = False,
            working_dir: str | None = None,
            **kwargs
    ) -> ToolResult:
        """执行 Shell 命令"""
        try:
            # 处理工作目录
            abs_working_dir = None
            if working_dir:
                # 移除开头的 /
                working_dir = working_dir.lstrip('/')

                # 验证路径不包含 ..（防止目录遍历）
                if '..' in working_dir:
                    return ToolResult(output="[错误] 工作目录不能包含 '..'")

                # 拼接为绝对路径
                abs_working_dir = f"/home/workspace/{working_dir}"

                # 修改命令，先切换到工作目录
                command = f"cd {abs_working_dir} && {command}"

            sandbox_service = await SandboxCompositionRoot.get_service()
            result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=command,
                timeout=timeout,
                allow_network=allow_network,
            )

            output = result.stdout or "(无输出)" if result.success else f"[错误] {result.error or '执行失败'}"
            if result.stderr:
                output += f"\n[stderr] {result.stderr}"

            return ToolResult(
                output=output,
                raw_output=json.dumps({
                    "success": result.success,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "error": result.error,
                    "working_dir": abs_working_dir if working_dir else "/home/workspace",
                }, ensure_ascii=False)
            )
        except Exception as e:
            logger.error(f"命令执行异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["ShellExecutionTool"]
