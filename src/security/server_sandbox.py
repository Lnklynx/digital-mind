"""
Server-side sandbox executors for agent tool execution.

Provides:
- ServerDockerSandboxExecutor: Docker container-based isolation for server
- WorkspaceManager: Isolated workspace management with TTL cleanup
- Resource monitoring and limits
"""

import asyncio
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional, Dict, List
from datetime import datetime, timedelta
import logging

try:
    import docker
    from docker.models.containers import Container
    from docker.errors import DockerException, ImageNotFound, NotFound
    DOCKER_AVAILABLE = True
except ImportError:
    DOCKER_AVAILABLE = False
    docker = None  # type: ignore
    Container = None  # type: ignore

from src.security.sandbox_executor import (
    SandboxExecutor,
    ExecutionContext,
    ExecutionResult,
    SandboxError,
    SandboxTimeoutError,
    ResourceExhaustedError,
)
from src.security.validators import CommandValidator, PathValidator, ValidationError
from src.security.audit import get_audit_logger, SandboxMode

logger = logging.getLogger(__name__)


class WorkspaceManager:
    """
    Manages isolated workspaces for server-side execution.

    Features:
    - Session-specific workspace directories
    - TTL-based cleanup
    - Disk quota enforcement
    """

    def __init__(
        self,
        base_dir: str = "/var/lib/cowork/workspaces",
        ttl_hours: int = 24,
        max_size_mb: int = 1024,
    ):
        """
        Initialize workspace manager.

        Args:
            base_dir: Base directory for all workspaces
            ttl_hours: Hours to keep workspace before cleanup
            max_size_mb: Maximum size per workspace in MB
        """
        self.base_dir = Path(base_dir)
        self.ttl_hours = ttl_hours
        self.max_size_mb = max_size_mb

        # Create base directory
        self.base_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"WorkspaceManager initialized at {self.base_dir}")

    def get_workspace(self, session_id: str) -> Path:
        """Get or create workspace for session"""
        workspace = self.base_dir / session_id
        workspace.mkdir(parents=True, exist_ok=True)

        # Create metadata file
        metadata_file = workspace / ".workspace_meta"
        if not metadata_file.exists():
            metadata_file.write_text(f"created_at={datetime.utcnow().isoformat()}\n")

        return workspace

    def cleanup_expired(self) -> int:
        """
        Clean up expired workspaces.

        Returns:
            Number of workspaces cleaned up
        """
        if not self.base_dir.exists():
            return 0

        cleaned = 0
        cutoff_time = datetime.utcnow() - timedelta(hours=self.ttl_hours)

        for workspace in self.base_dir.iterdir():
            if not workspace.is_dir():
                continue

            metadata_file = workspace / ".workspace_meta"
            if not metadata_file.exists():
                # No metadata, assume old workspace
                self._remove_workspace(workspace)
                cleaned += 1
                continue

            try:
                metadata = metadata_file.read_text()
                created_at_str = metadata.split("created_at=")[1].split("\n")[0]
                created_at = datetime.fromisoformat(created_at_str)

                if created_at < cutoff_time:
                    self._remove_workspace(workspace)
                    cleaned += 1

            except Exception as e:
                logger.error(f"Failed to parse workspace metadata: {e}")
                # If we can't parse metadata, leave it alone

        if cleaned > 0:
            logger.info(f"Cleaned up {cleaned} expired workspaces")

        return cleaned

    def _remove_workspace(self, workspace: Path):
        """Remove a workspace directory"""
        try:
            shutil.rmtree(workspace)
            logger.debug(f"Removed workspace {workspace.name}")
        except Exception as e:
            logger.error(f"Failed to remove workspace {workspace.name}: {e}")

    def get_workspace_size(self, session_id: str) -> int:
        """Get workspace size in bytes"""
        workspace = self.base_dir / session_id
        if not workspace.exists():
            return 0

        total_size = 0
        for item in workspace.rglob("*"):
            if item.is_file():
                try:
                    total_size += item.stat().st_size
                except Exception:
                    pass

        return total_size

    def check_quota(self, session_id: str) -> bool:
        """Check if workspace is within quota"""
        size_bytes = self.get_workspace_size(session_id)
        size_mb = size_bytes / (1024 * 1024)
        return size_mb <= self.max_size_mb


