"""
Container pool management for sandbox service.

Provides efficient container lifecycle management with:
- Pre-warmed container pool
- Automatic scaling
- Health monitoring
- Resource tracking
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, List, Set
from enum import Enum

try:
    import docker
    from docker.models.containers import Container
    from docker.errors import DockerException, NotFound, APIError
    DOCKER_AVAILABLE = True
except ImportError:
    DOCKER_AVAILABLE = False
    docker = None  # type: ignore
    Container = None  # type: ignore

logger = logging.getLogger(__name__)


class ContainerState(Enum):
    """Container lifecycle states"""
    CREATING = "creating"
    READY = "ready"
    IN_USE = "in_use"
    UNHEALTHY = "unhealthy"
    STOPPING = "stopping"
    STOPPED = "stopped"


@dataclass
class PooledContainer:
    """Container in the pool with metadata"""
    container: 'Container'
    state: ContainerState = ContainerState.READY
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    use_count: int = 0
    session_id: Optional[str] = None

    @property
    def age_seconds(self) -> float:
        """Get container age in seconds"""
        return time.time() - self.created_at

    @property
    def idle_seconds(self) -> float:
        """Get idle time in seconds"""
        return time.time() - self.last_used

    @property
    def container_id(self) -> str:
        """Get container ID (short)"""
        return self.container.id[:12] if self.container else "unknown"


class ContainerPoolConfig:
    """Configuration for container pool"""

    def __init__(
        self,
        min_size: int = 2,
        max_size: int = 20,
        max_idle_time: int = 300,  # 5 minutes
        max_container_lifetime: int = 3600,  # 1 hour
        max_use_count: int = 100,
        health_check_interval: int = 30,
        image: str = "cowork-sandbox:latest",
        memory_limit: str = "512m",
        cpu_quota: int = 30000,
        network_mode: str = "none",
    ):
        self.min_size = min_size
        self.max_size = max_size
        self.max_idle_time = max_idle_time
        self.max_container_lifetime = max_container_lifetime
        self.max_use_count = max_use_count
        self.health_check_interval = health_check_interval
        self.image = image
        self.memory_limit = memory_limit
        self.cpu_quota = cpu_quota
        self.network_mode = network_mode


class ContainerPool:
    """
    Production-grade container pool manager.

    Features:
    - Pre-warmed containers for fast allocation
    - Automatic scaling within min/max bounds
    - Health monitoring and auto-recovery
    - Idle container cleanup
    - Container lifetime limits
    - Usage tracking and metrics
    """

    def __init__(self, config: Optional[ContainerPoolConfig] = None):
        """
        Initialize container pool.

        Args:
            config: Pool configuration
        """
        if not DOCKER_AVAILABLE:
            raise RuntimeError("Docker SDK not available")

        self.config = config or ContainerPoolConfig()
        self.docker_client = docker.from_env()

        # Pool state
        self.containers: Dict[str, PooledContainer] = {}
        self.available: Set[str] = set()  # Container IDs available for use
        self.in_use: Set[str] = set()  # Container IDs in use

        # Locks
        self._lock = asyncio.Lock()
        self._scaling_lock = asyncio.Lock()

        # Background tasks
        self._health_check_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False

        # Metrics
        self.metrics = {
            "total_created": 0,
            "total_destroyed": 0,
            "total_allocations": 0,
            "total_releases": 0,
            "allocation_wait_time": 0.0,
        }

        logger.info(f"ContainerPool initialized (min={self.config.min_size}, max={self.config.max_size})")

    async def start(self):
        """Start the pool and background tasks"""
        if self._running:
            logger.warning("Pool already running")
            return

        self._running = True

        # Ensure image is available
        await self._ensure_image()

        # Pre-warm pool to minimum size
        await self._scale_to_min()

        # Start background tasks
        self._health_check_task = asyncio.create_task(self._health_check_loop())
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

        logger.info(f"ContainerPool started with {len(self.available)} containers")

    async def stop(self):
        """Stop the pool and cleanup all containers"""
        if not self._running:
            return

        self._running = False

        # Cancel background tasks
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

        # Cleanup all containers
        await self._cleanup_all_containers()

        logger.info("ContainerPool stopped")

    async def acquire(self, session_id: str, timeout: float = 30.0) -> Container:
        """
        Acquire a container from the pool.

        Args:
            session_id: Session identifier
            timeout: Maximum wait time in seconds

        Returns:
            Container instance

        Raises:
            TimeoutError: If no container available within timeout
            RuntimeError: If pool is not running
        """
        if not self._running:
            raise RuntimeError("Pool is not running")

        start_time = time.time()

        async with self._lock:
            # Try to get available container
            if self.available:
                container_id = self.available.pop()
                pooled = self.containers[container_id]

                # Mark as in use
                pooled.state = ContainerState.IN_USE
                pooled.session_id = session_id
                pooled.last_used = time.time()
                pooled.use_count += 1
                self.in_use.add(container_id)

                self.metrics["total_allocations"] += 1
                wait_time = time.time() - start_time
                self.metrics["allocation_wait_time"] += wait_time

                logger.debug(f"Acquired container {pooled.container_id} for session {session_id}")

                # Trigger scaling if needed
                asyncio.create_task(self._scale_if_needed())

                return pooled.container

        # No container immediately available, wait for one
        logger.info(f"No container available, waiting (session={session_id})")

        deadline = start_time + timeout
        while time.time() < deadline:
            await asyncio.sleep(0.5)

            async with self._lock:
                if self.available:
                    container_id = self.available.pop()
                    pooled = self.containers[container_id]

                    pooled.state = ContainerState.IN_USE
                    pooled.session_id = session_id
                    pooled.last_used = time.time()
                    pooled.use_count += 1
                    self.in_use.add(container_id)

                    self.metrics["total_allocations"] += 1
                    wait_time = time.time() - start_time
                    self.metrics["allocation_wait_time"] += wait_time

                    logger.debug(f"Acquired container {pooled.container_id} after wait")
                    return pooled.container

        raise TimeoutError(f"No container available within {timeout}s")

    async def release(self, container: Container):
        """
        Release a container back to the pool.

        Args:
            container: Container to release
        """
        container_id = container.id

        async with self._lock:
            if container_id not in self.containers:
                logger.warning(f"Releasing unknown container {container_id[:12]}")
                return

            pooled = self.containers[container_id]

            # Check if container should be retired
            if (
                pooled.use_count >= self.config.max_use_count
                or pooled.age_seconds >= self.config.max_container_lifetime
            ):
                logger.info(
                    f"Retiring container {pooled.container_id} "
                    f"(age={pooled.age_seconds:.0f}s, uses={pooled.use_count})"
                )
                await self._destroy_container(container_id)
                # Create replacement
                asyncio.create_task(self._scale_if_needed())
                return

            # Return to available pool
            pooled.state = ContainerState.READY
            pooled.session_id = None
            pooled.last_used = time.time()

            if container_id in self.in_use:
                self.in_use.remove(container_id)

            self.available.add(container_id)
            self.metrics["total_releases"] += 1

            logger.debug(f"Released container {pooled.container_id}")

    async def get_stats(self) -> Dict:
        """Get pool statistics"""
        async with self._lock:
            return {
                "total_containers": len(self.containers),
                "available": len(self.available),
                "in_use": len(self.in_use),
                "min_size": self.config.min_size,
                "max_size": self.config.max_size,
                "metrics": self.metrics.copy(),
                "containers": [
                    {
                        "id": p.container_id,
                        "state": p.state.value,
                        "age_seconds": p.age_seconds,
                        "idle_seconds": p.idle_seconds,
                        "use_count": p.use_count,
                        "session_id": p.session_id,
                    }
                    for p in self.containers.values()
                ],
            }

    # Internal methods

    async def _ensure_image(self):
        """Ensure Docker image is available"""
        try:
            self.docker_client.images.get(self.config.image)
            logger.info(f"Image {self.config.image} is available")
        except Exception as e:
            logger.error(f"Image {self.config.image} not found: {e}")
            raise RuntimeError(f"Docker image {self.config.image} not available")

    async def _create_container(self) -> Optional[PooledContainer]:
        """Create a new container"""
        try:
            container = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.docker_client.containers.create(
                    image=self.config.image,
                    command="/bin/bash",
                    detach=True,
                    stdin_open=True,
                    tty=True,
                    working_dir="/workspace",
                    mem_limit=self.config.memory_limit,
                    cpu_quota=self.config.cpu_quota,
                    cpu_period=100000,
                    network_mode=self.config.network_mode,
                    security_opt=["no-new-privileges:true", "seccomp=default"],
                    cap_drop=["ALL"],
                    read_only=True,
                    tmpfs={"/tmp": "size=100m,mode=1777"},
                    pids_limit=100,
                    user="sandbox",
                    auto_remove=False,
                    labels={"managed_by": "cowork-sandbox-pool"},
                ),
            )

            # Start container
            await asyncio.get_event_loop().run_in_executor(None, container.start)

            pooled = PooledContainer(
                container=container,
                state=ContainerState.READY,
            )

            self.containers[container.id] = pooled
            self.available.add(container.id)
            self.metrics["total_created"] += 1

            logger.info(f"Created container {pooled.container_id}")
            return pooled

        except Exception as e:
            logger.error(f"Failed to create container: {e}")
            return None

    async def _destroy_container(self, container_id: str):
        """Destroy a container"""
        if container_id not in self.containers:
            return

        pooled = self.containers[container_id]

        try:
            await asyncio.get_event_loop().run_in_executor(
                None, lambda: pooled.container.stop(timeout=5)
            )
            await asyncio.get_event_loop().run_in_executor(
                None, pooled.container.remove
            )

            logger.debug(f"Destroyed container {pooled.container_id}")

        except Exception as e:
            logger.error(f"Failed to destroy container {pooled.container_id}: {e}")

        finally:
            # Remove from tracking
            del self.containers[container_id]
            self.available.discard(container_id)
            self.in_use.discard(container_id)
            self.metrics["total_destroyed"] += 1

    async def _scale_to_min(self):
        """Scale pool to minimum size"""
        async with self._scaling_lock:
            current_size = len(self.containers)
            needed = self.config.min_size - current_size

            if needed <= 0:
                return

            logger.info(f"Scaling pool to minimum size (creating {needed} containers)")

            tasks = [self._create_container() for _ in range(needed)]
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _scale_if_needed(self):
        """Scale pool if needed based on availability"""
        async with self._scaling_lock:
            current_size = len(self.containers)
            available_count = len(self.available)

            # Scale up if low on available containers
            if available_count == 0 and current_size < self.config.max_size:
                to_create = min(2, self.config.max_size - current_size)
                logger.info(f"Scaling up pool (creating {to_create} containers)")

                tasks = [self._create_container() for _ in range(to_create)]
                await asyncio.gather(*tasks, return_exceptions=True)

            # Scale down if too many idle containers
            elif available_count > self.config.min_size and current_size > self.config.min_size:
                to_remove = min(
                    available_count - self.config.min_size,
                    current_size - self.config.min_size,
                )

                if to_remove > 0:
                    logger.info(f"Scaling down pool (removing {to_remove} containers)")

                    # Remove oldest idle containers
                    idle_containers = [
                        (cid, self.containers[cid])
                        for cid in self.available
                    ]
                    idle_containers.sort(key=lambda x: x[1].last_used)

                    for cid, _ in idle_containers[:to_remove]:
                        await self._destroy_container(cid)

    async def _health_check_loop(self):
        """Background task for health checking"""
        logger.info("Health check loop started")

        while self._running:
            try:
                await asyncio.sleep(self.config.health_check_interval)

                async with self._lock:
                    unhealthy = []

                    for container_id, pooled in list(self.containers.items()):
                        try:
                            # Refresh container info
                            await asyncio.get_event_loop().run_in_executor(
                                None, pooled.container.reload
                            )

                            # Check if still running
                            if pooled.container.status != "running":
                                logger.warning(f"Container {pooled.container_id} is not running")
                                unhealthy.append(container_id)

                        except Exception as e:
                            logger.error(f"Health check failed for {pooled.container_id}: {e}")
                            unhealthy.append(container_id)

                    # Remove unhealthy containers
                    for container_id in unhealthy:
                        await self._destroy_container(container_id)

                    # Ensure minimum size
                    if len(self.containers) < self.config.min_size:
                        asyncio.create_task(self._scale_to_min())

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in health check loop: {e}")

        logger.info("Health check loop stopped")

    async def _cleanup_loop(self):
        """Background task for cleaning up idle containers"""
        logger.info("Cleanup loop started")

        while self._running:
            try:
                await asyncio.sleep(60)  # Check every minute

                async with self._lock:
                    to_cleanup = []

                    for container_id, pooled in list(self.containers.items()):
                        # Skip in-use containers
                        if pooled.state == ContainerState.IN_USE:
                            continue

                        # Remove containers that are too old or idle too long
                        if (
                            pooled.age_seconds >= self.config.max_container_lifetime
                            or pooled.idle_seconds >= self.config.max_idle_time
                        ):
                            to_cleanup.append(container_id)

                    if to_cleanup:
                        logger.info(f"Cleaning up {len(to_cleanup)} idle/old containers")

                        for container_id in to_cleanup:
                            await self._destroy_container(container_id)

                        # Ensure minimum size
                        if len(self.containers) < self.config.min_size:
                            asyncio.create_task(self._scale_to_min())

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup loop: {e}")

        logger.info("Cleanup loop stopped")

    async def _cleanup_all_containers(self):
        """Cleanup all containers in the pool"""
        logger.info(f"Cleaning up {len(self.containers)} containers")

        async with self._lock:
            for container_id in list(self.containers.keys()):
                await self._destroy_container(container_id)

        logger.info("All containers cleaned up")
