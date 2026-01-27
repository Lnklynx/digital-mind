"""执行领域服务

负责命令执行的核心业务逻辑，包含完整的安全流程。
"""
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from .ports import IExecutor, ICommandValidator, IPathValidator, IAuditLogger
    from .value_objects import ExecutionContext, ExecutionResult

logger = get_logger(__name__)


class ExecutionDomainService:
    """执行领域服务

    职责：
    - 安全执行命令（验证 → 执行 → 审计）
    - 安全读写文件（验证 → 操作 → 审计）
    """

    def __init__(
            self,
            executor: "IExecutor",
            command_validator: "ICommandValidator",
            path_validator: "IPathValidator",
            audit_logger: "IAuditLogger",
    ):
        self.executor = executor
        self.command_validator = command_validator
        self.path_validator = path_validator
        self.audit_logger = audit_logger

    async def execute_command_safely(
            self, command: str, context: "ExecutionContext"
    ) -> "ExecutionResult":
        """安全执行命令

        完整流程：
        1. 验证命令安全性
        2. 执行命令
        3. 记录审计日志

        Args:
            command: 要执行的命令
            context: 执行上下文

        Returns:
            ExecutionResult: 执行结果
        """
        from .value_objects import ExecutionResult

        # 1. 验证命令
        try:
            self.command_validator.validate(command)
        except Exception as e:
            # 记录阻止
            self.audit_logger.log_command_blocked(
                command=command,
                session_id=context.session_id,
                mode=context.mode.value,
                reason=str(e),
                risk_level="HIGH",
            )

            return ExecutionResult(
                returncode=1,
                error=f"命令验证失败: {e}",
            )

        # 2. 执行命令
        try:
            result = await self.executor.execute(command, context)

            # 3. 记录审计
            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=context.mode.value,
                success=result.success,
                execution_time=result.execution_time,
            )

            return result

        except Exception as e:
            logger.error(f"命令执行失败: {e}")

            # 记录失败
            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=context.mode.value,
                success=False,
                error=str(e),
            )

            return ExecutionResult(
                returncode=1,
                error=str(e),
            )

    async def read_file_safely(
            self, path: str, context: "ExecutionContext"
    ) -> str:
        """安全读取文件

        完整流程：
        1. 验证路径安全性
        2. 读取文件
        3. 记录审计日志

        Args:
            path: 文件路径
            context: 执行上下文

        Returns:
            str: 文件内容

        Raises:
            Exception: 读取失败时抛出
        """
        # 1. 验证路径
        try:
            validated_path = self.path_validator.validate(path, mode="read")
        except Exception as e:
            # 记录阻止
            self.audit_logger.log_file_access(
                path=path,
                session_id=context.session_id,
                mode=context.mode.value,
                operation="read",
                success=False,
                reason=str(e),
            )
            raise

        # 2. 读取文件
        try:
            content = await self.executor.read_file(validated_path, context)

            # 3. 记录审计
            self.audit_logger.log_file_access(
                path=validated_path,
                session_id=context.session_id,
                mode=context.mode.value,
                operation="read",
                success=True,
            )

            return content

        except Exception as e:
            self.audit_logger.log_file_access(
                path=validated_path,
                session_id=context.session_id,
                mode=context.mode.value,
                operation="read",
                success=False,
                error=str(e),
            )
            raise

    async def write_file_safely(
            self, path: str, content: str, context: "ExecutionContext"
    ) -> bool:
        """安全写入文件

        完整流程：
        1. 验证路径安全性
        2. 写入文件
        3. 记录审计日志

        Args:
            path: 文件路径
            content: 文件内容
            context: 执行上下文

        Returns:
            bool: 是否成功

        Raises:
            Exception: 写入失败时抛出
        """
        # 1. 验证路径
        try:
            validated_path = self.path_validator.validate(path, mode="write")
        except Exception as e:
            # 记录阻止
            self.audit_logger.log_file_access(
                path=path,
                session_id=context.session_id,
                mode=context.mode.value,
                operation="write",
                success=False,
                reason=str(e),
            )
            raise

        # 2. 写入文件
        try:
            success = await self.executor.write_file(validated_path, content, context)

            # 3. 记录审计
            self.audit_logger.log_file_access(
                path=validated_path,
                session_id=context.session_id,
                mode=context.mode.value,
                operation="write",
                success=success,
                size=len(content),
            )

            return success

        except Exception as e:
            self.audit_logger.log_file_access(
                path=validated_path,
                session_id=context.session_id,
                mode=context.mode.value,
                operation="write",
                success=False,
                error=str(e),
            )
            raise
