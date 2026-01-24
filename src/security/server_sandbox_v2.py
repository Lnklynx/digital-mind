"""
Production-grade server-side sandbox executor using SandboxService.

This executor integrates with the complete sandbox service infrastructure:
- Container pool management
- Resource monitoring
- Health checking
- Metrics collection
"""

import asyncio
import logging
from pathlib import Path
from typing import Optional

from src.security.sandbox_executor import (
    SandboxExecutor,
    ExecutionContext,
    ExecutionResult,
    SandboxError,
)
from src.security.sandbox_service import get_service
from src.security.validators import CommandValidator, PathValidator, ValidationError
from src.security.audit import get_audit_logger, SandboxMode

logger = logging.getLogger(__name__)


class ServerSandboxExecutor(SandboxExecutor):
    """
    Production-grade server-side sandbox executor.

    Uses the full sandbox service infrastructure for:
    - Container pool management
    - Resource monitoring and limits
    - Automatic cleanup
    - Health monitoring
    """

    def __init__(
        self,
        workspace_base: str = "/var/lib/cowork/workspaces",
        rules_path: Optional[str] = None,
    ):
        """
        Initialize server sandbox executor.

        Args:
            workspace_base: Base directory for workspaces
            rules_path: Path to sandbox rules
        """
        self.workspace_base = Path(workspace_base)
        self.rules_path = rules_path

        # Get service instance
        self.service = get_service()

        # Validators
        self.command_validator = CommandValidator(rules_path)
        self.audit_logger = get_audit_logger()

        logger.info("ServerSandboxExecutor initialized")

    async def execute_bash(
        self, command: str, context: ExecutionContext
    ) -> ExecutionResult:
        """Execute bash command using sandbox service"""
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
            return ExecutionResult(
                returncode=1,
                error=f"Command validation failed: {e}",
            )

        # Get workspace directory
        workspace = self.workspace_base / context.session_id
        workspace.mkdir(parents=True, exist_ok=True)

        # Create metadata file if not exists
        metadata_file = workspace / ".workspace_meta"
        if not metadata_file.exists():
            from datetime import datetime
            metadata_file.write_text(f"created_at={datetime.utcnow().isoformat()}\n")

        # Execute using service
        try:
            result = await self.service.execute_command(
                command=command,
                session_id=context.session_id,
                work_dir=str(workspace),
                timeout=context.timeout,
                allow_network=context.allow_network,
                user_id=context.user_id,
            )

            return result

        except Exception as e:
            logger.error(f"Execution failed: {e}")
            return ExecutionResult(
                returncode=1,
                error=str(e),
            )

    async def read_file(self, path: str, context: ExecutionContext) -> str:
        """Read file from workspace"""
        workspace = self.workspace_base / context.session_id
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
        workspace = self.workspace_base / context.session_id
        workspace.mkdir(parents=True, exist_ok=True)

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
        """Cleanup is handled by the service"""
        # Service handles cleanup automatically
        pass

    async def health_check(self) -> bool:
        """Check if service is healthy"""
        try:
            health = await self.service.health_check()
            return health.get("healthy", False)
        except Exception:
            return False
