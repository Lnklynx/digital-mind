"""Shell 执行工具 - 在沙箱环境中执行 Shell 命令"""

from src._shared.utils.logger import get_logger
from ..context import ToolResult
from .sandbox_base import SandboxExecutionTool

logger = get_logger(__name__)


class ShellExecutionTool(SandboxExecutionTool):
    """在隔离沙箱中执行 Shell 命令

    与 CodeExecutionTool 的区别：
    - 直接执行 Shell 命令，支持管道和重定向
    - 网络访问可配置
    """

    name = "shell_execution"
    description = """Execute shell commands in a sandboxed environment.

Capabilities:
- File operations (ls, mkdir, cp, mv, rm)
- Text processing (grep, sed, awk, cat)
- System queries (ps, df, env)
- Pipes and redirects supported

Constraints:
- Network disabled by default (enable via allow_network)
- Working directory: /tmp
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
            }
        },
        "required": ["command"]
    }

    async def execute(
        self,
        command: str,
        timeout: int = 60,
        allow_network: bool = False,
        **kwargs
    ) -> ToolResult:
        """执行 Shell 命令"""
        logger.info(f"执行 Shell 命令 | conversation={self._conversation_id}")

        try:
            return await self._run_in_sandbox(command, timeout, allow_network)
        except Exception as e:
            logger.error(f"命令执行异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["ShellExecutionTool"]
