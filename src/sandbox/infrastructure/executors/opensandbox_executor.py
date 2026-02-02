"""
OpenSandbox 执行器实现

使用 agent-sandbox SDK 实现 IExecutor 接口
"""

import time
from datetime import timedelta
from typing import Optional

from opensandbox import Sandbox
from opensandbox.config import ConnectionConfig

from src._shared.utils.logger import get_logger
from src.sandbox.domain.value_objects.value_objects import ExecutionContext, ExecutionResult

logger = get_logger(__name__)


class OpenSandboxExecutor:
    """OpenSandbox 执行器实现

    使用 agent-sandbox SDK 实现 IExecutor 接口，提供安全的沙箱执行环境。

    支持两种模式：
    1. 自管理模式：执行器自己创建和管理沙箱（向后兼容）
    2. 外部沙箱模式：使用外部传入的沙箱实例（推荐，与容器池配合使用）
    """

    def __init__(
            self,
            base_url: str,
            api_key: Optional[str] = None,
            image: str = "opensandbox/agent-sandbox:latest",
            timeout: int = 300,
            entrypoint: Optional[list] = None,
            env: Optional[dict[str, str]] = None,
    ):
        """初始化 OpenSandbox 执行器

        Args:
            base_url: OpenSandbox Server 地址（如 localhost:8080）
            api_key: API 密钥（可选）
            image: 沙箱镜像
            timeout: 默认超时时间（秒）
            entrypoint: 自定义 entrypoint（可选，默认根据镜像自动选择）
        """
        self.base_url = base_url
        self.api_key = api_key
        self.image = image
        self.timeout = timeout
        self.entrypoint = entrypoint
        self.env = env
        self._sandbox: Optional[Sandbox] = None
        self._sandbox_id: Optional[str] = None
        self._initialized = False
        self._external_sandbox: Optional[Sandbox] = None  # 外部传入的沙箱

    def set_sandbox(self, sandbox: Sandbox) -> None:
        """设置外部沙箱实例

        用于与容器池配合使用，执行器使用容器池提供的沙箱实例。

        Args:
            sandbox: OpenSandbox Sandbox 实例
        """
        self._external_sandbox = sandbox
        logger.debug(f"设置外部沙箱: {sandbox.id[:12]}")

    def clear_sandbox(self) -> None:
        """清除外部沙箱实例

        在容器释放时调用，确保下次执行使用新的沙箱。
        """
        self._external_sandbox = None

    def _get_active_sandbox(self) -> Optional[Sandbox]:
        """获取当前活动的沙箱实例

        优先使用外部传入的沙箱，否则使用自管理的沙箱。
        """
        return self._external_sandbox or self._sandbox

    def _get_entrypoint(self) -> Optional[list]:
        """根据镜像类型获取 entrypoint"""
        if self.entrypoint:
            return self.entrypoint

        # 根据镜像名称自动选择 entrypoint
        image_lower = self.image.lower()
        if "code-interpreter" in image_lower:
            return ["/opt/opensandbox/code-interpreter.sh"]
        elif "agent-sandbox" in image_lower:
            # agent-sandbox 镜像使用默认 entrypoint
            return None
        elif "playwright" in image_lower:
            # playwright 镜像使用默认 entrypoint
            return None
        elif "desktop" in image_lower:
            # desktop 镜像使用默认 entrypoint
            return None
        elif "chrome" in image_lower:
            return None
        else:
            # 其他镜像使用默认 entrypoint
            return None

    async def initialize(self) -> None:
        """初始化沙箱连接"""
        if self._initialized:
            logger.warning("OpenSandbox 执行器已初始化")
            return

        try:
            logger.info(f"初始化 OpenSandbox 连接: {self.base_url}")

            # 创建连接配置
            config = ConnectionConfig(
                domain=self.base_url,
                api_key=self.api_key,
                request_timeout=timedelta(seconds=self.timeout),
            )

            # 创建沙箱实例
            entrypoint = self._get_entrypoint()
            logger.info(f"使用镜像: {self.image}, entrypoint: {entrypoint}")

            create_kwargs = {
                "connection_config": config,
            }
            if entrypoint:
                create_kwargs["entrypoint"] = entrypoint
            if self.env:
                create_kwargs["env"] = self.env

            self._sandbox = await Sandbox.create(
                self.image,
                **create_kwargs,
            )

            self._sandbox_id = self._sandbox.id
            logger.info(f"沙箱创建成功: {self._sandbox_id}")

            # 获取端点信息（用于日志）
            endpoint = await self._sandbox.get_endpoint(8080)
            logger.info(f"沙箱端点: {endpoint.endpoint}")

            self._initialized = True
            logger.info("✅ OpenSandbox 执行器初始化成功")

        except Exception as e:
            logger.error(f"OpenSandbox 执行器初始化失败: {e}")
            raise RuntimeError(f"OpenSandbox 执行器初始化失败: {e}")

    async def execute(self,
                      command: str,
                      context: ExecutionContext, ) -> ExecutionResult:
        """执行命令

        Args:
            command: 要执行的命令
            context: 执行上下文

        Returns:
            ExecutionResult: 执行结果
        """
        # 获取活动的沙箱实例
        sandbox = self._get_active_sandbox()

        # 如果没有外部沙箱且未初始化，则自动初始化（向后兼容）
        if sandbox is None:
            if not self._initialized:
                await self.initialize()
            sandbox = self._sandbox

        if sandbox is None:
            return ExecutionResult(
                returncode=1,
                error="没有可用的沙箱实例",
            )

        try:
            start_time = time.time()

            # 使用 opensandbox SDK 的原生 API 执行命令
            from opensandbox.models.execd import RunCommandOpts

            opts = RunCommandOpts(
                working_directory=context.work_dir if context.work_dir else None,
            )

            logger.debug(f"执行命令: {command[:200]}...")

            result = await sandbox.commands.run(
                command,
                opts=opts,
            )

            execution_time = time.time() - start_time

            # 调试日志：打印完整的 result 对象
            logger.info(f"[DEBUG] OpenSandbox 执行结果: {result}")

            # 提取 stdout 和 stderr
            # OpenSandbox SDK 返回的 logs.stdout/stderr 是 LogMessage 对象列表
            stdout = ""
            stderr = ""

            if result.logs and result.logs.stdout:
                stdout_parts = []
                for msg in result.logs.stdout:
                    # LogMessage 可能有 text 或 line 属性
                    if hasattr(msg, 'text') and msg.text:
                        stdout_parts.append(msg.text)
                    elif hasattr(msg, 'line') and msg.line:
                        stdout_parts.append(msg.line)
                    elif isinstance(msg, str):
                        stdout_parts.append(msg)
                    else:
                        # 尝试直接转换为字符串
                        stdout_parts.append(str(msg))
                stdout = "\n".join(stdout_parts)

            if result.logs and result.logs.stderr:
                stderr_parts = []
                for msg in result.logs.stderr:
                    if hasattr(msg, 'text') and msg.text:
                        stderr_parts.append(msg.text)
                    elif hasattr(msg, 'line') and msg.line:
                        stderr_parts.append(msg.line)
                    elif isinstance(msg, str):
                        stderr_parts.append(msg)
                    else:
                        stderr_parts.append(str(msg))
                stderr = "\n".join(stderr_parts)

            # 判断是否成功（如果有 error 则失败）
            return_code = 1 if result.error else 0

            # 提取错误信息（兼容不同版本的 SDK）
            error_message = None
            if result.error:
                if hasattr(result.error, 'message'):
                    error_message = result.error.message
                elif hasattr(result.error, 'evalue'):
                    error_message = result.error.evalue
                else:
                    error_message = str(result.error)

            return ExecutionResult(
                stdout=stdout,
                stderr=stderr,
                returncode=return_code,
                execution_time=execution_time,
                error=error_message,
            )

        except Exception as e:
            logger.error(f"命令执行失败: {e}")
            return ExecutionResult(
                returncode=1,
                error=str(e),
            )

    async def read_file(self,
                        path: str,
                        context: ExecutionContext, ) -> str:
        """读取文件

        Args:
            path: 文件路径
            context: 执行上下文

        Returns:
            str: 文件内容
        """
        sandbox = self._get_active_sandbox()
        if sandbox is None:
            if not self._initialized:
                await self.initialize()
            sandbox = self._sandbox

        if sandbox is None:
            raise RuntimeError("没有可用的沙箱实例")

        try:
            content = await sandbox.files.read(path)
            return content

        except Exception as e:
            logger.error(f"读取文件失败: {e}")
            raise RuntimeError(f"读取文件失败: {e}")

    async def read_file_bytes(self, path: str) -> bytes:
        """读取二进制文件

        Args:
            path: 文件路径

        Returns:
            bytes: 文件内容
        """
        sandbox = self._get_active_sandbox()
        if sandbox is None:
            if not self._initialized:
                await self.initialize()
            sandbox = self._sandbox

        if sandbox is None:
            raise RuntimeError("没有可用的沙箱实例")

        try:
            content = await sandbox.files.read_bytes(path)
            return content

        except Exception as e:
            logger.error(f"读取二进制文件失败: {e}")
            raise RuntimeError(f"读取二进制文件失败: {e}")

    async def write_file(
            self,
            path: str,
            content: str,
            context: ExecutionContext,
    ) -> bool:
        """写入文件

        Args:
            path: 文件路径
            content: 文件内容
            context: 执行上下文

        Returns:
            bool: 是否成功
        """
        sandbox = self._get_active_sandbox()
        if sandbox is None:
            if not self._initialized:
                await self.initialize()
            sandbox = self._sandbox

        if sandbox is None:
            raise RuntimeError("没有可用的沙箱实例")

        try:
            await sandbox.files.write(path, content)
            return True

        except Exception as e:
            logger.error(f"写入文件失败: {e}")
            raise RuntimeError(f"写入文件失败: {e}")

    async def cleanup(self) -> None:
        """清理资源"""
        if not self._initialized:
            return

        logger.info("清理 OpenSandbox 资源...")

        try:
            if self._sandbox:
                await self._sandbox.kill()
                logger.info(f"沙箱 {self._sandbox_id} 已终止")
        except Exception as e:
            logger.error(f"清理沙箱失败: {e}")
        finally:
            self._sandbox = None
            self._sandbox_id = None
            self._initialized = False

        logger.info("✅ OpenSandbox 资源清理完成")

    async def health_check(self) -> bool:
        """健康检查

        Returns:
            bool: 是否健康
        """
        if not self._initialized:
            return False

        try:
            # 使用 opensandbox SDK 的健康检查
            is_healthy = await self._sandbox.is_healthy()
            return is_healthy

        except Exception as e:
            logger.error(f"健康检查失败: {e}")
            return False
