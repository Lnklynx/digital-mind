"""端口定义（Ports）

定义沙箱领域层依赖的外部接口（使用Protocol）。
这些是六边形架构中的"端口"，由基础设施层实现。
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, List

from .value_objects import ExecutionContext, ExecutionResult


class IExecutor(Protocol):
    """命令执行器端口

    职责：在隔离环境中执行命令
    """

    async def execute(
            self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """执行命令"""
        ...

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """读取文件"""
        ...

    async def write_file(
            self, path: str, content: str, context: ExecutionContext
    ) -> bool:
        """写入文件"""
        ...

    async def cleanup(self) -> None:
        """清理资源"""
        ...

    async def health_check(self) -> bool:
        """健康检查"""
        ...


class ISecurityValidator(Protocol):
    """安全校验器端口

    职责：校验命令和路径的安全性
    """

    def validate_command(self, command: str) -> None:
        """校验命令安全性

        Raises:
            ValidationError: 校验失败
        """
        ...

    def validate_path(self, path: str, mode: str = "read") -> Path:
        """校验路径安全性

        Returns:
            Path: 规范化后的路径

        Raises:
            ValidationError: 校验失败
        """
        ...

    def parse_command(self, command: str) -> List[str]:
        """解析命令为参数列表"""
        ...


# 向后兼容别名
ICommandValidator = ISecurityValidator
IPathValidator = ISecurityValidator
