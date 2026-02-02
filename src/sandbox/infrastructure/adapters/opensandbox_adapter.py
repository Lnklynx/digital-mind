"""OpenSandbox 适配器

封装 OpenSandbox SDK，实现 IContainerRepository 接口。
"""
from datetime import timedelta
from typing import Any, Dict, Optional

from opensandbox import Sandbox
from opensandbox.config import ConnectionConfig

from src._shared.utils.logger import get_logger
from src.sandbox.domain import Container, ContainerState, IContainerRepository

logger = get_logger(__name__)


class OpenSandboxAdapter(IContainerRepository):
    """OpenSandbox 适配器

    职责：
    - 封装 OpenSandbox SDK 调用
    - 管理沙箱生命周期
    - 健康检查
    """

    def __init__(
            self,
            base_url: str,
            api_key: Optional[str] = None,
            image: str = "opensandbox/agent-sandbox:latest",
            timeout: int = 300,
            entrypoint: Optional[list] = None,
            env: Optional[Dict[str, str]] = None,
    ):
        """初始化 OpenSandbox 适配器

        Args:
            base_url: OpenSandbox Server 地址
            api_key: API 密钥（可选）
            image: 沙箱镜像
            timeout: 默认超时时间（秒）
            entrypoint: 自定义 entrypoint（可选）
        """
        self.base_url = base_url
        self.api_key = api_key
        self.image = image
        self.timeout = timeout
        self.entrypoint = entrypoint
        self.env = env
        self._sandboxes: Dict[str, Sandbox] = {}

    def _get_entrypoint(self) -> Optional[list]:
        """根据镜像类型获取 entrypoint"""
        if self.entrypoint:
            return self.entrypoint

        image_lower = self.image.lower()
        if "code-interpreter" in image_lower:
            return ["/opt/opensandbox/code-interpreter.sh"]
        return None

    async def create_container(self, config: dict) -> Container:
        """创建 OpenSandbox 沙箱"""
        try:
            image = config.get("image", self.image)
            timeout = config.get("timeout", self.timeout)

            connection_config = ConnectionConfig(
                domain=self.base_url,
                api_key=self.api_key,
                request_timeout=timedelta(seconds=timeout),
            )

            entrypoint = self._get_entrypoint()
            logger.info(f"创建 OpenSandbox 沙箱: image={image}, entrypoint={entrypoint}")

            create_kwargs: Dict[str, Any] = {"connection_config": connection_config}
            if entrypoint:
                create_kwargs["entrypoint"] = entrypoint
            env = config.get("env") or self.env
            if env:
                create_kwargs["env"] = env

            sandbox = await Sandbox.create(image, **create_kwargs)
            self._sandboxes[sandbox.id] = sandbox

            # 预热
            logger.info(f"预热沙箱 {sandbox.id[:12]}...")
            try:
                await sandbox.commands.run("echo 'warmup'")
                logger.info(f"沙箱 {sandbox.id} 预热完成")
            except Exception as e:
                logger.warning(f"沙箱预热失败: {e}")

            container = Container(
                container_id=sandbox.id,
                sandbox_instance=sandbox,
                state=ContainerState.READY,
            )

            logger.info(f"OpenSandbox 沙箱创建成功: {sandbox.id[:12]}")
            return container

        except Exception as e:
            logger.error(f"创建 OpenSandbox 沙箱失败: {e}")
            raise

    async def get_container(self, container_id: str) -> Container | None:
        """获取容器"""
        sandbox = self._sandboxes.get(container_id)
        if sandbox is None:
            return None

        try:
            is_healthy = await sandbox.is_healthy()
            state = ContainerState.READY if is_healthy else ContainerState.UNHEALTHY
            return Container(
                container_id=container_id,
                sandbox_instance=sandbox,
                state=state,
            )
        except Exception as e:
            logger.warning(f"获取容器状态失败: {e}")
            return None

    async def list_available_containers(self) -> list[Container]:
        """列出可用容器"""
        containers = []
        for sandbox_id, sandbox in self._sandboxes.items():
            try:
                is_healthy = await sandbox.is_healthy()
                if is_healthy:
                    container = Container(
                        container_id=sandbox_id,
                        sandbox_instance=sandbox,
                        state=ContainerState.READY,
                    )
                    containers.append(container)
            except Exception as e:
                logger.warning(f"检查沙箱 {sandbox_id[:12]} 状态失败: {e}")
        return containers

    async def destroy_container(self, container_id: str) -> None:
        """销毁容器"""
        sandbox = self._sandboxes.pop(container_id, None)
        if sandbox is None:
            return

        try:
            await sandbox.kill()
            logger.info(f"OpenSandbox 沙箱销毁成功: {container_id[:12]}")
        except Exception as e:
            logger.error(f"销毁 OpenSandbox 沙箱失败: {e}")
            raise

    async def health_check_container(self, container_id: str) -> bool:
        """检查容器健康状态"""
        sandbox = self._sandboxes.get(container_id)
        if sandbox is None:
            return False

        try:
            return await sandbox.is_healthy()
        except Exception:
            return False

    def get_sandbox(self, container_id: str) -> Optional[Sandbox]:
        """获取沙箱实例"""
        return self._sandboxes.get(container_id)
