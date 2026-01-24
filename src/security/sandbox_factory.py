"""
Sandbox factory for automatic executor selection.

This module provides a factory that automatically selects and creates
the appropriate sandbox executor based on:
- Execution mode (client-side vs server-side)
- Configuration settings
- Available resources (Docker, gVisor, etc.)
"""

import logging
from typing import Optional, Dict
from pathlib import Path

from src.security.sandbox_executor import (
    SandboxExecutor,
    SandboxMode,
    SandboxLevel,
    SandboxError,
)

logger = logging.getLogger(__name__)

# Lazy imports to avoid circular dependencies
_CLIENT_EXECUTORS: Dict[str, type] = {}
_SERVER_EXECUTORS: Dict[str, type] = {}
_EXECUTORS_LOADED = False


def _load_executors():
    """Lazy load executor classes"""
    global _CLIENT_EXECUTORS, _SERVER_EXECUTORS, _EXECUTORS_LOADED

    if _EXECUTORS_LOADED:
        return

    try:
        from src.cowork.security.client_sandbox import (
            ClientDockerSandboxExecutor,
            ClientProcessSandboxExecutor,
            NoOpSandboxExecutor,
            is_docker_available,
        )

        _CLIENT_EXECUTORS = {
            "docker": ClientDockerSandboxExecutor,
            "process": ClientProcessSandboxExecutor,
            "noop": NoOpSandboxExecutor,
        }

    except ImportError as e:
        logger.error(f"Failed to load client executors: {e}")

    try:
        from src.security.server_sandbox import (
            ServerDockerSandboxExecutor,
            ServerMinimalSandboxExecutor,
        )

        _SERVER_EXECUTORS = {
            "docker": ServerDockerSandboxExecutor,
            "minimal": ServerMinimalSandboxExecutor,
        }

    except ImportError as e:
        logger.error(f"Failed to load server executors: {e}")

    _EXECUTORS_LOADED = True


def is_docker_available() -> bool:
    """Check if Docker is available"""
    try:
        import docker

        client = docker.from_env()
        client.ping()
        return True
    except Exception:
        return False


def is_gvisor_available() -> bool:
    """Check if gVisor runtime is available"""
    try:
        import docker

        client = docker.from_env()
        info = client.info()

        # Check if runsc runtime is registered
        runtimes = info.get("Runtimes", {})
        return "runsc" in runtimes

    except Exception:
        return False


