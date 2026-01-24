"""
Cleanup service for sandbox infrastructure.

Handles:
- Workspace directory cleanup (TTL-based)
- Orphaned container cleanup
- Stale session cleanup
- Resource cleanup
"""

import asyncio
import shutil
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Dict, List

try:
    import docker
    DOCKER_AVAILABLE = True
except ImportError:
    DOCKER_AVAILABLE = False
    docker = None

logger = logging.getLogger(__name__)


class CleanupService:
    """
    Background cleanup service.

    Features:
    - Scheduled workspace cleanup
    - Orphaned container detection and cleanup
    - Stale session cleanup
    - Configurable cleanup policies
    """

    def __init__(
        self,
        workspace_base: str = "/var/lib/cowork/workspaces",
        workspace_ttl_hours: int = 24,
        cleanup_interval_minutes: int = 15,
        orphan_check_interval_minutes: int = 5,
    ):
        """
        Initialize cleanup service.

        Args:
            workspace_base: Base directory for workspaces
            workspace_ttl_hours: Hours to keep workspace after last access
            cleanup_interval_minutes: Minutes between cleanup runs
            orphan_check_interval_minutes: Minutes between orphan checks
        """
        self.workspace_base = Path(workspace_base)
        self.workspace_ttl_hours = workspace_ttl_hours
        self.cleanup_interval = cleanup_interval_minutes * 60
        self.orphan_check_interval = orphan_check_interval_minutes * 60

        # Background tasks
        self._workspace_cleanup_task: Optional[asyncio.Task] = None
        self._orphan_cleanup_task: Optional[asyncio.Task] = None
        self._running = False

        # Docker client
        if DOCKER_AVAILABLE:
            try:
                self.docker_client = docker.from_env()
            except Exception:
                self.docker_client = None
        else:
            self.docker_client = None

        # Stats
        self.stats = {
            "workspaces_cleaned": 0,
            "workspaces_cleaned_size_mb": 0,
            "orphan_containers_cleaned": 0,
            "last_cleanup_time": None,
            "last_orphan_check_time": None,
        }

        logger.info(
            f"CleanupService initialized "
            f"(workspace_ttl={workspace_ttl_hours}h, interval={cleanup_interval_minutes}m)"
        )

    async def start(self):
        """Start cleanup service"""
        if self._running:
            logger.warning("Cleanup service already running")
            return

        self._running = True

        # Ensure workspace base exists
        self.workspace_base.mkdir(parents=True, exist_ok=True)

        # Start background tasks
        self._workspace_cleanup_task = asyncio.create_task(self._workspace_cleanup_loop())
        self._orphan_cleanup_task = asyncio.create_task(self._orphan_cleanup_loop())

        logger.info("CleanupService started")

    async def stop(self):
        """Stop cleanup service"""
        if not self._running:
            return

        self._running = False

        # Cancel background tasks
        if self._workspace_cleanup_task:
            self._workspace_cleanup_task.cancel()
            try:
                await self._workspace_cleanup_task
            except asyncio.CancelledError:
                pass

        if self._orphan_cleanup_task:
            self._orphan_cleanup_task.cancel()
            try:
                await self._orphan_cleanup_task
            except asyncio.CancelledError:
                pass

        logger.info("CleanupService stopped")

    async def cleanup_workspace(self, session_id: str) -> bool:
        """
        Manually cleanup a specific workspace.

        Args:
            session_id: Session identifier

        Returns:
            True if cleaned up successfully
        """
        workspace = self.workspace_base / session_id

        if not workspace.exists():
            logger.warning(f"Workspace not found: {session_id}")
            return False

        try:
            # Get size before cleanup
            size_bytes = await self._get_directory_size(workspace)

            # Remove workspace
            await asyncio.get_event_loop().run_in_executor(
                None, shutil.rmtree, workspace
            )

            self.stats["workspaces_cleaned"] += 1
            self.stats["workspaces_cleaned_size_mb"] += size_bytes / (1024 * 1024)

            logger.info(f"Cleaned up workspace {session_id} ({size_bytes / (1024 * 1024):.1f}MB)")
            return True

        except Exception as e:
            logger.error(f"Failed to cleanup workspace {session_id}: {e}")
            return False

    async def cleanup_expired_workspaces(self) -> int:
        """
        Cleanup all expired workspaces.

        Returns:
            Number of workspaces cleaned up
        """
        if not self.workspace_base.exists():
            return 0

        cutoff_time = datetime.now() - timedelta(hours=self.workspace_ttl_hours)
        cleaned = 0

        try:
            # Get all workspace directories
            workspaces = [
                d for d in self.workspace_base.iterdir()
                if d.is_dir()
            ]

            for workspace in workspaces:
                try:
                    # Check metadata file
                    metadata_file = workspace / ".workspace_meta"

                    if metadata_file.exists():
                        # Parse created_at timestamp
                        try:
                            metadata = metadata_file.read_text()
                            created_at_str = metadata.split("created_at=")[1].split("\n")[0]
                            created_at = datetime.fromisoformat(created_at_str)

                            if created_at < cutoff_time:
                                # Expired, cleanup
                                if await self.cleanup_workspace(workspace.name):
                                    cleaned += 1

                        except Exception as e:
                            logger.error(f"Failed to parse metadata for {workspace.name}: {e}")
                            # If metadata is corrupt, check by directory mtime
                            mtime = datetime.fromtimestamp(workspace.stat().st_mtime)
                            if mtime < cutoff_time:
                                if await self.cleanup_workspace(workspace.name):
                                    cleaned += 1

                    else:
                        # No metadata, check by directory mtime
                        mtime = datetime.fromtimestamp(workspace.stat().st_mtime)
                        if mtime < cutoff_time:
                            if await self.cleanup_workspace(workspace.name):
                                cleaned += 1

                except Exception as e:
                    logger.error(f"Error checking workspace {workspace.name}: {e}")

            if cleaned > 0:
                logger.info(f"Cleaned up {cleaned} expired workspaces")

            return cleaned

        except Exception as e:
            logger.error(f"Error during workspace cleanup: {e}")
            return cleaned

    async def cleanup_orphaned_containers(self) -> int:
        """
        Cleanup orphaned containers (containers without a managing pool).

        Returns:
            Number of containers cleaned up
        """
        if not self.docker_client:
            return 0

        cleaned = 0

        try:
            # Get all cowork-sandbox containers
            containers = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.docker_client.containers.list(
                    all=True,
                    filters={"ancestor": "cowork-sandbox"}
                ),
            )

            for container in containers:
                try:
                    # Check if container is managed by pool
                    labels = container.labels
                    is_managed = labels.get("managed_by") == "cowork-sandbox-pool"

                    if not is_managed:
                        # Orphaned container, cleanup
                        logger.warning(f"Found orphaned container {container.id[:12]}, cleaning up")

                        await asyncio.get_event_loop().run_in_executor(
                            None, lambda: container.stop(timeout=5)
                        )
                        await asyncio.get_event_loop().run_in_executor(
                            None, container.remove
                        )

                        cleaned += 1
                        self.stats["orphan_containers_cleaned"] += 1

                except Exception as e:
                    logger.error(f"Failed to cleanup orphaned container: {e}")

            if cleaned > 0:
                logger.info(f"Cleaned up {cleaned} orphaned containers")

            return cleaned

        except Exception as e:
            logger.error(f"Error during orphan cleanup: {e}")
            return cleaned

    async def get_stats(self) -> Dict:
        """Get cleanup statistics"""
        # Get workspace stats
        workspace_count = 0
        workspace_total_size = 0

        if self.workspace_base.exists():
            try:
                workspaces = [
                    d for d in self.workspace_base.iterdir()
                    if d.is_dir()
                ]
                workspace_count = len(workspaces)

                for workspace in workspaces:
                    try:
                        size = await self._get_directory_size(workspace)
                        workspace_total_size += size
                    except Exception:
                        pass

            except Exception as e:
                logger.error(f"Failed to get workspace stats: {e}")

        return {
            "current": {
                "workspace_count": workspace_count,
                "workspace_total_size_mb": workspace_total_size / (1024 * 1024),
            },
            "stats": self.stats.copy(),
            "config": {
                "workspace_ttl_hours": self.workspace_ttl_hours,
                "cleanup_interval_minutes": self.cleanup_interval / 60,
                "orphan_check_interval_minutes": self.orphan_check_interval / 60,
            },
        }

    async def _get_directory_size(self, path: Path) -> int:
        """Get total size of directory in bytes"""
        total_size = 0

        try:
            for item in path.rglob("*"):
                if item.is_file():
                    try:
                        total_size += item.stat().st_size
                    except Exception:
                        pass

        except Exception as e:
            logger.error(f"Failed to calculate directory size: {e}")

        return total_size

    async def _workspace_cleanup_loop(self):
        """Background loop for workspace cleanup"""
        logger.info("Workspace cleanup loop started")

        # Do initial cleanup after a short delay
        await asyncio.sleep(60)

        while self._running:
            try:
                logger.info("Running scheduled workspace cleanup")

                cleaned = await self.cleanup_expired_workspaces()

                self.stats["last_cleanup_time"] = datetime.now().isoformat()

                logger.info(f"Workspace cleanup completed (cleaned {cleaned} workspaces)")

                # Wait for next cleanup
                await asyncio.sleep(self.cleanup_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in workspace cleanup loop: {e}")
                await asyncio.sleep(60)  # Wait before retrying

        logger.info("Workspace cleanup loop stopped")

    async def _orphan_cleanup_loop(self):
        """Background loop for orphan container cleanup"""
        logger.info("Orphan cleanup loop started")

        # Do initial check after a short delay
        await asyncio.sleep(30)

        while self._running:
            try:
                logger.debug("Checking for orphaned containers")

                cleaned = await self.cleanup_orphaned_containers()

                self.stats["last_orphan_check_time"] = datetime.now().isoformat()

                if cleaned > 0:
                    logger.info(f"Orphan cleanup completed (cleaned {cleaned} containers)")

                # Wait for next check
                await asyncio.sleep(self.orphan_check_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in orphan cleanup loop: {e}")
                await asyncio.sleep(60)

        logger.info("Orphan cleanup loop stopped")