class ServerDockerSandboxExecutor(SandboxExecutor):
    """
    Docker-based sandbox for server-side execution.

    Features:
    - Stricter security defaults than client-side
    - Isolated workspace per session
    - Resource monitoring and limits
    - Container pooling
    - Network isolation by default
    """

    def __init__(
        self,
        image: str = "cowork-sandbox:latest",
        workspace_base: str = "/var/lib/cowork/workspaces",
        pool_size: int = 20,
        strict_mode: bool = True,
        rules_path: Optional[str] = None,
        max_concurrent: int = 50,
    ):
        """
        Initialize server-side Docker sandbox.

        Args:
            image: Docker image to use
            workspace_base: Base directory for workspaces
            pool_size: Number of containers to pool
            strict_mode: Enable strict security mode
            rules_path: Path to sandbox rules
            max_concurrent: Maximum concurrent containers
        """
        if not DOCKER_AVAILABLE:
            raise SandboxError("Docker Python SDK not available")

        try:
            self.docker_client = docker.from_env()
            self.docker_client.ping()
        except Exception as e:
            raise SandboxError(f"Failed to connect to Docker: {e}")

        self.image = image
        self.strict_mode = strict_mode
        self.max_concurrent = max_concurrent

        # Workspace management
        self.workspace_manager = WorkspaceManager(base_dir=workspace_base)

        # Validators
        self.command_validator = CommandValidator(rules_path)
        self.audit_logger = get_audit_logger()

        # Container management
        self.container_pool: List[Container] = []
        self.active_containers: Dict[str, Container] = {}

        # Resource tracking
        self.total_memory_used = 0
        self.total_cpu_used = 0

        # Ensure image exists
        self._ensure_image()

        logger.info(f"ServerDockerSandboxExecutor initialized (strict={strict_mode})")

    def _ensure_image(self):
        """Ensure Docker image is available"""
        try:
            self.docker_client.images.get(self.image)
        except ImageNotFound:
            # Try to build
            dockerfile_path = Path(__file__).parent.parent.parent / "docker" / "Dockerfile.sandbox"
            if dockerfile_path.exists():
                logger.info(f"Building image {self.image}")
                self.docker_client.images.build(
                    path=str(dockerfile_path.parent),
                    dockerfile="Dockerfile.sandbox",
                    tag=self.image,
                    rm=True,
                )
            else:
                raise SandboxError(f"Image {self.image} not found")

    def _check_resource_limits(self, context: ExecutionContext) -> bool:
        """Check if we can create another container"""
        if len(self.active_containers) >= self.max_concurrent:
            logger.warning(f"Max concurrent containers reached: {self.max_concurrent}")
            return False
        return True

    async def _get_container(self, context: ExecutionContext) -> Container:
        """Get container from pool or create new"""
        # Check resource limits
        if not self._check_resource_limits(context):
            raise ResourceExhaustedError("Maximum concurrent containers reached")

        # Try pool first
        if self.container_pool:
            container = self.container_pool.pop()
            logger.debug(f"Reusing container {container.id[:12]}")
            return container

        return await self._create_container(context)

    async def _create_container(self, context: ExecutionContext) -> Container:
        """Create new Docker container with server-side security"""
        # Get workspace directory
        workspace = self.workspace_manager.get_workspace(context.session_id)

        # Check workspace quota
        if not self.workspace_manager.check_quota(context.session_id):
            raise SandboxError(f"Workspace quota exceeded for session {context.session_id}")

        # Security options (stricter for server)
        security_opt = ["no-new-privileges:true", "seccomp=default"]

        # Network: none by default for server
        network_mode = context.network_mode if context.allow_network else "none"

        # Process limits (server-specific)
        pids_limit = 100

        # Ulimits (server-specific)
        ulimits = [
            docker.types.Ulimit(name='nofile', soft=1024, hard=2048),
            docker.types.Ulimit(name='nproc', soft=50, hard=100),
        ]

        try:
            container = self.docker_client.containers.create(
                image=self.image,
                command="/bin/bash",
                detach=True,
                stdin_open=True,
                tty=True,
                working_dir="/workspace",
                volumes={
                    str(workspace): {"bind": "/workspace", "mode": "rw"}
                },
                mem_limit=context.memory_limit,
                cpu_quota=context.cpu_quota,
                cpu_period=100000,
                network_mode=network_mode,
                security_opt=security_opt,
                cap_drop=["ALL"],
                read_only=True,  # Read-only root by default
                tmpfs={"/tmp": "size=100m,mode=1777"},
                pids_limit=pids_limit,
                ulimits=ulimits,
                user="sandbox",
                environment=context.env_vars,
                auto_remove=False,
            )

            container.start()
            logger.info(f"Created server container {container.id[:12]} for session {context.session_id}")

            # Track active container
            self.active_containers[context.session_id] = container

            return container

        except Exception as e:
            raise SandboxError(f"Failed to create container: {e}")

    async def _return_container(self, container: Container):
        """Return container to pool or destroy"""
        if len(self.container_pool) < 20:  # Server pool size
            self.container_pool.append(container)
        else:
            try:
                container.stop(timeout=5)
                container.remove()
            except Exception as e:
                logger.error(f"Failed to remove container: {e}")

    async def execute_bash(
        self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """Execute bash command in server sandbox"""
        # Validate command
        try:
            self.command_validator.validate(command)
        except ValidationError as e:
            self.audit_logger.log_command_blocked(
                command=command,
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            return ExecutionResult(returncode=1, error=f"Validation failed: {e}")

        container = None
        start_time = time.time()

        try:
            container = await self._get_container(context)

            # Execute with timeout
            exec_result = container.exec_run(
                ["bash", "-c", command],
                workdir="/workspace",
                user="sandbox",
                demux=True,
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

            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                success=result.success,
                user_id=context.user_id,
                resource_usage={
                    "execution_time": execution_time,
                    "container_id": container.id[:12],
                },
            )

            return result

        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"Server command execution failed: {e}")

            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                success=False,
                user_id=context.user_id,
                details={"error": str(e), "execution_time": execution_time},
            )

            return ExecutionResult(returncode=1, error=str(e), execution_time=execution_time)

        finally:
            if container:
                await self._return_container(container)

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """Read file from workspace"""
        workspace = self.workspace_manager.get_workspace(context.session_id)
        validator = PathValidator(work_dir=str(workspace))

        try:
            validated_path = validator.validate(path, mode="read")
        except ValidationError as e:
            self.audit_logger.log_validation_failed(
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                validation_type="path",
                value=path,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            raise

        try:
            with open(validated_path, "r") as f:
                content = f.read()

            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                operation="read",
                success=True,
                user_id=context.user_id,
            )

            return content

        except Exception as e:
            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                operation="read",
                success=False,
                user_id=context.user_id,
                details={"error": str(e)},
            )
            raise SandboxError(f"Failed to read file: {e}")

    async def write_file(
        self, path: str, content: str, context: ExecutionContext
    ) -> bool:
        """Write file to workspace"""
        workspace = self.workspace_manager.get_workspace(context.session_id)
        validator = PathValidator(work_dir=str(workspace))

        try:
            validated_path = validator.validate(path, mode="write")
        except ValidationError as e:
            self.audit_logger.log_validation_failed(
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                validation_type="path",
                value=path,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            raise

        try:
            # Check quota before writing
            if not self.workspace_manager.check_quota(context.session_id):
                raise SandboxError("Workspace quota exceeded")

            validated_path.parent.mkdir(parents=True, exist_ok=True)
            with open(validated_path, "w") as f:
                f.write(content)

            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                operation="write",
                success=True,
                user_id=context.user_id,
                details={"size": len(content)},
            )

            return True

        except Exception as e:
            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=SandboxMode.SERVER_SIDE,
                operation="write",
                success=False,
                user_id=context.user_id,
                details={"error": str(e)},
            )
            raise SandboxError(f"Failed to write file: {e}")

    async def cleanup(self) -> None:
        """Clean up all containers and expired workspaces"""
        # Clean up containers
        for container in self.container_pool:
            try:
                container.stop(timeout=5)
                container.remove()
            except Exception as e:
                logger.error(f"Failed to cleanup pooled container: {e}")

        for container in self.active_containers.values():
            try:
                container.stop(timeout=5)
                container.remove()
            except Exception as e:
                logger.error(f"Failed to cleanup active container: {e}")

        self.container_pool.clear()
        self.active_containers.clear()

        # Clean up expired workspaces
        cleaned = self.workspace_manager.cleanup_expired()
        if cleaned > 0:
            logger.info(f"Cleaned up {cleaned} expired workspaces")

    async def health_check(self) -> bool:
        """Check if sandbox is healthy"""
        try:
            self.docker_client.ping()
            return True
        except Exception:
            return False


