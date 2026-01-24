"""
Main sandbox service orchestrator.

Integrates all components:
- Container pool management
- Resource monitoring
- Cleanup service
- Health checking
- Metrics collection
"""

import asyncio
import logging
import signal
from datetime import datetime
from typing import Optional, Dict
from pathlib import Path

from src.security.container_pool import ContainerPool, ContainerPoolConfig
from src.security.resource_monitor import ResourceMonitor, ResourceLimits, RateLimitConfig
from src.security.cleanup_service import CleanupService
from src.security.sandbox_executor import ExecutionContext, ExecutionResult, SandboxMode
from src.security.audit import get_audit_logger
from src._infrastructure.config import get_settings

logger = logging.getLogger(__name__)


class SandboxServiceConfig:
    """Complete sandbox service configuration"""

    def __init__(self):
        """Load configuration from settings"""
        try:
            settings = get_settings()

            # Container pool config
            self.pool_min_size = 2
            self.pool_max_size = settings.sandbox.server_mode.resource_limits.max_concurrent_containers or 20
            self.pool_image = settings.sandbox.server_mode.docker.image
            self.pool_memory_limit = settings.sandbox.server_mode.docker.memory_limit
            self.pool_cpu_quota = settings.sandbox.server_mode.docker.cpu_quota

            # Resource limits
            self.max_cpu_percent = 80.0
            self.max_memory_percent = 85.0
            self.max_concurrent_executions = 20

            # Cleanup config
            self.workspace_base = settings.sandbox.server_mode.workspace.base_dir
            self.workspace_ttl_hours = settings.sandbox.server_mode.workspace.ttl_hours
            self.cleanup_interval_minutes = 15

            # Rate limiting
            self.max_requests_per_minute = 100
            self.max_requests_per_session_per_minute = 10

        except Exception as e:
            logger.warning(f"Failed to load config from settings: {e}, using defaults")

            # Defaults
            self.pool_min_size = 2
            self.pool_max_size = 20
            self.pool_image = "cowork-sandbox:latest"
            self.pool_memory_limit = "512m"
            self.pool_cpu_quota = 30000

            self.max_cpu_percent = 80.0
            self.max_memory_percent = 85.0
            self.max_concurrent_executions = 20

            self.workspace_base = "/var/lib/cowork/workspaces"
            self.workspace_ttl_hours = 24
            self.cleanup_interval_minutes = 15

            self.max_requests_per_minute = 100
            self.max_requests_per_session_per_minute = 10


