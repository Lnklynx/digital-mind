"""沙箱模块组合根

负责构建和管理沙箱应用服务的全局实例。
遵循 DDD 组合根模式，将依赖组装与生命周期管理集中在一处。
"""

from typing import Dict, Any, Optional, TYPE_CHECKING

from src._infrastructure.config import Settings, get_settings
from src._shared.utils.logger import get_logger
from src.sandbox.domain.value_objects import ExecutorType, ResourceLimits

if TYPE_CHECKING:
    from src.sandbox.application import SandboxApplicationService

logger = get_logger(__name__)


class SandboxCompositionRoot:
    """沙箱模块组合根

    职责：
    - 构建完整的 SandboxApplicationService 实例
    - 管理全局单例生命周期
    - 协调所有基础设施组件的创建
    """

    _instance: Optional["SandboxApplicationService"] = None

    @classmethod
    async def get_service(cls) -> Optional["SandboxApplicationService"]:
        """获取全局沙箱服务实例"""
        if cls._instance is not None:
            return cls._instance

        cls._instance = await cls._build_service()
        return cls._instance

    @classmethod
    async def shutdown(cls) -> None:
        """关闭全局沙箱服务"""
        if cls._instance is None:
            return

        logger.info("关闭沙箱服务...")

        try:
            if cls._instance.container_pool:
                await cls._instance.container_pool.stop()
                logger.info("容器池已停止")

            cls._instance = None
            logger.info("沙箱服务已关闭")
        except Exception as e:
            logger.error(f"关闭沙箱服务时出错: {e}")

    @classmethod
    async def _build_service(cls, ) -> Optional["SandboxApplicationService"]:
        """构建沙箱应用服务实例"""
        settings = get_settings()

        # 如果未启用沙箱，返回 None
        if not settings.sandbox_executor_type:
            logger.info("沙箱服务未启用")
            return None

        try:
            logger.info("初始化沙箱应用服务...")

            # 延迟导入，避免循环依赖
            from src.sandbox.application import SandboxApplicationService
            from src.sandbox.infrastructure.executors import ExecutorFactory
            from src.sandbox.infrastructure.validators import SecurityValidator
            from src.sandbox.infrastructure.monitoring import SystemResourceMonitor
            from src.sandbox.infrastructure.adapters import OpenSandboxAdapter
            from src.sandbox.domain.execution_service import ExecutionDomainService
            from src.sandbox.domain.container_pool_domain_service import (
                ContainerPoolDomainService,
            )

            # 解析执行器类型
            executor_type_str = settings.sandbox_executor_type
            try:
                executor_type = ExecutorType(executor_type_str)
            except ValueError:
                logger.error(f"不支持的执行器类型: {executor_type_str}")
                return None

            # 准备执行器配置
            config = cls._prepare_executor_config(settings, executor_type)

            # 验证配置
            ExecutorFactory.validate_config(executor_type, config)

            # 创建执行器
            executor = ExecutorFactory.create_executor(executor_type, config)
            logger.info(f"执行器创建成功: {type(executor).__name__}")

            # 创建安全校验器
            security_validator = SecurityValidator(
                work_dir=settings.sandbox_workspace_base_dir
            )

            # 创建容器适配器
            container_adapter = OpenSandboxAdapter(
                base_url=config["base_url"],
                api_key=config.get("api_key"),
                image=config.get("image", "opensandbox/code-interpreter:v1.0.1"),
                timeout=config.get("timeout", 300),
            )
            logger.info("使用 OpenSandbox 适配器")

            # 创建其他组件
            resource_monitor = SystemResourceMonitor()

            resource_limits = ResourceLimits(
                max_cpu_percent=90.0,
                max_memory_percent=85.0,
                max_containers=settings.sandbox_max_containers,
                max_concurrent_executions=settings.sandbox_max_concurrent_executions,
            )

            # 创建执行领域服务
            execution_service = ExecutionDomainService(
                executor=executor,
                security_validator=security_validator,
            )

            # 创建全局容器池
            container_pool = ContainerPoolDomainService(
                container_repo=container_adapter,
                min_size=0,
                max_size=settings.sandbox_pool_max_size,
                max_use_count=100,
                max_lifetime_seconds=3600,
            )

            await container_pool.start()

            # 创建工作区同步服务（可选）
            workspace_sync_service = None
            try:
                from src.sandbox.infrastructure.workspace_sync import (
                    get_workspace_sync_service,
                )
                workspace_sync_service = get_workspace_sync_service()
                if workspace_sync_service:
                    logger.info("工作区同步服务已启用（MinIO）")
                else:
                    logger.info("工作区同步服务未启用（MinIO 未配置）")
            except Exception as e:
                logger.warning(f"工作区同步服务初始化失败: {e}")

            # 创建沙箱应用服务
            service = SandboxApplicationService(
                container_pool=container_pool,
                execution_service=execution_service,
                resource_monitor=resource_monitor,
                resource_limits=resource_limits,
                workspace_base_dir=settings.sandbox_workspace_base_dir,
                workspace_sync_service=workspace_sync_service,
            )

            logger.info("沙箱应用服务初始化完成")
            return service

        except Exception as e:
            logger.error(f"沙箱应用服务初始化失败: {e}")
            return None

    @staticmethod
    def _prepare_executor_config(
            settings: Settings,
            executor_type: ExecutorType
    ) -> Dict[str, Any]:
        """准备执行器配置"""
        if executor_type == ExecutorType.OPENSANDBOX:
            return {
                "base_url": settings.opensandbox_domain,
                "api_key": settings.opensandbox_api_key,
                "image": settings.opensandbox_image,
                "timeout": settings.opensandbox_timeout,
            }
        return {}


async def get_sandbox_manager() -> Optional["SandboxApplicationService"]:
    """获取全局沙箱管理器实例（便捷函数）"""
    return await SandboxCompositionRoot.get_service()


async def shutdown_sandbox_manager() -> None:
    """关闭全局沙箱管理器（便捷函数）"""
    await SandboxCompositionRoot.shutdown()
