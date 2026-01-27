"""
执行器工厂

根据配置创建不同类型的执行器实例
"""

from typing import Dict, Any

from src._shared.utils.logger import get_logger
from src.sandbox.domain.ports import IExecutor
from src.sandbox.domain.value_objects import ExecutorType
from src.sandbox.infrastructure.executors.opensandbox_executor import OpenSandboxExecutor
from src.sandbox.infrastructure.executors.mock_executor import MockExecutor

logger = get_logger(__name__)


class ExecutorFactory:
    """执行器工厂

    根据执行器类型创建对应的执行器实例
    """

    @staticmethod
    def create_executor(
        executor_type: ExecutorType,
        config: Dict[str, Any],
    ) -> IExecutor:
        """创建执行器实例

        Args:
            executor_type: 执行器类型
            config: 配置字典

        Returns:
            IExecutor: 执行器实例

        Raises:
            ValueError: 不支持的执行器类型
        """
        logger.info(f"创建执行器: {executor_type}")

        if executor_type == ExecutorType.OPENSANDBOX:
            return OpenSandboxExecutor(
                base_url=config.get("base_url", "localhost:8080"),
                api_key=config.get("api_key"),
                image=config.get("image", "opensandbox/code-interpreter:v1.0.1"),
                timeout=config.get("timeout", 300),
            )

        elif executor_type == ExecutorType.DOCKER:
            # Docker 执行器实现（待实现）
            logger.warning("Docker 执行器尚未实现，使用 Mock 执行器")
            return MockExecutor()

        elif executor_type == ExecutorType.MOCK:
            return MockExecutor()

        else:
            raise ValueError(f"不支持的执行器类型: {executor_type}")

    @staticmethod
    def validate_config(executor_type: ExecutorType, config: Dict[str, Any]) -> None:
        """验证配置

        Args:
            executor_type: 执行器类型
            config: 配置字典

        Raises:
            ValueError: 配置无效
        """
        if executor_type == ExecutorType.OPENSANDBOX:
            if not config.get("base_url"):
                raise ValueError("OpenSandbox 执行器需要 base_url 配置")

        elif executor_type == ExecutorType.DOCKER:
            # Docker 配置验证（待实现）
            pass

        elif executor_type == ExecutorType.MOCK:
            # Mock 执行器无需配置
            pass
