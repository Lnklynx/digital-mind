"""
OpenSandbox 执行器实现

使用 agent-sandbox SDK 实现 IExecutor 接口
"""

import time
from typing import Optional

from src._shared.utils.logger import get_logger
from src.sandbox.domain.ports import IExecutor
from src.sandbox.domain.value_objects import ExecutionContext, ExecutionResult

logger = get_logger(__name__)


class OpenSandboxExecutor:
    """OpenSandbox 执行器实现

    使用 agent-sandbox SDK 实现 IExecutor 接口，提供安全的沙箱执行环境
    """

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        image: str = "opensandbox/code-interpreter:v1.0.1",
        timeout: int = 300,
    ):
        """初始化 OpenSandbox 执行器

        Args:
            base_url: OpenSandbox Server 地址（如 localhost:8080）
            api_key: API 密钥（可选）
            image: 沙箱镜像
            timeout: 默认超时时间（秒）
        """
        self.base_url = base_url
        self.api_key = api_key
        self.image = image
        self.timeout = timeout
        self._client = None
        self._sandbox = None
        self._sandbox_id: Optional[str] = None
        self._initialized = False

    async def initialize(self) -> None:
        """初始化沙箱连接"""
        if self._initialized:
            logger.warning("OpenSandbox 执行器已初始化")
            return

        try:
            logger.info(f"初始化 OpenSandbox 连接: {self.base_url}")

            # 检查 SDK 是否可用
            try:
                from opensandbox import Sandbox
                from opensandbox.config import ConnectionConfig
                from datetime import timedelta
            except ImportError as e:
                logger.error(f"OpenSandbox SDK 未安装: {e}")
                logger.error("请从源码安装: https://github.com/alibaba/OpenSandbox")
                raise RuntimeError(
                    "OpenSandbox SDK 未安装。请参考文档从源码安装：\n"
                    "git clone https://github.com/alibaba/OpenSandbox.git\n"
                    "cd OpenSandbox/sdks/python\n"
                    "pip install -e ."
                )

            # 创建连接配置
            config = ConnectionConfig(
                domain=self.base_url,
                api_key=self.api_key,
                request_timeout=timedelta(seconds=self.timeout),
            )

            # 创建沙箱实例
            self._sandbox = await Sandbox.create(
                self.image,
                connection_config=config,
                entrypoint=["/opt/opensandbox/code-interpreter.sh"],
            )

            self._sandbox_id = self._sandbox.sandbox_id
            logger.info(f"沙箱创建成功: {self._sandbox_id}")

            # 获取端点信息
            endpoint = await self._sandbox.get_endpoint(8080)
            logger.info(f"沙箱端点: {endpoint.endpoint}")

            # 创建 AIO 客户端
            try:
                from agent_sandbox import Sandbox as AioSandboxClient

                self._client = AioSandboxClient(
                    base_url=f"http://{endpoint.endpoint}",
                    api_key=self.api_key,
                )
                logger.info("AIO 客户端创建成功")
            except ImportError:
                logger.warning("agent-sandbox 未安装，将使用基础 SDK")
                self._client = None

            self._initialized = True
            logger.info("✅ OpenSandbox 执行器初始化成功")

        except Exception as e:
            logger.error(f"OpenSandbox 执行器初始化失败: {e}")
            raise RuntimeError(f"OpenSandbox 执行器初始化失败: {e}")

    async def execute(
        self,
        command: str,
        context: ExecutionContext,
    ) -> ExecutionResult:
        """执行命令

        Args:
            command: 要执行的命令
            context: 执行上下文

        Returns:
            ExecutionResult: 执行结果
        """
        if not self._initialized:
            await self.initialize()

        try:
            start_time = time.time()

            if self._client:
                # 使用 AIO 客户端执行
                result = self._client.shell.exec_command(
                    command=command,
                    timeout=context.timeout,
                    work_dir=context.work_dir,
                )

                execution_time = time.time() - start_time

                return ExecutionResult(
                    stdout=result.stdout or "",
                    stderr=result.stderr or "",
                    returncode=result.exit_code,
                    execution_time=execution_time,
                )
            else:
                # 使用基础 SDK 执行（通过 execd）
                # 这里需要实现基础 SDK 的命令执行逻辑
                logger.warning("使用基础 SDK 执行命令（功能受限）")
                return ExecutionResult(
                    returncode=1,
                    error="agent-sandbox 未安装，无法执行命令",
                )

        except Exception as e:
            logger.error(f"命令执行失败: {e}")
            return ExecutionResult(
                returncode=1,
                error=str(e),
            )

    async def read_file(
        self,
        path: str,
        context: ExecutionContext,
    ) -> str:
        """读取文件

        Args:
            path: 文件路径
            context: 执行上下文

        Returns:
            str: 文件内容
        """
        if not self._initialized:
            await self.initialize()

        try:
            if self._client:
                content = self._client.file.read_file(file=path)
                return content
            else:
                raise RuntimeError("agent-sandbox 未安装，无法读取文件")

        except Exception as e:
            logger.error(f"读取文件失败: {e}")
            raise RuntimeError(f"读取文件失败: {e}")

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
        if not self._initialized:
            await self.initialize()

        try:
            if self._client:
                self._client.file.write_file(file=path, content=content)
                return True
            else:
                raise RuntimeError("agent-sandbox 未安装，无法写入文件")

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
            self._client = None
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
            if self._client:
                # 执行简单命令测试
                result = self._client.shell.exec_command(
                    command="echo 'health'",
                    timeout=5,
                )
                return result.exit_code == 0
            else:
                # 检查沙箱是否存在
                return self._sandbox is not None

        except Exception as e:
            logger.error(f"健康检查失败: {e}")
            return False

