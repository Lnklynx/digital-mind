"""
Resource monitoring and enforcement for sandbox service.

Monitors and enforces:
- System resource usage (CPU, memory, disk)
- Container resource limits
- Concurrent execution limits
- Rate limiting
"""

import asyncio
import psutil
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from collections import deque

try:
    import docker
    DOCKER_AVAILABLE = True
except ImportError:
    DOCKER_AVAILABLE = False
    docker = None

logger = logging.getLogger(__name__)


@dataclass
class ResourceUsage:
    """Current resource usage snapshot"""
    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    memory_available_mb: float
    disk_percent: float
    disk_available_gb: float
    container_count: int = 0
    active_sessions: int = 0


@dataclass
class ResourceLimits:
    """Resource limit configuration"""
    max_cpu_percent: float = 80.0
    max_memory_percent: float = 85.0
    min_memory_available_mb: float = 512.0
    max_disk_percent: float = 90.0
    min_disk_available_gb: float = 1.0
    max_containers: int = 50
    max_concurrent_executions: int = 20


@dataclass
class RateLimitConfig:
    """Rate limiting configuration"""
    max_requests_per_minute: int = 100
    max_requests_per_session_per_minute: int = 10
    window_size: int = 60  # seconds


class ResourceMonitor:
    """
    System resource monitor and enforcer.

    Features:
    - Real-time resource monitoring
    - Resource limit enforcement
    - Rate limiting
    - Usage history and trends
    - Alerts and warnings
    """

    def __init__(
        self,
        limits: Optional[ResourceLimits] = None,
        rate_limit: Optional[RateLimitConfig] = None,
        history_size: int = 60,
    ):
        """
        Initialize resource monitor.

        Args:
            limits: Resource limits configuration
            rate_limit: Rate limiting configuration
            history_size: Number of historical snapshots to keep
        """
        self.limits = limits or ResourceLimits()
        self.rate_limit = rate_limit or RateLimitConfig()
        self.history_size = history_size

        # Usage history
        self.usage_history: deque[ResourceUsage] = deque(maxlen=history_size)

        # Rate limiting tracking
        self.request_timestamps: deque[datetime] = deque()
        self.session_requests: Dict[str, deque[datetime]] = {}

        # Current state
        self.active_executions = 0
        self.total_requests = 0
        self.total_denied = 0

        # Background task
        self._monitor_task: Optional[asyncio.Task] = None
        self._running = False

        # Docker client
        if DOCKER_AVAILABLE:
            try:
                self.docker_client = docker.from_env()
            except Exception:
                self.docker_client = None
        else:
            self.docker_client = None

        logger.info("ResourceMonitor initialized")

    async def start(self):
        """Start the monitor"""
        if self._running:
            return

        self._running = True
        self._monitor_task = asyncio.create_task(self._monitor_loop())

        logger.info("ResourceMonitor started")

    async def stop(self):
        """Stop the monitor"""
        if not self._running:
            return

        self._running = False

        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass

        logger.info("ResourceMonitor stopped")

    async def check_resources(self) -> tuple[bool, Optional[str]]:
        """
        Check if resources are available for new execution.

        Returns:
            Tuple of (allowed, reason)
            - allowed: True if resources available
            - reason: Reason for denial if not allowed
        """
        # Get current usage
        usage = await self._get_current_usage()

        # Check CPU
        if usage.cpu_percent > self.limits.max_cpu_percent:
            return False, f"CPU usage too high ({usage.cpu_percent:.1f}% > {self.limits.max_cpu_percent}%)"

        # Check memory
        if usage.memory_percent > self.limits.max_memory_percent:
            return False, f"Memory usage too high ({usage.memory_percent:.1f}% > {self.limits.max_memory_percent}%)"

        if usage.memory_available_mb < self.limits.min_memory_available_mb:
            return False, f"Insufficient memory available ({usage.memory_available_mb:.0f}MB < {self.limits.min_memory_available_mb}MB)"

        # Check disk
        if usage.disk_percent > self.limits.max_disk_percent:
            return False, f"Disk usage too high ({usage.disk_percent:.1f}% > {self.limits.max_disk_percent}%)"

        if usage.disk_available_gb < self.limits.min_disk_available_gb:
            return False, f"Insufficient disk space ({usage.disk_available_gb:.1f}GB < {self.limits.min_disk_available_gb}GB)"

        # Check container count
        if usage.container_count >= self.limits.max_containers:
            return False, f"Too many containers ({usage.container_count} >= {self.limits.max_containers})"

        # Check concurrent executions
        if self.active_executions >= self.limits.max_concurrent_executions:
            return False, f"Too many concurrent executions ({self.active_executions} >= {self.limits.max_concurrent_executions})"

        return True, None

    async def check_rate_limit(self, session_id: Optional[str] = None) -> tuple[bool, Optional[str]]:
        """
        Check if request is within rate limits.

        Args:
            session_id: Session identifier for per-session limits

        Returns:
            Tuple of (allowed, reason)
        """
        now = datetime.now()
        window_start = now - timedelta(seconds=self.rate_limit.window_size)

        # Clean old requests
        while self.request_timestamps and self.request_timestamps[0] < window_start:
            self.request_timestamps.popleft()

        # Check global rate limit
        if len(self.request_timestamps) >= self.rate_limit.max_requests_per_minute:
            return False, f"Global rate limit exceeded ({len(self.request_timestamps)} requests in last minute)"

        # Check per-session rate limit
        if session_id:
            if session_id not in self.session_requests:
                self.session_requests[session_id] = deque()

            session_queue = self.session_requests[session_id]

            # Clean old requests
            while session_queue and session_queue[0] < window_start:
                session_queue.popleft()

            if len(session_queue) >= self.rate_limit.max_requests_per_session_per_minute:
                return False, f"Session rate limit exceeded ({len(session_queue)} requests in last minute)"

            # Record request
            session_queue.append(now)

        # Record global request
        self.request_timestamps.append(now)
        self.total_requests += 1

        return True, None

    def record_execution_start(self):
        """Record start of an execution"""
        self.active_executions += 1

    def record_execution_end(self):
        """Record end of an execution"""
        self.active_executions = max(0, self.active_executions - 1)

    async def get_stats(self) -> Dict:
        """Get monitoring statistics"""
        current = await self._get_current_usage()

        # Calculate trends
        avg_cpu = 0.0
        avg_memory = 0.0
        if self.usage_history:
            avg_cpu = sum(u.cpu_percent for u in self.usage_history) / len(self.usage_history)
            avg_memory = sum(u.memory_percent for u in self.usage_history) / len(self.usage_history)

        return {
            "current": {
                "cpu_percent": current.cpu_percent,
                "memory_percent": current.memory_percent,
                "memory_available_mb": current.memory_available_mb,
                "disk_percent": current.disk_percent,
                "disk_available_gb": current.disk_available_gb,
                "container_count": current.container_count,
                "active_executions": self.active_executions,
            },
            "limits": {
                "max_cpu_percent": self.limits.max_cpu_percent,
                "max_memory_percent": self.limits.max_memory_percent,
                "min_memory_available_mb": self.limits.min_memory_available_mb,
                "max_disk_percent": self.limits.max_disk_percent,
                "min_disk_available_gb": self.limits.min_disk_available_gb,
                "max_containers": self.limits.max_containers,
                "max_concurrent_executions": self.limits.max_concurrent_executions,
            },
            "trends": {
                "avg_cpu_percent": avg_cpu,
                "avg_memory_percent": avg_memory,
                "history_size": len(self.usage_history),
            },
            "requests": {
                "total": self.total_requests,
                "denied": self.total_denied,
                "current_rpm": len(self.request_timestamps),
                "max_rpm": self.rate_limit.max_requests_per_minute,
            },
        }

    async def _get_current_usage(self) -> ResourceUsage:
        """Get current system resource usage"""
        # CPU
        cpu_percent = psutil.cpu_percent(interval=0.1)

        # Memory
        memory = psutil.virtual_memory()
        memory_percent = memory.percent
        memory_available_mb = memory.available / (1024 * 1024)

        # Disk
        disk = psutil.disk_usage('/')
        disk_percent = disk.percent
        disk_available_gb = disk.free / (1024 * 1024 * 1024)

        # Container count
        container_count = 0
        if self.docker_client:
            try:
                containers = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self.docker_client.containers.list(
                        filters={"label": "managed_by=cowork-sandbox-pool"}
                    ),
                )
                container_count = len(containers)
            except Exception as e:
                logger.error(f"Failed to get container count: {e}")

        return ResourceUsage(
            timestamp=datetime.now(),
            cpu_percent=cpu_percent,
            memory_percent=memory_percent,
            memory_available_mb=memory_available_mb,
            disk_percent=disk_percent,
            disk_available_gb=disk_available_gb,
            container_count=container_count,
            active_sessions=self.active_executions,
        )

    async def _monitor_loop(self):
        """Background monitoring loop"""
        logger.info("Resource monitor loop started")

        while self._running:
            try:
                await asyncio.sleep(5)  # Monitor every 5 seconds

                # Get current usage
                usage = await self._get_current_usage()
                self.usage_history.append(usage)

                # Check for warnings
                if usage.cpu_percent > self.limits.max_cpu_percent * 0.9:
                    logger.warning(f"CPU usage high: {usage.cpu_percent:.1f}%")

                if usage.memory_percent > self.limits.max_memory_percent * 0.9:
                    logger.warning(f"Memory usage high: {usage.memory_percent:.1f}%")

                if usage.disk_percent > self.limits.max_disk_percent * 0.9:
                    logger.warning(f"Disk usage high: {usage.disk_percent:.1f}%")

                if usage.container_count > self.limits.max_containers * 0.9:
                    logger.warning(f"Container count high: {usage.container_count}")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in monitor loop: {e}")

        logger.info("Resource monitor loop stopped")


