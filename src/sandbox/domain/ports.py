"""端口定义（Ports）

定义沙箱领域层依赖的外部接口（使用Protocol）。
这些是六边形架构中的"端口"，由基础设施层实现。
"""
from __future__ import annotations

from typing import Protocol, Any

from src.sandbox.domain.value_objects.value_objects import ExecutionContext, ExecutionResult


class ISandboxInstance(Protocol):
    """沙箱实例接口（底层容器实例）

    职责：定义底层容器实例的接口
    """

    @property
    def sandbox_id(self) -> str:
        """沙箱实例ID"""
        ...

    @property
    def commands(self) -> Any:
        """命令执行接口"""
        ...


class IExecutor(Protocol):
    """命令执行器端口

    职责：在隔离环境中执行命令
    """

    async def execute(self, command: str, context: ExecutionContext) -> ExecutionResult:
        """执行命令"""
        ...

    async def write_file(self, path: str, content: str, context: ExecutionContext) -> bool:
        """写入文件"""
        ...

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """读取文件"""
        ...

    async def cleanup(self) -> None:
        """清理资源"""
        ...

    async def health_check(self) -> bool:
        """健康检查"""
        ...
