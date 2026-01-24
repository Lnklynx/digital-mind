"""
Client-side sandbox executors for cowork scenario.

Provides:
- ClientDockerSandboxExecutor: Docker container-based isolation
- ClientProcessSandboxExecutor: Process-level isolation (fallback)
- NoOpSandboxExecutor: No isolation (validation only)
"""

import asyncio
import shlex
import subprocess
import time
from pathlib import Path
from typing import Optional, Dict, List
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
    ContainerNotFoundError,
)
from src.security.validators import CommandValidator, PathValidator, ValidationError
from src.security.audit import get_audit_logger, SandboxMode

logger = logging.getLogger(__name__)


class ClientDockerSandboxExecutor(SandboxExecutor):
    """
    Docker-based sandbox for client-side execution.

    Features:
    - Container isolation with resource limits
    - Volume mounting for workspace access
    - Container pooling for performance
    - Automatic cleanup
    """

    def __init__(
        self,
        image: str = "cowork-sandbox:latest",
        pool_size: int = 3,
        strict_mode: bool = False,
        rules_path: Optional[str] = None,
    ):
        """
        Initialize Docker sandbox executor.

        Args:
            image: Docker image to use
            pool_size: Number of containers to keep in pool
            strict_mode: Enable additional security features
            rules_path: Path to sandbox rules YAML file
        """
        if not DOCKER_AVAILABLE:
            raise SandboxError("Docker Python SDK not available. Install with: pip install docker")

        try:
            self.docker_client = docker.from_env()
            # Test connection
            self.docker_client.ping()
        except Exception as e:
            raise SandboxError(f"Failed to connect to Docker daemon: {e}")

        self.image = image
        self.pool_size = pool_size
        self.strict_mode = strict_mode
        self.rules_path = rules_path

        # Validators
        self.command_validator = CommandValidator(rules_path)
        self.audit_logger = get_audit_logger()

        # Container pool
        self.container_pool: List[Container] = []
        self.active_containers: Dict[str, Container] = {}

        # Ensure image is available
        self._ensure_image()

    def _ensure_image(self):
        """Ensure Docker image is available"""
        try:
            self.docker_client.images.get(self.image)
            logger.info(f"Docker image {self.image} is available")
        except ImageNotFound:
            logger.warning(f"Image {self.image} not found. Attempting to build...")
            # Try to build from Dockerfile if it exists
            dockerfile_path = Path(__file__).parent.parent.parent.parent / "docker" / "Dockerfile.sandbox"
            if dockerfile_path.exists():
                logger.info(f"Building Docker image from {dockerfile_path}")
                self.docker_client.images.build(
                    path=str(dockerfile_path.parent),
                    dockerfile="Dockerfile.sandbox",
                    tag=self.image,
                    rm=True,
                )
            else:
                raise SandboxError(
                    f"Docker image {self.image} not found and Dockerfile not available. "
                    f"Please build the image first."
                )

    async def _get_container(self, context: ExecutionContext) -> Container:
        """Get a container from pool or create new one"""
        # Try to get from pool
        if self.container_pool:
            container = self.container_pool.pop()
            logger.debug(f"Reusing container {container.id[:12]} from pool")
            return container

        # Create new container
        return await self._create_container(context)

    async def _create_container(self, context: ExecutionContext) -> Container:
        """Create a new Docker container"""
        # Security options
        security_opt = ["no-new-privileges:true"]
        if self.strict_mode:
            security_opt.append("seccomp=default")

        # Capabilities
        cap_drop = ["ALL"]
        cap_add = []

        # Network mode
        network_mode = context.network_mode if context.allow_network else "none"

        try:
            container = self.docker_client.containers.create(
                image=self.image,
                command="/bin/bash",
                detach=True,
                stdin_open=True,
                tty=True,
                working_dir="/workspace",
                volumes={
                    str(Path(context.work_dir).resolve()): {
                        "bind": "/workspace",
                        "mode": "rw",
                    }
                },
                mem_limit=context.memory_limit,
                cpu_quota=context.cpu_quota,
                cpu_period=100000,  # Standard period
                network_mode=network_mode,
                security_opt=security_opt,
                cap_drop=cap_drop,
                cap_add=cap_add,
                read_only=context.readonly_root,
                tmpfs={"/tmp": "size=100m,mode=1777"} if context.readonly_root else None,
                environment=context.env_vars,
                auto_remove=False,  # We'll manage cleanup
            )

            container.start()
            logger.info(f"Created container {container.id[:12]}")

            # Store in active containers
            self.active_containers[context.session_id] = container

            return container

        except Exception as e:
            raise SandboxError(f"Failed to create container: {e}")

    async def _return_container(self, container: Container):
        """Return container to pool or destroy it"""
        if len(self.container_pool) < self.pool_size:
            # Return to pool for reuse
            self.container_pool.append(container)
            logger.debug(f"Returned container {container.id[:12]} to pool")
        else:
            # Pool is full, destroy container
            try:
                container.stop(timeout=5)
                container.remove()
                logger.debug(f"Removed container {container.id[:12]}")
            except Exception as e:
                logger.error(f"Failed to remove container: {e}")

    async def execute_bash(
        self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """Execute bash command in Docker container"""
        # Validate command
        try:
            self.command_validator.validate(command)
        except ValidationError as e:
            self.audit_logger.log_command_blocked(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            return ExecutionResult(
                returncode=1,
                error=f"Command validation failed: {e}",
            )

        container = None
        start_time = time.time()

        try:
            # Get container
            container = await self._get_container(context)

            # Execute command
            exec_result = container.exec_run(
                ["bash", "-c", command],
                workdir="/workspace",
                user="sandbox" if not self.strict_mode else "sandbox",
                demux=True,
            )

            execution_time = time.time() - start_time

            # Get output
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
                session_id=context.session_id,
                mode=context.mode,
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
            logger.error(f"Command execution failed: {e}")

            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                success=False,
                user_id=context.user_id,
                details={"error": str(e), "execution_time": execution_time},
            )

            return ExecutionResult(
                returncode=1,
                error=str(e),
                execution_time=execution_time,
            )

        finally:
            # Return container to pool
            if container:
                await self._return_container(container)

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """Read file from workspace"""
        # Validate path
        validator = PathValidator(work_dir=context.work_dir)
        try:
            validated_path = validator.validate(path, mode="read")
        except ValidationError as e:
            self.audit_logger.log_validation_failed(
                session_id=context.session_id,
                mode=context.mode,
                validation_type="path",
                value=path,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            raise

        # Read file directly (already validated)
        try:
            with open(validated_path, "r") as f:
                content = f.read()

            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=context.mode,
                operation="read",
                success=True,
                user_id=context.user_id,
            )

            return content

        except Exception as e:
            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=context.mode,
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
        # Validate path
        validator = PathValidator(work_dir=context.work_dir)
        try:
            validated_path = validator.validate(path, mode="write")
        except ValidationError as e:
            self.audit_logger.log_validation_failed(
                session_id=context.session_id,
                mode=context.mode,
                validation_type="path",
                value=path,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            raise

        # Write file directly (already validated)
        try:
            validated_path.parent.mkdir(parents=True, exist_ok=True)
            with open(validated_path, "w") as f:
                f.write(content)

            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=context.mode,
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
                mode=context.mode,
                operation="write",
                success=False,
                user_id=context.user_id,
                details={"error": str(e)},
            )
            raise SandboxError(f"Failed to write file: {e}")

    async def cleanup(self) -> None:
        """Clean up all containers"""
        # Clean up pool
        for container in self.container_pool:
            try:
                container.stop(timeout=5)
                container.remove()
            except Exception as e:
                logger.error(f"Failed to cleanup pooled container: {e}")

        self.container_pool.clear()

        # Clean up active containers
        for container in self.active_containers.values():
            try:
                container.stop(timeout=5)
                container.remove()
            except Exception as e:
                logger.error(f"Failed to cleanup active container: {e}")

        self.active_containers.clear()

    async def health_check(self) -> bool:
        """Check if Docker daemon is accessible"""
        try:
            self.docker_client.ping()
            return True
        except Exception:
            return False


class ClientProcessSandboxExecutor(SandboxExecutor):
    """
    Process-based sandbox for client-side execution (fallback).

    This is used when Docker is not available. Provides basic isolation:
    - Command validation
    - Path validation
    - Resource limits (timeout only)
    - Uses subprocess.exec instead of shell
    """

    def __init__(self, rules_path: Optional[str] = None):
        """
        Initialize process sandbox executor.

        Args:
            rules_path: Path to sandbox rules YAML file
        """
        self.command_validator = CommandValidator(rules_path)
        self.audit_logger = get_audit_logger()

    async def execute_bash(
        self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """Execute command using subprocess.exec"""
        # Validate command
        try:
            self.command_validator.validate(command)
            args = self.command_validator.parse_command(command)
        except ValidationError as e:
            self.audit_logger.log_command_blocked(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            return ExecutionResult(
                returncode=1,
                error=f"Command validation failed: {e}",
            )

        start_time = time.time()

        try:
            # Execute using exec (not shell) for safety
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=context.work_dir,
                env={**context.env_vars} if context.env_vars else None,
            )

            # Wait with timeout
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=context.timeout,
            )

            execution_time = time.time() - start_time

            result = ExecutionResult(
                stdout=stdout.decode(),
                stderr=stderr.decode(),
                returncode=proc.returncode,
                execution_time=execution_time,
            )

            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                success=result.success,
                user_id=context.user_id,
                resource_usage={"execution_time": execution_time},
            )

            return result

        except asyncio.TimeoutError:
            proc.kill()
            execution_time = time.time() - start_time

            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                success=False,
                user_id=context.user_id,
                details={"error": "timeout", "execution_time": execution_time},
            )

            return ExecutionResult(
                returncode=1,
                error="Command timed out",
                execution_time=execution_time,
            )

        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"Command execution failed: {e}")

            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                success=False,
                user_id=context.user_id,
                details={"error": str(e), "execution_time": execution_time},
            )

            return ExecutionResult(
                returncode=1,
                error=str(e),
                execution_time=execution_time,
            )

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """Read file with path validation"""
        validator = PathValidator(work_dir=context.work_dir)
        try:
            validated_path = validator.validate(path, mode="read")
        except ValidationError as e:
            self.audit_logger.log_validation_failed(
                session_id=context.session_id,
                mode=context.mode,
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
                mode=context.mode,
                operation="read",
                success=True,
                user_id=context.user_id,
            )

            return content

        except Exception as e:
            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=context.mode,
                operation="read",
                success=False,
                user_id=context.user_id,
                details={"error": str(e)},
            )
            raise SandboxError(f"Failed to read file: {e}")

    async def write_file(
        self, path: str, content: str, context: ExecutionContext
    ) -> bool:
        """Write file with path validation"""
        validator = PathValidator(work_dir=context.work_dir)
        try:
            validated_path = validator.validate(path, mode="write")
        except ValidationError as e:
            self.audit_logger.log_validation_failed(
                session_id=context.session_id,
                mode=context.mode,
                validation_type="path",
                value=path,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            raise

        try:
            validated_path.parent.mkdir(parents=True, exist_ok=True)
            with open(validated_path, "w") as f:
                f.write(content)

            self.audit_logger.log_file_access(
                path=str(validated_path),
                session_id=context.session_id,
                mode=context.mode,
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
                mode=context.mode,
                operation="write",
                success=False,
                user_id=context.user_id,
                details={"error": str(e)},
            )
            raise SandboxError(f"Failed to write file: {e}")

    async def cleanup(self) -> None:
        """No cleanup needed for process executor"""
        pass

    async def health_check(self) -> bool:
        """Process executor is always healthy"""
        return True


class NoOpSandboxExecutor(SandboxExecutor):
    """
    No-op sandbox executor that only validates commands and paths.

    WARNING: This provides minimal protection and should only be used
    in trusted environments for development/testing.
    """

    def __init__(self, rules_path: Optional[str] = None):
        self.command_validator = CommandValidator(rules_path)
        self.audit_logger = get_audit_logger()
        logger.warning("Using NoOpSandboxExecutor - minimal security protection!")

    async def execute_bash(
        self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """Execute without sandbox (validation only)"""
        # Still validate the command
        try:
            self.command_validator.validate(command)
        except ValidationError as e:
            self.audit_logger.log_command_blocked(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                reason=str(e),
                risk_level=e.risk_level,
                user_id=context.user_id,
            )
            return ExecutionResult(returncode=1, error=str(e))

        start_time = time.time()

        try:
            # Use shell=True since this is the no-op variant
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=context.work_dir,
            )

            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=context.timeout,
            )

            execution_time = time.time() - start_time

            result = ExecutionResult(
                stdout=stdout.decode(),
                stderr=stderr.decode(),
                returncode=proc.returncode,
                execution_time=execution_time,
            )

            self.audit_logger.log_command_executed(
                command=command,
                session_id=context.session_id,
                mode=context.mode,
                success=result.success,
                user_id=context.user_id,
                resource_usage={"execution_time": execution_time},
            )

            return result

        except asyncio.TimeoutError:
            proc.kill()
            return ExecutionResult(returncode=1, error="Timeout")

        except Exception as e:
            return ExecutionResult(returncode=1, error=str(e))

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """Read file with path validation"""
        validator = PathValidator(work_dir=context.work_dir)
        validated_path = validator.validate(path, mode="read")

        with open(validated_path, "r") as f:
            return f.read()

    async def write_file(
        self, path: str, content: str, context: ExecutionContext
    ) -> bool:
        """Write file with path validation"""
        validator = PathValidator(work_dir=context.work_dir)
        validated_path = validator.validate(path, mode="write")

        validated_path.parent.mkdir(parents=True, exist_ok=True)
        with open(validated_path, "w") as f:
            f.write(content)

        return True

    async def cleanup(self) -> None:
        """No cleanup needed"""
        pass

    async def health_check(self) -> bool:
        """Always healthy"""
        return True


def is_docker_available() -> bool:
    """Check if Docker is available"""
    if not DOCKER_AVAILABLE:
        return False

    try:
        client = docker.from_env()
        client.ping()
        return True
    except Exception:
        return False
