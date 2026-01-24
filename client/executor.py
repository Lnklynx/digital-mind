import asyncio
import subprocess
import sys
from pathlib import Path
from typing import Any

# Add src to path for security module imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.security.validators import CommandValidator, PathValidator, ValidationError
from src.security.audit import get_audit_logger, SandboxMode

# Initialize validators
_command_validator: CommandValidator | None = None
_path_validator: PathValidator | None = None


def _get_command_validator() -> CommandValidator:
    """Get or create command validator instance"""
    global _command_validator
    if _command_validator is None:
        # Try to load rules from config
        rules_path = Path(__file__).parent.parent / "config" / "sandbox_rules.yaml"
        if rules_path.exists():
            _command_validator = CommandValidator(str(rules_path))
        else:
            _command_validator = CommandValidator()
    return _command_validator


def _get_path_validator(work_dir: str = ".") -> PathValidator:
    """Get or create path validator instance"""
    return PathValidator(work_dir=work_dir)


async def execute_task(task: dict) -> tuple[dict[str, Any], bool]:
    """执行任务，返回 (result, success)"""
    task_type = task["task_type"]
    payload = task["payload"]
    session_id = task.get("session_id", "unknown")  # Get session_id for audit logging

    try:
        if task_type == "bash":
            return await execute_bash(
                payload["command"],
                payload.get("working_dir", "."),
                payload.get("timeout", 60),
                session_id,
            )
        elif task_type == "file_read":
            return await read_file(
                payload["path"],
                payload.get("encoding", "utf-8"),
                payload.get("working_dir", "."),
                session_id,
            )
        elif task_type == "file_write":
            return await write_file(
                payload["path"],
                payload["content"],
                payload.get("encoding", "utf-8"),
                payload.get("working_dir", "."),
                session_id,
            )
        else:
            return {"error": f"Unknown task type: {task_type}"}, False
    except ValidationError as e:
        # Log validation failure
        audit_logger = get_audit_logger()
        if task_type == "bash":
            audit_logger.log_command_blocked(
                command=payload.get("command", ""),
                session_id=session_id,
                mode=SandboxMode.CLIENT_SIDE,
                reason=str(e),
                risk_level=e.risk_level,
            )
        else:
            audit_logger.log_validation_failed(
                session_id=session_id,
                mode=SandboxMode.CLIENT_SIDE,
                validation_type="path",
                value=payload.get("path", ""),
                reason=str(e),
                risk_level=e.risk_level,
            )
        return {"error": f"Security validation failed: {str(e)}"}, False
    except Exception as e:
        return {"error": str(e)}, False


async def execute_bash(
    command: str, working_dir: str, timeout: int, session_id: str
) -> tuple[dict, bool]:
    """执行 bash 命令（带安全验证）"""
    audit_logger = get_audit_logger()

    try:
        # Validate command
        validator = _get_command_validator()
        validator.validate(command)

        # Parse command safely (avoid shell injection)
        args = validator.parse_command(command)

        # Execute using subprocess.exec (safer than shell=True)
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=working_dir,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)

        result = {
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
            "returncode": proc.returncode,
        }

        success = proc.returncode == 0

        # Log execution
        audit_logger.log_command_executed(
            command=command,
            session_id=session_id,
            mode=SandboxMode.CLIENT_SIDE,
            success=success,
            resource_usage={"timeout": timeout, "working_dir": working_dir},
        )

        return result, success

    except asyncio.TimeoutError:
        proc.kill()
        audit_logger.log_command_executed(
            command=command,
            session_id=session_id,
            mode=SandboxMode.CLIENT_SIDE,
            success=False,
            details={"error": "timeout"},
        )
        return {"error": "Command timed out"}, False
    except ValidationError:
        # Re-raise validation errors to be caught by execute_task
        raise


async def read_file(
    path: str, encoding: str, working_dir: str, session_id: str
) -> tuple[dict, bool]:
    """读取文件（带路径验证）"""
    audit_logger = get_audit_logger()

    try:
        # Validate path
        validator = _get_path_validator(working_dir)
        validated_path = validator.validate(path, mode="read")

        # Read file
        with open(validated_path, "r", encoding=encoding) as f:
            content = f.read()

        # Log file access
        audit_logger.log_file_access(
            path=str(validated_path),
            session_id=session_id,
            mode=SandboxMode.CLIENT_SIDE,
            operation="read",
            success=True,
        )

        return {"content": content}, True

    except ValidationError:
        # Re-raise validation errors to be caught by execute_task
        raise
    except Exception as e:
        audit_logger.log_file_access(
            path=path,
            session_id=session_id,
            mode=SandboxMode.CLIENT_SIDE,
            operation="read",
            success=False,
            details={"error": str(e)},
        )
        raise


async def write_file(
    path: str, content: str, encoding: str, working_dir: str, session_id: str
) -> tuple[dict, bool]:
    """写入文件（带路径验证）"""
    audit_logger = get_audit_logger()

    try:
        # Validate path
        validator = _get_path_validator(working_dir)
        validated_path = validator.validate(path, mode="write")

        # Write file
        with open(validated_path, "w", encoding=encoding) as f:
            f.write(content)

        # Log file access
        audit_logger.log_file_access(
            path=str(validated_path),
            session_id=session_id,
            mode=SandboxMode.CLIENT_SIDE,
            operation="write",
            success=True,
            details={"size": len(content)},
        )

        return {"written": len(content)}, True

    except ValidationError:
        # Re-raise validation errors to be caught by execute_task
        raise
    except Exception as e:
        audit_logger.log_file_access(
            path=path,
            session_id=session_id,
            mode=SandboxMode.CLIENT_SIDE,
            operation="write",
            success=False,
            details={"error": str(e)},
        )
        raise
