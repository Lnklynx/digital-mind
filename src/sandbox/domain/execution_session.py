"""执行会话实体

执行会话跟踪命令执行的历史和状态。
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ExecutionSession:
    """执行会话实体

    职责：
    - 跟踪会话的执行历史
    - 记录命令执行结果
    - 统计会话使用情况
    """
    session_id: str
    user_id: str | None = None
    created_at: datetime = field(default_factory=datetime.now)
    last_executed_at: datetime | None = None
    total_executions: int = 0
    successful_executions: int = 0
    failed_executions: int = 0
    execution_history: list[dict[str, Any]] = field(default_factory=list)

    def record_execution(
            self,
            command: str,
            success: bool,
            execution_time: float,
            result: dict[str, Any] | None = None
    ) -> None:
        """记录一次执行

        Args:
            command: 执行的命令
            success: 是否成功
            execution_time: 执行时间（秒）
            result: 执行结果
        """
        self.total_executions += 1
        if success:
            self.successful_executions += 1
        else:
            self.failed_executions += 1

        self.last_executed_at = datetime.now()

        # 记录到历史（保留最近100条）
        self.execution_history.append({
            "command": command,
            "success": success,
            "execution_time": execution_time,
            "result": result,
            "timestamp": self.last_executed_at.isoformat(),
        })

        # 限制历史记录大小
        if len(self.execution_history) > 100:
            self.execution_history = self.execution_history[-100:]

    @property
    def success_rate(self) -> float:
        """成功率"""
        if self.total_executions == 0:
            return 0.0
        return self.successful_executions / self.total_executions

    @property
    def age_hours(self) -> float:
        """会话年龄（小时）"""
        return (datetime.now() - self.created_at).total_seconds() / 3600

    def is_suspicious(self, failure_threshold: int = 10) -> bool:
        """判断会话是否可疑

        Args:
            failure_threshold: 失败次数阈值

        Returns:
            bool: 是否可疑
        """
        # 连续失败过多
        if self.failed_executions >= failure_threshold:
            return True

        # 成功率过低
        if self.total_executions >= 10 and self.success_rate < 0.3:
            return True

        return False
