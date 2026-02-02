"""
执行器工厂

根据配置创建不同类型的执行器实例
"""

from typing import Dict, Any

from src._shared.utils.logger import get_logger
from src.sandbox.domain.ports import IExecutor
from src.sandbox.domain.value_objects.value_objects import ExecutorType
from src.sandbox.infrastructure.executors.opensandbox_executor import OpenSandboxExecutor

logger = get_logger(__name__)


class ExecutorFactory:
    """执行器工厂"""

    @staticmethod
    def create_executor(
            executor_type: ExecutorType,
            config: Dict[str, Any],
    ) -> IExecutor:
        """创建执行器实例"""
        logger.info(f"创建执行器: {executor_type}")

        if executor_type == ExecutorType.OPENSANDBOX:
            return OpenSandboxExecutor(
                base_url=config.get("base_url", "localhost:8080"),
                api_key=config.get("api_key"),
                image=config.get("image", "opensandbox/agent-sandbox:latest"),
                timeout=config.get("timeout", 300),
                env=config.get("env"),
            )

        raise ValueError(f"不支持的执行器类型: {executor_type}")

    @staticmethod
    def validate_config(executor_type: ExecutorType, config: Dict[str, Any]) -> None:
        """验证配置"""
        if executor_type == ExecutorType.OPENSANDBOX:
            if not config.get("base_url"):
                raise ValueError("OpenSandbox 执行器需要 base_url 配置")