class SandboxService:
    """
    Main sandbox service orchestrator.

    Manages all sandbox infrastructure:
    - Container pool
    - Resource monitoring
    - Cleanup service
    - Health checking
    - Metrics collection
    """

    def __init__(self, config: Optional[SandboxServiceConfig] = None):
        """
        Initialize sandbox service.

        Args:
            config: Service configuration
        """
        self.config = config or SandboxServiceConfig()

        # Components
        self.container_pool: Optional[ContainerPool] = None
        self.resource_monitor: Optional[ResourceMonitor] = None
        self.cleanup_service: Optional[CleanupService] = None

        # State
        self._running = False
        self._start_time: Optional[datetime] = None

        # Audit logger
        self.audit_logger = get_audit_logger()

        logger.info("SandboxService initialized")

    async def start(self):
        """Start the sandbox service"""
        if self._running:
            logger.warning("Service already running")
            return

        logger.info("Starting SandboxService...")
        self._start_time = datetime.now()

        try:
            # Initialize container pool
            pool_config = ContainerPoolConfig(
                min_size=self.config.pool_min_size,
                max_size=self.config.pool_max_size,
                image=self.config.pool_image,
                memory_limit=self.config.pool_memory_limit,
                cpu_quota=self.config.pool_cpu_quota,
            )
            self.container_pool = ContainerPool(pool_config)
            await self.container_pool.start()

            # Initialize resource monitor
            resource_limits = ResourceLimits(
                max_cpu_percent=self.config.max_cpu_percent,
                max_memory_percent=self.config.max_memory_percent,
                max_containers=self.config.pool_max_size,
                max_concurrent_executions=self.config.max_concurrent_executions,
            )
            rate_limit_config = RateLimitConfig(
                max_requests_per_minute=self.config.max_requests_per_minute,
                max_requests_per_session_per_minute=self.config.max_requests_per_session_per_minute,
            )
            self.resource_monitor = ResourceMonitor(
                limits=resource_limits,
                rate_limit=rate_limit_config,
            )
            await self.resource_monitor.start()

            # Initialize cleanup service
            self.cleanup_service = CleanupService(
                workspace_base=self.config.workspace_base,
                workspace_ttl_hours=self.config.workspace_ttl_hours,
                cleanup_interval_minutes=self.config.cleanup_interval_minutes,
            )
            await self.cleanup_service.start()

            self._running = True

            logger.info("✅ SandboxService started successfully")

        except Exception as e:
            logger.error(f"Failed to start SandboxService: {e}")
            await self.stop()
            raise

    async def stop(self):
        """Stop the sandbox service"""
        if not self._running:
            return

        logger.info("Stopping SandboxService...")

        self._running = False

        # Stop components in reverse order
        if self.cleanup_service:
            await self.cleanup_service.stop()

        if self.resource_monitor:
            await self.resource_monitor.stop()

        if self.container_pool:
            await self.container_pool.stop()

        logger.info("✅ SandboxService stopped")

    async def execute_command(
        self,
        command: str,
        session_id: str,
        work_dir: str,
        timeout: int = 300,
        allow_network: bool = False,
        user_id: Optional[str] = None,
    ) -> ExecutionResult:
        """
        Execute a command in the sandbox.

        Args:
            command: Command to execute
            session_id: Session identifier
            work_dir: Working directory
            timeout: Execution timeout
            allow_network: Allow network access
            user_id: User identifier

        Returns:
            ExecutionResult

        Raises:
            RuntimeError: If service not running
            ResourceExhaustedError: If resources not available
        """
        if not self._running:
            raise RuntimeError("Service not running")

        # Check rate limit
        allowed, reason = await self.resource_monitor.check_rate_limit(session_id)
        if not allowed:
            logger.warning(f"Rate limit exceeded: {reason}")
            return ExecutionResult(
                returncode=1,
                error=f"Rate limit exceeded: {reason}",
            )

        # Check resources
        allowed, reason = await self.resource_monitor.check_resources()
        if not allowed:
            logger.warning(f"Resources not available: {reason}")
            return ExecutionResult(
                returncode=1,
                error=f"Resources not available: {reason}",
            )

        # Record execution start
        self.resource_monitor.record_execution_start()

        try:
            # Acquire container from pool
            container = await self.container_pool.acquire(session_id, timeout=30.0)

            try:
                # Execute command in container
                import time
                start_time = time.time()

                exec_result = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: container.exec_run(
                        ["bash", "-c", command],
                        workdir="/workspace",
                        user="sandbox",
                        demux=True,
                    ),
                )

                execution_time = time.time() - start_time

                stdout = exec_result.output[0].decode() if exec_result.output[0] else ""
                stderr = exec_result.output[1].decode() if exec_result.output[1] else ""

                result = ExecutionResult(
                    stdout=stdout,
                    stderr=stderr,
                    returncode=exec_result.exit_code,
                    execution_time=execution_time,
                )

                # Log execution
                self.audit_logger.log_command_executed(
                    command=command,
                    session_id=session_id,
                    mode=SandboxMode.SERVER_SIDE,
                    success=result.success,
                    user_id=user_id,
                    resource_usage={"execution_time": execution_time},
                )

                return result

            finally:
                # Release container back to pool
                await self.container_pool.release(container)

        except Exception as e:
            logger.error(f"Command execution failed: {e}")

            self.audit_logger.log_command_executed(
                command=command,
                session_id=session_id,
                mode=SandboxMode.SERVER_SIDE,
                success=False,
                user_id=user_id,
                details={"error": str(e)},
            )

            return ExecutionResult(
                returncode=1,
                error=str(e),
            )

        finally:
            # Record execution end
            self.resource_monitor.record_execution_end()

    async def health_check(self) -> Dict:
        """
        Perform health check.

        Returns:
            Health status dict
        """
        health = {
            "healthy": self._running,
            "start_time": self._start_time.isoformat() if self._start_time else None,
            "components": {},
        }

        if self.container_pool:
            pool_stats = await self.container_pool.get_stats()
            health["components"]["container_pool"] = {
                "healthy": pool_stats["available"] > 0,
                "available": pool_stats["available"],
                "total": pool_stats["total_containers"],
            }

        if self.resource_monitor:
            resource_stats = await self.resource_monitor.get_stats()
            health["components"]["resource_monitor"] = {
                "healthy": True,
                "cpu_percent": resource_stats["current"]["cpu_percent"],
                "memory_percent": resource_stats["current"]["memory_percent"],
            }

        if self.cleanup_service:
            cleanup_stats = await self.cleanup_service.get_stats()
            health["components"]["cleanup_service"] = {
                "healthy": True,
                "workspace_count": cleanup_stats["current"]["workspace_count"],
            }

        return health

    async def get_stats(self) -> Dict:
        """
        Get comprehensive service statistics.

        Returns:
            Statistics dict
        """
        stats = {
            "running": self._running,
            "start_time": self._start_time.isoformat() if self._start_time else None,
        }

        if self.container_pool:
            stats["container_pool"] = await self.container_pool.get_stats()

        if self.resource_monitor:
            stats["resource_monitor"] = await self.resource_monitor.get_stats()

        if self.cleanup_service:
            stats["cleanup_service"] = await self.cleanup_service.get_stats()

        return stats


# Global service instance
_service: Optional[SandboxService] = None


def get_service() -> SandboxService:
    """Get or create global service instance"""
    global _service
    if _service is None:
        _service = SandboxService()
    return _service


async def start_service(config: Optional[SandboxServiceConfig] = None):
    """Start the global service"""
    global _service
    if _service is None:
        _service = SandboxService(config)
    await _service.start()


async def stop_service():
    """Stop the global service"""
    global _service
    if _service:
        await _service.stop()
        _service = None


async def run_service_until_interrupted(config: Optional[SandboxServiceConfig] = None):
    """
    Run service until interrupted by signal.

    Args:
        config: Service configuration
    """
    # Start service
    await start_service(config)

    # Setup signal handlers
    loop = asyncio.get_event_loop()
    stop_event = asyncio.Event()

    def handle_signal():
        logger.info("Received interrupt signal")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, handle_signal)

    logger.info("Service running, press Ctrl+C to stop")

    # Wait for interrupt
    await stop_event.wait()

    # Stop service
    await stop_service()
