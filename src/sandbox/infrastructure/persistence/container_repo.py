"""容器仓储实现

实现IContainerRepository接口，管理Docker容器。
"""
from typing import Any

from src._shared.utils.logger import get_logger
from src.sandbox.domain import Container, ContainerState, IContainerRepository

try:
    import docker
    from docker.models.containers import Container as DockerContainer
    DOCKER_AVAILABLE = True
except ImportError:
    docker = None  # type: ignore
    DockerContainer = Any  # type: ignore
    DOCKER_AVAILABLE = False

logger = get_logger(__name__)


class DockerContainerRepository(IContainerRepository):
    """Docker容器仓储实现

    职责：
    - 创建和管理Docker容器
    - 健康检查
    - 容器销毁
    """

    def __init__(self, docker_client: Any = None):
        if not DOCKER_AVAILABLE:
            raise RuntimeError("Docker SDK未安装，请运行: pip install docker")

        self.docker_client = docker_client or docker.from_env()

    async def create_container(self, config: dict) -> Container:
        """创建Docker容器

        Args:
            config: 容器配置

        Returns:
            Container: 容器实体
        """
        try:
            # 默认配置
            default_config = {
                "image": "python:3.10-slim",
                "detach": True,
                "remove": False,
                "mem_limit": "1g",
                "cpu_quota": 50000,
                "network_mode": "bridge",
                "security_opt": ["no-new-privileges"],
                "cap_drop": ["ALL"],
            }
            default_config.update(config)

            # 创建容器
            docker_container = self.docker_client.containers.run(**default_config)

            # 创建实体
            container = Container(
                container_id=docker_container.id,
                docker_container=docker_container,
                state=ContainerState.CREATING,
            )

            # 等待容器就绪
            docker_container.reload()
            if docker_container.status == "running":
                container.mark_ready()

            logger.info(f"容器创建成功: {container.container_id[:12]}")
            return container

        except Exception as e:
            logger.error(f"创建容器失败: {e}")
            raise

    async def get_container(self, container_id: str) -> Container | None:
        """获取容器

        Args:
            container_id: 容器ID

        Returns:
            Container | None: 容器实体
        """
        try:
            docker_container = self.docker_client.containers.get(container_id)
            docker_container.reload()

            # 映射状态
            state = ContainerState.READY
            if docker_container.status != "running":
                state = ContainerState.UNHEALTHY

            return Container(
                container_id=container_id,
                docker_container=docker_container,
                state=state,
            )
        except Exception as e:
            logger.warning(f"获取容器失败: {e}")
            return None

    async def list_available_containers(self) -> list[Container]:
        """列出可用容器

        Returns:
            list[Container]: 可用容器列表
        """
        containers = []
        try:
            docker_containers = self.docker_client.containers.list(
                filters={"status": "running"}
            )

            for dc in docker_containers:
                container = Container(
                    container_id=dc.id,
                    docker_container=dc,
                    state=ContainerState.READY,
                )
                containers.append(container)

        except Exception as e:
            logger.error(f"列出容器失败: {e}")

        return containers

    async def destroy_container(self, container_id: str) -> None:
        """销毁容器

        Args:
            container_id: 容器ID
        """
        try:
            docker_container = self.docker_client.containers.get(container_id)
            docker_container.stop(timeout=5)
            docker_container.remove(force=True)
            logger.info(f"容器销毁成功: {container_id[:12]}")
        except Exception as e:
            logger.error(f"销毁容器失败: {e}")
            raise

    async def health_check_container(self, container_id: str) -> bool:
        """检查容器健康状态

        Args:
            container_id: 容器ID

        Returns:
            bool: 是否健康
        """
        try:
            docker_container = self.docker_client.containers.get(container_id)
            docker_container.reload()
            return docker_container.status == "running"
        except Exception:
            return False
