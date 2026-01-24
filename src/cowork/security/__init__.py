"""
Client-side security module for cowork.

Provides sandbox executors for client-side task execution.
"""

from .client_sandbox import (
    ClientDockerSandboxExecutor,
    ClientProcessSandboxExecutor,
    NoOpSandboxExecutor,
    is_docker_available,
)

__all__ = [
    "ClientDockerSandboxExecutor",
    "ClientProcessSandboxExecutor",
    "NoOpSandboxExecutor",
    "is_docker_available",
]
