"""
Mock 执行器实现

用于测试和开发环境的模拟执行器
"""

import asyncio
from src._shared.utils.logger import get_logger
from src.sandbox.domain.ports import IExecutor
from src.sandbox.domain.value_objects import ExecutionContext, ExecutionResult

logger = get_logger(__name__)


class MockExecutor:
    """Mock 执行器实现

    用于测试环境，模拟命令执行但不实际运行
    """

    def __init__(self):
        """初始化 Mock 执行器"""
        self._initialized = False
        logger.info("创建 Mock 执行器")

    async def initialize(self) -> None:
        """初始化执行器"""
        if self._initialized:
            return

        logger.info("初始化 Mock 执行器")
        await asyncio.sleep(0.1)  # 模拟初始化延迟
        self._initialized = True
        logger.info("✅ Mock 执行器初始化成功")

    async def execute(
        self,
        command: str,
        context: ExecutionContext,
    ) -> ExecutionResult:
        """模拟执行命令

        Args:
            command: 要执行的命令
            context: 执行上下文

        Returns:
            ExecutionResult: 模拟的执行结果
        """
        if not self._initialized:
            await self.initialize()

        logger.info(f"[Mock] 执行命令: {command}")

        # 模拟执行延迟
        await asyncio.sleep(0.1)

        # 返回模拟结果
        return ExecutionResult(
            stdout=f"[Mock] 命令执行成功: {command}\n",
            stderr="",
            returncode=0,
            execution_time=0.1,
        )

    async def read_file(
        self,
        path: str,
        context: ExecutionContext,
    ) -> str:
        """模拟读取文件

        Args:
            path: 文件路径
            context: 执行上下文

        Returns:
            str: 模拟的文件内容
        """
        if not self._initialized:
            await self.initialize()

        logger.info(f"[Mock] 读取文件: {path}")
        await asyncio.sleep(0.05)

        return f"[Mock] 文件内容: {path}\n这是模拟的文件内容。\n"

    async def write_file(
        self,
        path: str,
        content: str,
        context: ExecutionContext,
    ) -> bool:
        """模拟写入文件

        Args:
            path: 文件路径
            content: 文件内容
            context: 执行上下文

        Returns:
            bool: 是否成功
        """
        if not self._initialized:
            await self.initialize()

        logger.info(f"[Mock] 写入文件: {path} ({len(content)} 字节)")
        await asyncio.sleep(0.05)

        return True

    async def cleanup(self) -> None:
        """清理资源"""
        if not self._initialized:
            return

        logger.info("清理 Mock 执行器资源...")
        await asyncio.sleep(0.05)
        self._initialized = False
        logger.info("✅ Mock 执行器资源清理完成")

    async def health_check(self) -> bool:
        """健康检查

        Returns:
            bool: 是否健康
        """
        return self._initialized
