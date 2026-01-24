"""
Abstract sandbox executor interface and common types.

This module provides the base interface for sandbox execution,
shared by both client-side and server-side implementations.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any


class SandboxMode(Enum):
    """Sandbox execution mode"""
    CLIENT_SIDE = "client"  # Client-side sandbox (cowork scenario)
    SERVER_SIDE = "server"  # Server-side sandbox (agent scenario)


class SandboxLevel(Enum):
    """Sandbox isolation level"""
    NONE = "none"  # No sandbox (validation only) - client-side only
    BASIC = "basic"  # Process-level isolation
    STANDARD = "standard"  # Docker container isolation
    STRICT = "strict"  # Docker + additional security (gVisor/seccomp)
    K8S = "k8s"  # Kubernetes job-based isolation


@dataclass
class ExecutionContext:
    """
    Execution context for sandbox operations.

    Attributes:
        work_dir: Working directory for command execution
        session_id: Session/conversation identifier
        mode: Sandbox mode (client or server)
        level: Isolation level
        memory_limit: Memory limit (e.g., "1g", "512m")
        cpu_quota: CPU quota in microseconds (100000 = 100% of one core)
        timeout: Execution timeout in seconds
        network_mode: Network mode (none, bridge, host)
        allow_network: Whether to allow network access
        readonly_root: Make root filesystem read-only
        user_id: User identifier for audit logging
        env_vars: Environment variables to set
    """
    work_dir: str
    session_id: str
    mode: SandboxMode = SandboxMode.CLIENT_SIDE
    level: SandboxLevel = SandboxLevel.STANDARD
    memory_limit: str = "1g"
    cpu_quota: int = 50000  # 50% CPU
    timeout: int = 300  # 5 minutes
    network_mode: str = "bridge"
    allow_network: bool = True
    readonly_root: bool = False
    user_id: Optional[str] = None
    env_vars: Dict[str, str] = field(default_factory=dict)


@dataclass
class ExecutionResult:
    """
    Result of a sandbox execution.

    Attributes:
        stdout: Standard output
        stderr: Standard error
        returncode: Exit code (0 = success)
        execution_time: Execution time in seconds
        peak_memory: Peak memory usage in bytes
        error: Error message if execution failed
    """
    stdout: str = ""
    stderr: str = ""
    returncode: int = 0
    execution_time: float = 0.0
    peak_memory: int = 0
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        """Check if execution was successful"""
        return self.returncode == 0 and self.error is None


class SandboxExecutor(ABC):
    """
    Abstract base class for sandbox executors.

    Implementations must provide methods for:
    - Executing bash commands
    - Reading files
    - Writing files
    - Resource cleanup
    """

    @abstractmethod
    async def execute_bash(
        self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """
        Execute a bash command in the sandbox.

        Args:
            command: Shell command to execute
            context: Execution context with security settings

        Returns:
            ExecutionResult with stdout, stderr, and exit code

        Raises:
            ValidationError: If command fails security validation
            SandboxError: If sandbox operation fails
        """
        pass

    @abstractmethod
    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """
        Read a file from the sandbox.

        Args:
            path: File path to read
            context: Execution context

        Returns:
            File content as string

        Raises:
            ValidationError: If path fails security validation
            SandboxError: If file operation fails
        """
        pass

    @abstractmethod
    async def write_file(
        self, path: str, content: str, context: ExecutionContext
    ) -> bool:
        """
        Write a file to the sandbox.

        Args:
            path: File path to write
            content: Content to write
            context: Execution context

        Returns:
            True if write was successful

        Raises:
            ValidationError: If path fails security validation
            SandboxError: If file operation fails
        """
        pass

    @abstractmethod
    async def cleanup(self) -> None:
        """
        Clean up sandbox resources.

        This should:
        - Stop any running containers
        - Remove temporary files
        - Release resources
        """
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if sandbox is healthy and ready.

        Returns:
            True if sandbox is operational
        """
        pass


class SandboxError(Exception):
    """Base exception for sandbox errors"""
    pass


class ContainerNotFoundError(SandboxError):
    """Raised when container cannot be found"""
    pass


class ResourceExhaustedError(SandboxError):
    """Raised when system resources are exhausted"""
    pass


class SandboxTimeoutError(SandboxError):
    """Raised when execution times out"""
    pass
