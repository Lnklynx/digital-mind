"""
Safe command executor wrapper for built-in tools.

This module provides a simple wrapper that tools can use to execute
commands and file operations safely through the sandbox system.
"""

from typing import Optional
from pathlib import Path

from src.security.sandbox_executor import (
    SandboxExecutor,
    ExecutionContext,
    ExecutionResult,
    SandboxMode,
    SandboxLevel,
)
from src.security.sandbox_factory import get_sandbox_executor


class SafeCommandExecutor:
    """
    Safe command executor for built-in tools.

    This provides a simple API for tools to execute commands safely
    without needing to understand the sandbox implementation details.

    Usage:
        executor = SafeCommandExecutor(session_id="conv-123")
        result = await executor.execute("git status")
        content = await executor.read_file("README.md")
        await executor.write_file("output.txt", "Hello!")
    """

    def __init__(
        self,
        session_id: str,
        work_dir: Optional[str] = None,
        mode: SandboxMode = SandboxMode.SERVER_SIDE,
        user_id: Optional[str] = None,
    ):
        """
        Initialize safe executor.

        Args:
            session_id: Session/conversation identifier
            work_dir: Working directory (default: current directory)
            mode: Sandbox mode (CLIENT_SIDE or SERVER_SIDE)
            user_id: User identifier for audit logging
        """
        self.session_id = session_id
        self.work_dir = work_dir or str(Path.cwd())
        self.mode = mode
        self.user_id = user_id

        # Get sandbox executor from factory
        self.sandbox: SandboxExecutor = get_sandbox_executor(mode=mode)

    def _create_context(
        self,
        timeout: int = 300,
        memory_limit: str = "512m",
        allow_network: bool = False,
    ) -> ExecutionContext:
        """Create execution context with defaults"""
        return ExecutionContext(
            work_dir=self.work_dir,
            session_id=self.session_id,
            mode=self.mode,
            timeout=timeout,
            memory_limit=memory_limit,
            allow_network=allow_network,
            user_id=self.user_id,
        )

    async def execute(
        self,
        command: str,
        timeout: int = 300,
        memory_limit: str = "512m",
        allow_network: bool = False,
    ) -> ExecutionResult:
        """
        Execute a command safely.

        Args:
            command: Shell command to execute
            timeout: Execution timeout in seconds
            memory_limit: Memory limit (e.g., "512m", "1g")
            allow_network: Whether to allow network access

        Returns:
            ExecutionResult with stdout, stderr, and exit code

        Example:
            result = await executor.execute("git status")
            if result.success:
                print(result.stdout)
        """
        context = self._create_context(
            timeout=timeout,
            memory_limit=memory_limit,
            allow_network=allow_network,
        )

        return await self.sandbox.execute_bash(command, context)

    async def read_file(self, path: str) -> str:
        """
        Read a file safely.

        Args:
            path: File path to read (relative or absolute)

        Returns:
            File content as string

        Raises:
            ValidationError: If path is not allowed
            SandboxError: If read fails

        Example:
            content = await executor.read_file("README.md")
        """
        context = self._create_context()
        return await self.sandbox.read_file(path, context)

    async def write_file(self, path: str, content: str) -> bool:
        """
        Write a file safely.

        Args:
            path: File path to write (relative or absolute)
            content: Content to write

        Returns:
            True if write was successful

        Raises:
            ValidationError: If path is not allowed
            SandboxError: If write fails

        Example:
            await executor.write_file("output.txt", "Hello World!")
        """
        context = self._create_context()
        return await self.sandbox.write_file(path, content, context)

    async def cleanup(self):
        """Clean up sandbox resources"""
        await self.sandbox.cleanup()

    @property
    def is_healthy(self) -> bool:
        """Check if sandbox is healthy"""
        import asyncio
        return asyncio.run(self.sandbox.health_check())


# Convenience functions for quick usage

async def safe_execute(
    command: str,
    session_id: str,
    work_dir: Optional[str] = None,
    mode: SandboxMode = SandboxMode.SERVER_SIDE,
    timeout: int = 300,
    allow_network: bool = False,
) -> ExecutionResult:
    """
    Execute a command safely (convenience function).

    Args:
        command: Shell command to execute
        session_id: Session identifier
        work_dir: Working directory
        mode: Sandbox mode
        timeout: Execution timeout
        allow_network: Allow network access

    Returns:
        ExecutionResult

    Example:
        result = await safe_execute("ls -la", session_id="conv-123")
    """
    executor = SafeCommandExecutor(
        session_id=session_id,
        work_dir=work_dir,
        mode=mode,
    )
    return await executor.execute(command, timeout=timeout, allow_network=allow_network)


async def safe_read_file(
    path: str,
    session_id: str,
    work_dir: Optional[str] = None,
    mode: SandboxMode = SandboxMode.SERVER_SIDE,
) -> str:
    """
    Read a file safely (convenience function).

    Args:
        path: File path
        session_id: Session identifier
        work_dir: Working directory
        mode: Sandbox mode

    Returns:
        File content

    Example:
        content = await safe_read_file("README.md", session_id="conv-123")
    """
    executor = SafeCommandExecutor(
        session_id=session_id,
        work_dir=work_dir,
        mode=mode,
    )
    return await executor.read_file(path)


async def safe_write_file(
    path: str,
    content: str,
    session_id: str,
    work_dir: Optional[str] = None,
    mode: SandboxMode = SandboxMode.SERVER_SIDE,
) -> bool:
    """
    Write a file safely (convenience function).

    Args:
        path: File path
        content: Content to write
        session_id: Session identifier
        work_dir: Working directory
        mode: Sandbox mode

    Returns:
        True if successful

    Example:
        await safe_write_file("output.txt", "Hello!", session_id="conv-123")
    """
    executor = SafeCommandExecutor(
        session_id=session_id,
        work_dir=work_dir,
        mode=mode,
    )
    return await executor.write_file(path, content)