class QuotaManager:
    """
    Manages resource quotas for sessions and users.

    Features:
    - Per-session resource quotas
    - Per-user resource quotas
    - Quota enforcement
    - Usage tracking
    """

    def __init__(self):
        """Initialize quota manager"""
        # Session quotas (session_id -> usage)
        self.session_usage: Dict[str, Dict] = {}

        # User quotas (user_id -> usage)
        self.user_usage: Dict[str, Dict] = {}

        logger.info("QuotaManager initialized")

    def check_session_quota(self, session_id: str, resource_type: str, amount: float) -> tuple[bool, Optional[str]]:
        """
        Check if session has quota for resource.

        Args:
            session_id: Session identifier
            resource_type: Type of resource (cpu_seconds, memory_mb_seconds, executions)
            amount: Amount of resource needed

        Returns:
            Tuple of (allowed, reason)
        """
        # TODO: Implement quota checking logic
        return True, None

    def record_usage(self, session_id: str, resource_type: str, amount: float):
        """Record resource usage for session"""
        if session_id not in self.session_usage:
            self.session_usage[session_id] = {}

        if resource_type not in self.session_usage[session_id]:
            self.session_usage[session_id][resource_type] = 0.0

        self.session_usage[session_id][resource_type] += amount

    def get_session_usage(self, session_id: str) -> Dict:
        """Get resource usage for session"""
        return self.session_usage.get(session_id, {})

    def reset_session(self, session_id: str):
        """Reset session usage"""
        if session_id in self.session_usage:
            del self.session_usage[session_id]
