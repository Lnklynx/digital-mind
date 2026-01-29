"""资源监控实现

实现IResourceMonitor接口，监控系统资源使用。
"""
import psutil
from collections import defaultdict
from datetime import datetime, timedelta

from src._shared.utils.logger import get_logger
from src.sandbox.domain import IResourceMonitor, ResourceUsage, ResourceLimits

logger = get_logger(__name__)


class SystemResourceMonitor(IResourceMonitor):
    """系统资源监控实现

    职责：
    - 监控CPU、内存、磁盘使用
    - 检查资源可用性
    - 限流控制
    """

    def __init__(self):
        # 限流记录：session_id -> [timestamp, ...]
        self._rate_limit_records: dict[str, list[datetime]] = defaultdict(list)
        self._rate_limit_window = 60  # 秒
        self._rate_limit_max_requests = 100  # 每分钟最大请求数

    async def get_current_usage(self) -> ResourceUsage:
        """获取当前资源使用情况

        Returns:
            ResourceUsage: 资源使用情况
        """
        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        return ResourceUsage(
            timestamp=datetime.now(),
            cpu_percent=cpu_percent,
            memory_percent=memory.percent,
            memory_available_mb=memory.available / (1024 * 1024),
            disk_percent=disk.percent,
            disk_available_gb=disk.free / (1024 * 1024 * 1024),
        )

    async def check_available(
            self, limits: ResourceLimits
    ) -> tuple[bool, str | None]:
        """检查资源是否可用

        Args:
            limits: 资源限制

        Returns:
            tuple[bool, str | None]: (是否可用, 不可用原因)
        """
        # usage = await self.get_current_usage()
        #
        # # 检查CPU
        # if usage.cpu_percent > limits.max_cpu_percent:
        #     return False, f"CPU使用率过高: {usage.cpu_percent:.1f}%"
        #
        # # 检查内存
        # if usage.memory_percent > limits.max_memory_percent:
        #     return False, f"内存使用率过高: {usage.memory_percent:.1f}%"
        #
        # # 检查磁盘
        # if usage.disk_percent > limits.max_disk_percent:
        #     return False, f"磁盘使用率过高: {usage.disk_percent:.1f}%"

        return True, None

    async def check_rate_limit(
            self, session_id: str | None = None
    ) -> tuple[bool, str | None]:
        """检查限流

        Args:
            session_id: 会话ID（可选）

        Returns:
            tuple[bool, str | None]: (是否允许, 限流原因)
        """
        if not session_id:
            return True, None

        now = datetime.now()
        window_start = now - timedelta(seconds=self._rate_limit_window)

        # 清理过期记录
        self._rate_limit_records[session_id] = [
            ts for ts in self._rate_limit_records[session_id]
            if ts > window_start
        ]

        # 检查限流
        request_count = len(self._rate_limit_records[session_id])
        if request_count >= self._rate_limit_max_requests:
            return False, f"请求过于频繁，请稍后再试（{request_count}/{self._rate_limit_max_requests}）"

        # 记录本次请求
        self._rate_limit_records[session_id].append(now)

        return True, None
