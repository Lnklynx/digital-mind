"""
代码执行工具

允许 Agent 在安全的沙箱环境中执行代码
"""

import uuid
from typing import Any, Dict, Optional

from src._shared.utils.logger import get_logger
from src.sandbox.application.sandbox_service import SandboxApplicationService
from src.sandbox.domain.value_objects import SandboxMode

logger = get_logger(__name__)


class CodeExecutionTool:
    """代码执行工具

    允许 Agent 在沙箱中执行代码
    """

    name = "code_execution"
    description = "在安全的沙箱环境中执行 Python 代码"

    def __init__(self, sandbox_service: SandboxApplicationService):
        """初始化代码执行工具

        Args:
            sandbox_service: 沙箱应用服务
        """
        self.sandbox_service = sandbox_service

    async def execute(
        self,
        code: str,
        language: str = "python",
        timeout: int = 60,
    ) -> Dict[str, Any]:
        """执行代码

        Args:
            code: 要执行的代码
            language: 编程语言（目前仅支持 python）
            timeout: 超时时间（秒）

        Returns:
            dict: 执行结果
        """
        if language != "python":
            return {
                "success": False,
                "error": f"不支持的语言: {language}",
            }

        # 生成临时会话 ID
        session_id = f"agent-exec-{uuid.uuid4().hex[:8]}"

        try:
            # 构造 Python 命令
            # 使用 -c 参数执行代码
            command = f"python3 -c '{code}'"

            logger.info(f"执行代码 | session={session_id} | language={language}")

            # 执行代码
            result = await self.sandbox_service.execute_command(
                command=command,
                session_id=session_id,
                work_dir="/tmp",
                mode=SandboxMode.SERVER_SIDE,
                timeout=timeout,
                allow_network=False,
            )

            return {
                "success": result.success,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "execution_time": result.execution_time,
                "error": result.error,
            }

        except Exception as e:
            logger.error(f"代码执行失败: {e}")
            return {
                "success": False,
                "error": str(e),
            }


class ShellExecutionTool:
    """Shell 命令执行工具

    允许 Agent 在沙箱中执行 Shell 命令
    """

    name = "shell_execution"
    description = "在安全的沙箱环境中执行 Shell 命令"

    def __init__(self, sandbox_service: SandboxApplicationService):
        """初始化 Shell 执行工具

        Args:
            sandbox_service: 沙箱应用服务
        """
        self.sandbox_service = sandbox_service

    async def execute(
        self,
        command: str,
        timeout: int = 60,
        allow_network: bool = False,
    ) -> Dict[str, Any]:
        """执行 Shell 命令

        Args:
            command: 要执行的命令
            timeout: 超时时间（秒）
            allow_network: 是否允许网络访问

        Returns:
            dict: 执行结果
        """
        # 生成临时会话 ID
        session_id = f"agent-shell-{uuid.uuid4().hex[:8]}"

        try:
            logger.info(f"执行命令 | session={session_id} | command={command[:50]}")

            # 执行命令
            result = await self.sandbox_service.execute_command(
                command=command,
                session_id=session_id,
                work_dir="/tmp",
                mode=SandboxMode.SERVER_SIDE,
                timeout=timeout,
                allow_network=allow_network,
            )

            return {
                "success": result.success,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "execution_time": result.execution_time,
                "error": result.error,
            }

        except Exception as e:
            logger.error(f"命令执行失败: {e}")
            return {
                "success": False,
                "error": str(e),
            }


__all__ = [
    "CodeExecutionTool",
    "ShellExecutionTool",
]
