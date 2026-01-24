"""端口定义（Ports）

定义沙箱领域层依赖的外部接口（使用Protocol）。
这些是六边形架构中的"端口"，由基础设施层实现。
"""
from __future__ import annotations

from typing import Protocol

from .value_objects import ExecutionContext, ExecutionResult


class IExecutor(Protocol):
    """命令执行器端口

    职责：在隔离环境中执行命令
    """

    async def execute(
            self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """执行命令

        Args:
            command: 要执行的命令
            context: 执行上下文

        Returns:
            ExecutionResult: 执行结果
        """
        ...

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """读取文件

        Args:
            path: 文件路径
            context: 执行上下文

        Returns:
            str: 文件内容
        """
        ...

    async def write_file(
            self, path: str, content: str, context: ExecutionContext
    ) -> bool:
        """写入文件

        Args:
            path: 文件路径
            content: 文件内容
            context: 执行上下文

        Returns:
            bool: 是否成功
        """
        ...

    async def cleanup(self) -> None:
        """清理资源"""
        ...

    async def health_check(self) -> bool:
        """健康检查

        Returns:
            bool: 是否健康
        """
        ...


class ICommandValidator(Protocol):
    """命令验证器端口

    职责：验证命令的安全性
    """

    def validate(self, command: str) -> None:
        """验证命令

        Args:
            command: 要验证的命令

        Raises:
            ValidationError: 验证失败时抛出
        """
        ...

    def parse_command(self, command: str) -> list[str]:
        """解析命令为参数列表

        Args:
            command: 命令字符串

        Returns:
            list[str]: 参数列表
        """
        ...


class IPathValidator(Protocol):
    """路径验证器端口

    职责：验证文件路径的安全性
    """

    def validate(self, path: str, mode: str = "read") -> str:
        """验证路径

        Args:
            path: 要验证的路径
            mode: 访问模式（read/write）

        Returns:
            str: 验证后的路径（规范化）

        Raises:
            ValidationError: 验证失败时抛出
        """
        ...


class IAuditLogger(Protocol):
    """审计日志端口

    职责：记录安全相关的操作日志
    """

    def log_command_executed(
            self,
            command: str,
            session_id: str,
            mode: str,
            success: bool,
            **kwargs,
    ) -> None:
        """记录命令执行

        Args:
            command: 执行的命令
            session_id: 会话ID
            mode: 沙箱模式
            success: 是否成功
            **kwargs: 其他元数据
        """
        ...

    def log_command_blocked(
            self,
            command: str,
            session_id: str,
            mode: str,
            reason: str,
            **kwargs,
    ) -> None:
        """记录命令被阻止

        Args:
            command: 被阻止的命令
            session_id: 会话ID
            mode: 沙箱模式
            reason: 阻止原因
            **kwargs: 其他元数据
        """
        ...

    def log_file_access(
            self,
            path: str,
            session_id: str,
            mode: str,
            operation: str,
            success: bool,
            **kwargs,
    ) -> None:
        """记录文件访问

        Args:
            path: 文件路径
            session_id: 会话ID
            mode: 沙箱模式
            operation: 操作类型（read/write）
            success: 是否成功
            **kwargs: 其他元数据
        """
        ...
