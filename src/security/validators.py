"""
Validators for command and path security.

Provides:
- CommandValidator: Whitelist/blacklist/injection detection for shell commands
- PathValidator: Path traversal prevention and sensitive file protection
"""

import re
import shlex
from pathlib import Path
from typing import List, Optional, Set
import yaml


class ValidationError(Exception):
    """Raised when validation fails"""
    def __init__(self, message: str, risk_level: str = "HIGH"):
        super().__init__(message)
        self.risk_level = risk_level


class CommandValidator:
    """
    Validates shell commands against security policies.

    Features:
    - Whitelist: Allow only safe command patterns
    - Blacklist: Block dangerous operations
    - Injection detection: Detect shell metacharacters and command chaining
    """

    def __init__(self, rules_path: Optional[str] = None):
        """
        Initialize validator with rules from YAML file.

        Args:
            rules_path: Path to sandbox_rules.yaml, or None to use defaults
        """
        self.rules = self._load_rules(rules_path)
        self.whitelist_patterns = self._compile_patterns(
            self.rules.get("command_whitelist", [])
        )
        self.blacklist_patterns = self._compile_patterns(
            self.rules.get("command_blacklist", [])
        )
        self.injection_patterns = self._compile_patterns(
            self.rules.get("injection_patterns", [])
        )

    def _load_rules(self, rules_path: Optional[str]) -> dict:
        """Load rules from YAML file or return defaults"""
        if rules_path:
            try:
                with open(rules_path, 'r') as f:
                    return yaml.safe_load(f) or {}
            except FileNotFoundError:
                pass

        # Default rules (minimal protection)
        return {
            "command_whitelist": [
                {"pattern": r"^git\s+(status|diff|log|show|branch|checkout|pull|push|commit|add|clone)"},
                {"pattern": r"^npm\s+(install|test|run|build|start|ci)"},
                {"pattern": r"^python\s+[^;&|$`]+\.py"},
                {"pattern": r"^pytest\s+"},
                {"pattern": r"^pip\s+(install|list|show|freeze)"},
                {"pattern": r"^ls\s+(-[alh]+\s+)?[^/]"},
                {"pattern": r"^cat\s+[^;&|$`/]+"},
                {"pattern": r"^echo\s+"},
                {"pattern": r"^mkdir\s+[^;&|$`]+"},
                {"pattern": r"^cd\s+[^;&|$`]+"},
            ],
            "command_blacklist": [
                {"pattern": r"rm\s+-rf?\s+/"},
                {"pattern": r"rm\s+.*\*"},
                {"pattern": r"dd\s+if="},
                {"pattern": r"mkfs\."},
                {"pattern": r"sudo|su\s+"},
                {"pattern": r"chmod\s+[+\-]?[rwx]*\s+/"},
                {"pattern": r":\(\)\s*\{\s*:|&\s*\}:;"},  # Fork bomb
                {"pattern": r"curl.*\||wget.*\|"},
                {"pattern": r"nc\s+.*-e"},
            ],
            "injection_patterns": [
                {"pattern": r";(?!.*['\"])"},  # Command separator
                {"pattern": r"\$\([^)]*\)"},  # Command substitution
                {"pattern": r"`[^`]+`"},  # Backticks
                {"pattern": r"&&|\|\|"},  # Logical operators
                {"pattern": r"[^\\]>|[^\\]<|>>"},  # Redirection
            ]
        }

    def _compile_patterns(self, pattern_list: List[dict]) -> List[re.Pattern]:
        """Compile regex patterns from rule list"""
        return [
            re.compile(item["pattern"], re.IGNORECASE)
            for item in pattern_list
        ]

    def validate(self, command: str) -> None:
        """
        Validate a command against all security rules.

        Args:
            command: Shell command to validate

        Raises:
            ValidationError: If command fails validation
        """
        command = command.strip()

        if not command:
            raise ValidationError("Empty command", risk_level="LOW")

        # Check for injection patterns first (highest risk)
        for pattern in self.injection_patterns:
            if pattern.search(command):
                raise ValidationError(
                    f"Command contains potential injection pattern: {pattern.pattern}",
                    risk_level="CRITICAL"
                )

        # Check blacklist (dangerous operations)
        for pattern in self.blacklist_patterns:
            if pattern.search(command):
                raise ValidationError(
                    f"Command matches blacklist pattern: {pattern.pattern}",
                    risk_level="HIGH"
                )

        # Check whitelist (only if configured)
        if self.whitelist_patterns:
            for pattern in self.whitelist_patterns:
                if pattern.match(command):
                    return  # Command is whitelisted

            raise ValidationError(
                f"Command not in whitelist: {command[:50]}...",
                risk_level="MEDIUM"
            )

    def is_safe(self, command: str) -> bool:
        """
        Check if command is safe (non-throwing version).

        Returns:
            True if command passes validation, False otherwise
        """
        try:
            self.validate(command)
            return True
        except ValidationError:
            return False

    def parse_command(self, command: str) -> List[str]:
        """
        Safely parse command into argument list.

        This uses shlex to avoid shell injection when using subprocess.

        Args:
            command: Command string to parse

        Returns:
            List of command arguments
        """
        try:
            return shlex.split(command)
        except ValueError as e:
            raise ValidationError(f"Failed to parse command: {e}", risk_level="HIGH")