class SandboxFactory:
    """
    Factory for creating sandbox executors.

    Automatically selects the best available sandbox implementation
    based on configuration and system capabilities.
    """

    def __init__(self, config: Optional[Dict] = None):
        """
        Initialize sandbox factory.

        Args:
            config: Configuration dict (or None to load from settings)
        """
        self.config = config or self._load_config()
        _load_executors()

    def _load_config(self) -> Dict:
        """Load configuration from settings"""
        try:
            from src._infrastructure.config import get_settings

            settings = get_settings()
            return {
                "client_level": settings.sandbox.client_mode.level,
                "server_level": settings.sandbox.server_mode.level,
                "rules_file": settings.sandbox.rules_file,
                "client_docker": settings.sandbox.client_mode.docker.dict(),
                "server_docker": settings.sandbox.server_mode.docker.dict(),
                "server_workspace": settings.sandbox.server_mode.workspace.dict(),
            }
        except Exception as e:
            logger.warning(f"Failed to load config: {e}, using defaults")
            return {
                "client_level": "standard",
                "server_level": "strict",
                "rules_file": "./config/sandbox_rules.yaml",
            }

    def create_executor(
        self,
        mode: SandboxMode,
        level: Optional[str] = None,
        **kwargs,
    ) -> SandboxExecutor:
        """
        Create sandbox executor.

        Args:
            mode: Sandbox mode (CLIENT_SIDE or SERVER_SIDE)
            level: Override sandbox level (or None to use config)
            **kwargs: Additional arguments for executor

        Returns:
            SandboxExecutor instance

        Raises:
            SandboxError: If executor cannot be created
        """
        if mode == SandboxMode.CLIENT_SIDE:
            return self._create_client_executor(level, **kwargs)
        elif mode == SandboxMode.SERVER_SIDE:
            return self._create_server_executor(level, **kwargs)
        else:
            raise ValueError(f"Unknown sandbox mode: {mode}")

    def _create_client_executor(
        self,
        level: Optional[str] = None,
        **kwargs,
    ) -> SandboxExecutor:
        """Create client-side executor"""
        level = level or self.config.get("client_level", "standard")

        # Get rules file path
        rules_file = self.config.get("rules_file")
        if rules_file:
            rules_path = Path(rules_file)
            if rules_path.exists():
                kwargs.setdefault("rules_path", str(rules_path))

        if level == "none":
            logger.warning("Client sandbox disabled (level=none)")
            executor_class = _CLIENT_EXECUTORS.get("noop")
            if not executor_class:
                raise SandboxError("NoOp executor not available")
            return executor_class(**kwargs)

        elif level == "basic":
            logger.info("Using basic client sandbox (process isolation)")
            executor_class = _CLIENT_EXECUTORS.get("process")
            if not executor_class:
                raise SandboxError("Process executor not available")
            return executor_class(**kwargs)

        elif level in ("standard", "strict"):
            # Try Docker first
            if is_docker_available():
                logger.info(f"Using Docker client sandbox (level={level})")
                executor_class = _CLIENT_EXECUTORS.get("docker")
                if not executor_class:
                    raise SandboxError("Docker executor not available")

                # Add Docker config
                docker_config = self.config.get("client_docker", {})
                kwargs.setdefault("image", docker_config.get("image", "cowork-sandbox:latest"))
                kwargs.setdefault("strict_mode", level == "strict")

                return executor_class(**kwargs)
            else:
                logger.warning("Docker not available, downgrading to basic")
                executor_class = _CLIENT_EXECUTORS.get("process")
                if not executor_class:
                    raise SandboxError("Process executor not available")
                return executor_class(**kwargs)

        else:
            raise ValueError(f"Unknown client sandbox level: {level}")

    def _create_server_executor(
        self,
        level: Optional[str] = None,
        **kwargs,
    ) -> SandboxExecutor:
        """Create server-side executor"""
        level = level or self.config.get("server_level", "strict")

        # Server-side cannot be disabled
        if level == "none":
            logger.error("Server sandbox cannot be disabled, using basic")
            level = "basic"

        # Get rules file path
        rules_file = self.config.get("rules_file")
        if rules_file:
            rules_path = Path(rules_file)
            if rules_path.exists():
                kwargs.setdefault("rules_path", str(rules_path))

        if level == "basic":
            logger.warning("Using minimal server sandbox (not recommended)")
            executor_class = _SERVER_EXECUTORS.get("minimal")
            if not executor_class:
                raise SandboxError("Minimal executor not available")
            return executor_class(**kwargs)

        elif level in ("standard", "strict", "k8s"):
            # For server, Docker is required
            if not is_docker_available():
                raise SandboxError(
                    "Docker is required for server-side sandbox. "
                    "Please install Docker or use client-side execution."
                )

            logger.info(f"Using Docker server sandbox (level={level})")
            executor_class = _SERVER_EXECUTORS.get("docker")
            if not executor_class:
                raise SandboxError("Docker executor not available")

            # Add server-specific config
            docker_config = self.config.get("server_docker", {})
            workspace_config = self.config.get("server_workspace", {})

            kwargs.setdefault("image", docker_config.get("image", "cowork-sandbox:latest"))
            kwargs.setdefault("workspace_base", workspace_config.get("base_dir", "/var/lib/cowork/workspaces"))
            kwargs.setdefault("strict_mode", level in ("strict", "k8s"))

            # TODO: Add K8s executor when implemented
            if level == "k8s":
                logger.warning("K8s executor not yet implemented, using Docker")

            return executor_class(**kwargs)

        else:
            raise ValueError(f"Unknown server sandbox level: {level}")


# Global factory instance
_factory: Optional[SandboxFactory] = None


def get_factory() -> SandboxFactory:
    """Get or create global factory instance"""
    global _factory
    if _factory is None:
        _factory = SandboxFactory()
    return _factory


def get_sandbox_executor(
    mode: SandboxMode,
    level: Optional[str] = None,
    **kwargs,
) -> SandboxExecutor:
    """
    Get sandbox executor from global factory.

    Args:
        mode: Sandbox mode
        level: Override level
        **kwargs: Additional arguments

    Returns:
        SandboxExecutor instance

    Example:
        # Client-side
        executor = get_sandbox_executor(SandboxMode.CLIENT_SIDE)

        # Server-side with custom level
        executor = get_sandbox_executor(
            SandboxMode.SERVER_SIDE,
            level="strict"
        )
    """
    factory = get_factory()
    return factory.create_executor(mode, level, **kwargs)


def init_factory(config: Optional[Dict] = None):
    """
    Initialize global factory with custom config.

    Args:
        config: Configuration dict
    """
    global _factory
    _factory = SandboxFactory(config)


# System health checks

async def check_sandbox_health(mode: SandboxMode) -> Dict[str, any]:
    """
    Check sandbox system health.

    Args:
        mode: Sandbox mode to check

    Returns:
        Dict with health status

    Example:
        health = await check_sandbox_health(SandboxMode.SERVER_SIDE)
        if health["healthy"]:
            print("Server sandbox is ready")
    """
    try:
        executor = get_sandbox_executor(mode)
        healthy = await executor.health_check()

        return {
            "healthy": healthy,
            "mode": mode.value,
            "docker_available": is_docker_available(),
            "gvisor_available": is_gvisor_available(),
        }

    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            "healthy": False,
            "mode": mode.value,
            "error": str(e),
            "docker_available": is_docker_available(),
            "gvisor_available": is_gvisor_available(),
        }
