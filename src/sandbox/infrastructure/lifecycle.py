"""
沙箱生命周期管理器

管理沙箱服务的启动和关闭
"""

from typing import Optional

from src._shared.utils.logger import get_logger
from src._infrastructure.config import Settings
from src.sandbox.domain.ports import IExecutor
from src.sandbox.domain.value_objects import ExecutorType, ResourceLimits
from src.sandbox.infrastructure.executors import ExecutorFactory
from src.sandbox.application.sandbox_service import SandboxApplicationService

logger = get_logger(__name__)


class SandboxLifecycleManager:
    """沙箱生命周期管理器

    负责沙箱服务的初始化、启动和关闭
    """

    def __init__(self, settings: Settings):
        """初始化生命周期管理器

        Args:
            settings: 应用配置
        """
        self.settings = settings
        self.executor: Optional[IExecutor] = None
        self.app_service: Optional[SandboxApplicationService] = None

    async def startup(self) -> SandboxApplicationService:
        """启动沙箱服务

        Returns:
            SandboxApplicationService: 沙箱应用服务实例

        Raises:
            RuntimeError: 启动失败
        """
        try:
            executor_type_str = self.settings.sandbox_executor_type
            logger.info(f"初始化沙箱服务，执行器类型: {executor_type_str}")

            # 解析执行器类型
            try:
                executor_type = ExecutorType(executor_type_str)
            except ValueError:
                logger.error(f"不支持的执行器类型: {executor_type_str}")
                raise ValueError(f"不支持的执行器类型: {executor_type_str}")

            # 准备执行器配置
            config = self._prepare_executor_config(executor_type)

            # 验证配置
            ExecutorFactory.validate_config(executor_type, config)

            # 创建执行器
            self.executor = ExecutorFactory.create_executor(executor_type, config)
            logger.info(f"执行器创建成功: {type(self.executor).__name__}")

            # 初始化执行器
            if hasattr(self.executor, 'initialize'):
                await self.executor.initialize()

            # 创建基础设施组件
            from src.sandbox.infrastructure.validators import CommandValidator, PathValidator
            from src.sandbox.infrastructure.monitoring import SystemResourceMonitor
            from src.sandbox.infrastructure.persistence import (
                DockerContainerRepository,
                FileSystemWorkspaceRepository,
            )
            from src.security.audit import get_audit_logger
            from src.sandbox.domain.execution_service import ExecutionDomainService
            from src.sandbox.domain.container_pool_service import ContainerPoolDomainService
            from src.sandbox.domain.workspace_service import WorkspaceManagementDomainService

            logger.info("创建基础设施组件...")

            # 创建验证器
            command_validator = CommandValidator()
            path_validator = PathValidator()
            audit_logger = get_audit_logger()

            # 创建仓储
            container_repo = DockerContainerRepository()
            workspace_repo = FileSystemWorkspaceRepository()

            # 创建资源监控器
            resource_monitor = SystemResourceMonitor()

            # 创建资源限制配置
            resource_limits = ResourceLimits(
                max_cpu_percent=80.0,
                max_memory_percent=85.0,
                max_containers=self.settings.sandbox_max_containers,
                max_concurrent_executions=self.settings.sandbox_max_concurrent_executions,
            )

            logger.info("创建领域服务...")

            # 创建执行领域服务
            execution_service = ExecutionDomainService(
                executor=self.executor,
                command_validator=command_validator,
                path_validator=path_validator,
                audit_logger=audit_logger,
            )

            # 创建容器池领域服务
            container_pool_service = ContainerPoolDomainService(
                min_size=self.settings.sandbox_pool_min_size,
                max_size=self.settings.sandbox_pool_max_size,
                max_use_count=100,
                max_lifetime=3600,
            )

            # 创建工作区管理领域服务
            workspace_service = WorkspaceManagementDomainService(
                workspace_repo=workspace_repo,
                ttl_hours=24,
                max_size_mb=1024,
            )

            logger.info("创建应用服务...")

            # 创建沙箱应用服务
            self.app_service = SandboxApplicationService(
                container_pool_service=container_pool_service,
                workspace_service=workspace_service,
                execution_service=execution_service,
                container_repo=container_repo,
                workspace_repo=workspace_repo,
                resource_monitor=resource_monitor,
                resource_limits=resource_limits,
            )

            # 启动应用服务
            await self.app_service.start()

            logger.info("✅ 沙箱服务启动成功")
            return self.app_service

        except Exception as e:
            logger.error(f"沙箱服务启动失败: {e}")
            raise RuntimeError(f"沙箱服务启动失败: {e}")

    async def shutdown(self) -> None:
        """关闭沙箱服务"""
        logger.info("关闭沙箱服务...")

        try:
            # 停止应用服务
            if self.app_service:
                await self.app_service.stop()
                logger.info("应用服务已停止")

            # 清理执行器
            if self.executor:
                await self.executor.cleanup()
                logger.info("执行器已清理")

        except Exception as e:
            logger.error(f"关闭沙箱服务时出错: {e}")
        finally:
            self.executor = None
            self.app_service = None

        logger.info("✅ 沙箱服务已关闭")

    def _prepare_executor_config(self, executor_type: ExecutorType) -> dict:
        """准备执行器配置

        Args:
            executor_type: 执行器类型

        Returns:
            dict: 配置字典
        """
        if executor_type == ExecutorType.OPENSANDBOX:
            return {
                "base_url": self.settings.opensandbox_domain,
                "api_key": self.settings.opensandbox_api_key,
                "image": self.settings.opensandbox_image,
                "timeout": self.settings.opensandbox_timeout,
            }

        elif executor_type == ExecutorType.DOCKER:
            # Docker 配置（待实现）
            return {
                "image": self.settings.docker_sandbox_image,
                "memory_limit": self.settings.docker_sandbox_memory_limit,
                "cpu_quota": self.settings.docker_sandbox_cpu_quota,
            }

        elif executor_type == ExecutorType.MOCK:
            return {}

        else:
            return {}
