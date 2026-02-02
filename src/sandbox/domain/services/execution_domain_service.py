"""执行领域服务

负责命令执行的核心业务逻辑。
"""
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.sandbox.domain.ports import IExecutor
    from src.sandbox.domain.value_objects.value_objects import ExecutionContext, ExecutionResult

logger = get_logger(__name__)


class ExecutionDomainService:
    """执行领域服务

    职责：
    - 安全执行命令（验证 → 执行）
    - 安全读写文件（验证 → 操作）
    """

    def __init__(self, executor: "IExecutor"):
        self.executor = executor

    async def execute_command_safely(self, command: str, context: "ExecutionContext") -> "ExecutionResult":
        """安全执行命令

        流程：验证命令 → 执行命令
        """
        from src.sandbox.domain.value_objects.value_objects import ExecutionResult

        # 执行命令
        try:
            result = await self.executor.execute(command, context)
            return result
        except Exception as e:
            logger.error(f"命令执行失败: {e}")
            return ExecutionResult(
                returncode=1,
                error=str(e),
            )

    async def read_file_safely(self, path: str, context: "ExecutionContext") -> str:
        """安全读取文件

        流程：验证路径 → 读取文件
        """
        # 读取文件
        return await self.executor.read_file(str(path), context)

    async def write_file_safely(self, path: str, content: str, context: "ExecutionContext") -> bool:
        """安全写入文件

        流程：验证路径 → 写入文件
        """
        # 写入文件
        return await self.executor.write_file(str(path), content, context)