class PathValidator:
    """
    Validates file paths to prevent directory traversal and unauthorized access.

    Features:
    - Restrict access to allowed directories
    - Block sensitive files (.env, .ssh, credentials, etc.)
    - Resolve symlinks and normalize paths
    - Separate read/write permissions
    """

    # Default sensitive patterns to block
    DEFAULT_BLOCKED_PATTERNS = [
        "/etc/*",
        "/root/*",
        "/var/log/*",
        "~/.ssh/*",
        "**/.env",
        "**/.aws/*",
        "**/credentials*",
        "**/.git/config",
        "**/id_rsa*",
        "**/id_dsa*",
        "**/secrets*",
    ]

    def __init__(
        self,
        allowed_paths: Optional[List[str]] = None,
        blocked_patterns: Optional[List[str]] = None,
        work_dir: Optional[str] = None
    ):
        """
        Initialize path validator.

        Args:
            allowed_paths: List of allowed directory patterns (or None to allow work_dir)
            blocked_patterns: Additional patterns to block
            work_dir: Working directory to restrict access to
        """
        self.work_dir = Path(work_dir).resolve() if work_dir else Path.cwd()

        # Set allowed paths
        if allowed_paths:
            self.allowed_paths = [Path(p).expanduser().resolve() for p in allowed_paths]
        else:
            self.allowed_paths = [self.work_dir]

        # Set blocked patterns
        self.blocked_patterns = self.DEFAULT_BLOCKED_PATTERNS.copy()
        if blocked_patterns:
            self.blocked_patterns.extend(blocked_patterns)

    def _matches_pattern(self, path: Path, pattern: str) -> bool:
        """Check if path matches a glob pattern"""
        # Expand ~ in pattern
        pattern = pattern.replace("~", str(Path.home()))

        # Special handling for filename-only patterns like "**/.env"
        if pattern.startswith("**/"):
            # Match if the filename ends with the pattern
            filename_pattern = pattern[3:]  # Remove "**/
            if str(path).endswith(filename_pattern) or path.name == filename_pattern.lstrip("/"):
                return True

        # Convert glob pattern to regex
        # ** matches any path (including /)
        # * matches any character except /
        regex_pattern = pattern.replace("**", "###DOUBLESTAR###")
        regex_pattern = regex_pattern.replace("*", "[^/]*")
        regex_pattern = regex_pattern.replace("###DOUBLESTAR###", ".*")
        regex_pattern = f"^{regex_pattern}$"

        return re.match(regex_pattern, str(path)) is not None

    def _is_blocked(self, path: Path) -> bool:
        """Check if path matches any blocked pattern"""
        for pattern in self.blocked_patterns:
            if self._matches_pattern(path, pattern):
                return True
        return False

    def _is_within_allowed(self, path: Path) -> bool:
        """Check if path is within any allowed directory"""
        for allowed_path in self.allowed_paths:
            try:
                path.relative_to(allowed_path)
                return True
            except ValueError:
                continue
        return False

    def validate(self, path: str, mode: str = "read") -> Path:
        """
        Validate a file path.

        Args:
            path: File path to validate
            mode: Access mode - "read" or "write"

        Returns:
            Resolved absolute Path object

        Raises:
            ValidationError: If path is not allowed
        """
        # Normalize and resolve path
        try:
            path_obj = Path(path).expanduser()

            # Make relative paths relative to work_dir
            if not path_obj.is_absolute():
                path_obj = self.work_dir / path_obj

            # Resolve symlinks and normalize
            resolved_path = path_obj.resolve()
        except (ValueError, RuntimeError) as e:
            raise ValidationError(
                f"Invalid path: {e}",
                risk_level="HIGH"
            )

        # Check if path is blocked
        if self._is_blocked(resolved_path):
            raise ValidationError(
                f"Access to sensitive path is blocked: {resolved_path}",
                risk_level="CRITICAL"
            )

        # Check if path is within allowed directories
        if not self._is_within_allowed(resolved_path):
            raise ValidationError(
                f"Path is outside allowed directories: {resolved_path}",
                risk_level="HIGH"
            )

        # For write operations, check if we're trying to write to critical files
        if mode == "write":
            # Additional write-specific checks could go here
            pass

        return resolved_path

    def is_safe(self, path: str, mode: str = "read") -> bool:
        """
        Check if path is safe (non-throwing version).

        Returns:
            True if path passes validation, False otherwise
        """
        try:
            self.validate(path, mode)
            return True
        except ValidationError:
            return False

    def validate_multiple(self, paths: List[str], mode: str = "read") -> List[Path]:
        """
        Validate multiple paths at once.

        Returns:
            List of resolved Path objects

        Raises:
            ValidationError: If any path fails validation
        """
        return [self.validate(p, mode) for p in paths]
