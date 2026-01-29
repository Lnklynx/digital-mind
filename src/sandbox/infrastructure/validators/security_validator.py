"""
安全校验器

合并命令校验和路径校验功能。
"""

import re
import shlex
from pathlib import Path
from typing import List, Optional

import yaml


class ValidationError(Exception):
    """校验失败异常"""

    def __init__(self, message: str, risk_level: str = "HIGH"):
        super().__init__(message)
        self.risk_level = risk_level


class SecurityValidator:
    """安全校验器

    职责：
    - 命令安全校验（黑名单、注入检测）
    - 路径安全校验（目录遍历防护）
    """

    # 默认敏感路径模式
    DEFAULT_BLOCKED_PATHS = [
        "/etc/*",
        "/root/*",
        "~/.ssh/*",
        "**/.env",
        "**/.aws/*",
        "**/credentials*",
        "**/id_rsa*",
        "**/secrets*",
    ]

    def __init__(
            self,
            rules_path: Optional[str] = None,
            work_dir: Optional[str] = None,
            allowed_paths: Optional[List[str]] = None,
    ):
        """初始化安全校验器

        Args:
            rules_path: 规则文件路径
            work_dir: 工作目录
            allowed_paths: 允许访问的路径列表
        """
        self.work_dir = Path(work_dir).resolve() if work_dir else Path.cwd()
        self.allowed_paths = (
            [Path(p).expanduser().resolve() for p in allowed_paths]
            if allowed_paths else [self.work_dir]
        )

        # 加载命令规则
        self._rules = self._load_rules(rules_path)
        self._blacklist_patterns = self._compile_patterns(
            self._rules.get("command_blacklist", [])
        )
        self._injection_patterns = self._compile_patterns(
            self._rules.get("injection_patterns", [])
        )

    def _load_rules(self, rules_path: Optional[str]) -> dict:
        """加载规则"""
        if rules_path:
            try:
                with open(rules_path, 'r') as f:
                    return yaml.safe_load(f) or {}
            except FileNotFoundError:
                pass

        return {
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
                {"pattern": r"\$\([^)]*\)"},  # Command substitution
                {"pattern": r"`[^`]+`"},  # Backticks
            ]
        }

    def _compile_patterns(self, pattern_list: List[dict]) -> List[re.Pattern]:
        """编译正则模式"""
        return [
            re.compile(item["pattern"], re.IGNORECASE)
            for item in pattern_list
        ]

    # ========== 命令校验 ==========

    def validate_command(self, command: str) -> None:
        """校验命令安全性

        Raises:
            ValidationError: 校验失败
        """
        command = command.strip()

        if not command:
            raise ValidationError("空命令", risk_level="LOW")

        # 检查注入模式
        for pattern in self._injection_patterns:
            if pattern.search(command):
                raise ValidationError(
                    f"命令包含潜在注入模式: {pattern.pattern}",
                    risk_level="CRITICAL"
                )

        # 检查黑名单
        for pattern in self._blacklist_patterns:
            if pattern.search(command):
                raise ValidationError(
                    f"命令匹配黑名单: {pattern.pattern}",
                    risk_level="HIGH"
                )

    def is_command_safe(self, command: str) -> bool:
        """检查命令是否安全（不抛异常）"""
        try:
            self.validate_command(command)
            return True
        except ValidationError:
            return False

    def parse_command(self, command: str) -> List[str]:
        """解析命令为参数列表"""
        try:
            return shlex.split(command)
        except ValueError as e:
            raise ValidationError(f"命令解析失败: {e}", risk_level="HIGH")

    # ========== 路径校验 ==========

    def validate_path(self, path: str, mode: str = "read") -> Path:
        """校验路径安全性

        Args:
            path: 文件路径
            mode: 访问模式（read/write）

        Returns:
            Path: 规范化后的路径

        Raises:
            ValidationError: 校验失败
        """
        try:
            path_obj = Path(path).expanduser()
            if not path_obj.is_absolute():
                path_obj = self.work_dir / path_obj
            resolved_path = path_obj.resolve()
        except (ValueError, RuntimeError) as e:
            raise ValidationError(f"无效路径: {e}", risk_level="HIGH")

        # 检查敏感路径
        if self._is_blocked_path(resolved_path):
            raise ValidationError(
                f"访问敏感路径被阻止: {resolved_path}",
                risk_level="CRITICAL"
            )

        # 检查是否在允许目录内
        if not self._is_within_allowed(resolved_path):
            raise ValidationError(
                f"路径超出允许范围: {resolved_path}",
                risk_level="HIGH"
            )

        return resolved_path

    def is_path_safe(self, path: str, mode: str = "read") -> bool:
        """检查路径是否安全（不抛异常）"""
        try:
            self.validate_path(path, mode)
            return True
        except ValidationError:
            return False

    def _is_blocked_path(self, path: Path) -> bool:
        """检查是否为敏感路径"""
        for pattern in self.DEFAULT_BLOCKED_PATHS:
            if self._matches_pattern(path, pattern):
                return True
        return False

    def _is_within_allowed(self, path: Path) -> bool:
        """检查是否在允许目录内"""
        for allowed_path in self.allowed_paths:
            try:
                path.relative_to(allowed_path)
                return True
            except ValueError:
                continue
        return False

    def _matches_pattern(self, path: Path, pattern: str) -> bool:
        """检查路径是否匹配模式"""
        pattern = pattern.replace("~", str(Path.home()))

        if pattern.startswith("**/"):
            filename_pattern = pattern[3:]
            if str(path).endswith(filename_pattern) or path.name == filename_pattern.lstrip("/"):
                return True

        regex_pattern = pattern.replace("**", "###DOUBLESTAR###")
        regex_pattern = regex_pattern.replace("*", "[^/]*")
        regex_pattern = regex_pattern.replace("###DOUBLESTAR###", ".*")
        regex_pattern = f"^{regex_pattern}$"

        return re.match(regex_pattern, str(path)) is not None