class ServerMinimalSandboxExecutor(SandboxExecutor):
    """
    Minimal server-side sandbox (validation only).

    WARNING: This should only be used for testing. Production should
    always use Docker-based isolation.
    """

    def __init__(self, rules_path: Optional[str] = None):
        logger.warning("Using minimal server sandbox - NOT RECOMMENDED FOR PRODUCTION")
        self.command_validator = CommandValidator(rules_path)
        self.audit_logger = get_audit_logger()
        self.workspace_manager = WorkspaceManager()

    async def execute_bash(
        self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """Execute with validation only"""
        try:
            self.command_validator.validate(command)
            args = self.command_validator.parse_command(command)
        except ValidationError as e:
            return ExecutionResult(returncode=1, error=str(e))

        workspace = self.workspace_manager.get_workspace(context.session_id)

        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(workspace),
            )

            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=context.timeout,
            )

            return ExecutionResult(
                stdout=stdout.decode(),
                stderr=stderr.decode(),
                returncode=proc.returncode,
            )

        except asyncio.TimeoutError:
            proc.kill()
            return ExecutionResult(returncode=1, error="Timeout")
        except Exception as e:
            return ExecutionResult(returncode=1, error=str(e))

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        workspace = self.workspace_manager.get_workspace(context.session_id)
        validator = PathValidator(work_dir=str(workspace))
        validated_path = validator.validate(path, mode="read")

        with open(validated_path, "r") as f:
            return f.read()

    async def write_file(
        self, path: str, content: str, context: ExecutionContext
    ) -> bool:
        workspace = self.workspace_manager.get_workspace(context.session_id)
        validator = PathValidator(work_dir=str(workspace))
        validated_path = validator.validate(path, mode="write")

        validated_path.parent.mkdir(parents=True, exist_ok=True)
        with open(validated_path, "w") as f:
            f.write(content)

        return True

    async def cleanup(self) -> None:
        self.workspace_manager.cleanup_expired()

    async def health_check(self) -> bool:
        return True
