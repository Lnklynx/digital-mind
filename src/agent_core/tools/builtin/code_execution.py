"""代码执行工具 - 在沙箱环境中执行 Python 代码"""

import json
import uuid

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class CodeExecutionTool(Tool):
    """在隔离沙箱中执行 Python 代码"""

    name = "execute_code"
    description = """Execute Python code in a sandboxed environment.

Capabilities:
- Data analysis, computation, file I/O
- String processing, format conversion
- Code testing and validation
- Multi-line code with complex indentation
- Local module imports (within execution directory)

Constraints:
- No network access
- Working directory: /home/workspace/code_exec_{uuid}
- Auto-terminated on timeout"""

    parameters = {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "Python code to execute (supports multi-line code with proper indentation)"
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

        # 生成唯一的执行目录
        exec_id = str(uuid.uuid4())[:8]
        exec_dir = f"/home/workspace/code_exec_{exec_id}"
        code_file = f"{exec_dir}/main.py"

        try:
            sandbox_service = await SandboxCompositionRoot.get_service()

            # 1. 创建执行目录
            mkdir_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=f"mkdir -p {exec_dir}",
                timeout=5,
                allow_network=False,
            )

            if not mkdir_result.success:
                return ToolResult(output=f"[错误] 创建执行目录失败: {mkdir_result.error}")

            # 2. 写入代码文件
            # 使用 cat 和 heredoc 写入文件，避免引号转义问题
            write_command = f"""cat > {code_file} << 'PYTHON_CODE_EOF'
{code}
PYTHON_CODE_EOF"""

            write_result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=write_command,
                timeout=5,
                allow_network=False,
            )

            if not write_result.success:
                return ToolResult(output=f"[错误] 写入代码文件失败: {write_result.error}")

            # 3. 执行代码
            exec_command = f"cd {exec_dir} && python3 main.py"
            result = await sandbox_service.execute_in_session(
                conversation_id=self._conversation_id,
                command=exec_command,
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
                    "exec_dir": exec_dir,
                }, ensure_ascii=False)
            )

        except Exception as e:
            logger.error(f"代码执行异常: {e}")
            return ToolResult(output=f"[异常] {e}")


__all__ = ["CodeExecutionTool"]
