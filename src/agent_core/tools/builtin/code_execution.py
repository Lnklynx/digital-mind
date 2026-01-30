"""代码执行工具 - 在沙箱环境中执行 Python 代码"""

import json
import shlex

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class CodeExecutionTool(Tool):
    """在隔离沙箱中执行 Python 代码"""

    name = "code_execution"
    description = """Execute Python code in a sandboxed environment.

Capabilities:
- Data analysis, computation, file I/O
- String processing, format conversion
- Code testing and validation

Constraints:
- No network access
- Working directory: /tmp
- Auto-terminated on timeout"""

    parameters = {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "Python code to execute (single or multi-line)"
            },
            "timeout": {
                "type": "integer",
                "description": "Execution timeout in seconds (default: 60, max: 300)",
                "default": 60,
                "minimum": 1,
                "maximum": 300
            }
        },
        "required": ["code"]
    }

    def __init__(
            self,
            conversation_id: str,
    ):
        self._conversation_id = conversation_id

    async def execute(self, code: str, timeout: int = 60, **kwargs) -> ToolResult:
        """执行 Python 代码"""
        logger.info(f"执行 Python 代码 | conversation={self._conversation_id}")

        command = f"python3 -c {shlex.quote(code)}"

        try:
            sandbox_service = await SandboxCompositionRoot.get_service()
            result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=command,
                timeout=timeout,
                allow_network=False,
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
                    "execution_time": result.execution_time,
                    "error": result.error,
                }, ensure_ascii=False)
            )

        except Exception as e:
            logger.error(f"代码执行异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["CodeExecutionTool"]
