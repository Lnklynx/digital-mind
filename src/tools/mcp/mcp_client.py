"""
MCP 客户端：使用官方 MCP Python SDK 实现
支持 streamable_http / sse / http 三种传输方式
"""
from contextlib import asynccontextmanager
from typing import Dict, Any, Optional, List
import traceback

from mcp import ClientSession
from exceptiongroup import ExceptionGroup, BaseExceptionGroup
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

# MCP 传输方式（按照标准协议约定）
SUPPORTED_TRANSPORT_TYPES = ("streamable_http", "sse", "http")


class McpClient:
    """
    MCP 客户端，使用官方 MCP Python SDK
    支持 streamable_http / sse / http 传输方式
    """

    def __init__(self, server_url: str, transport_type: str = "streamable_http"):
        if transport_type not in SUPPORTED_TRANSPORT_TYPES:
            raise ValueError(
                f"不支持的 MCP 传输类型: {transport_type}。仅支持 {', '.join(SUPPORTED_TRANSPORT_TYPES)}"
            )

        self.server_url = server_url
        self.transport_type = transport_type
        logger.debug(
            f"初始化 MCP 客户端 | URL: {server_url}, transport_type: {transport_type}"
        )

    def _resolve_transport_client(self):
        """
        根据 transport_type 选择对应的客户端上下文管理器。
        为避免在不支持的环境下崩溃，按需导入并在缺失时提示升级依赖。
        """
        try:
            if self.transport_type == "sse":
                from mcp.client.sse import sse_client

                return sse_client, "sse_read_timeout"
            if self.transport_type == "streamable_http":
                try:
                    from mcp.client.streamable_http import streamablehttp_client
                except ImportError:
                    from mcp.client.streamable_http import streamable_http_client as streamablehttp_client

                return streamablehttp_client, None
            if self.transport_type == "http":
                from mcp.client.http import http_client

                return http_client, None
        except ImportError as e:
            raise ImportError("缺少 MCP 传输依赖，请确认已安装支持 streamable_http/sse/http 的 mcp>=1.6.0") from e

        raise ValueError(
            f"未知的 MCP 传输类型: {self.transport_type}. "
            f"支持类型: {', '.join(SUPPORTED_TRANSPORT_TYPES)}"
        )

    @asynccontextmanager
    async def _session(self, read_timeout: Optional[float] = None):
        """
        创建 MCP ClientSession，内部根据传输类型选择正确的客户端。
        read_timeout 仅在底层客户端支持时传递（例如 SSE）。"""
        client_factory, timeout_kw = self._resolve_transport_client()
        kwargs = {}
        if timeout_kw and read_timeout is not None:
            kwargs[timeout_kw] = read_timeout

        try:
            async with client_factory(url=self.server_url, **kwargs) as streams:
                if not isinstance(streams, (list, tuple)):
                    raise ValueError("传输客户端返回值类型不支持")
                if len(streams) == 2:
                    read, write = streams
                elif len(streams) == 3:
                    read, write, _ = streams
                else:
                    raise ValueError(f"不支持的返回值数量: {len(streams)}")

                try:
                    async with ClientSession(read, write) as session:
                        yield session
                except (ExceptionGroup, BaseExceptionGroup) as e:
                    # 捕获并重新抛出，让外层处理
                    logger.warning(f"ClientSession 退出时捕获到 ExceptionGroup: {self._extract_exception_detail(e)}")
                    raise
        except (ExceptionGroup, BaseExceptionGroup):
            # 直接重新抛出，让调用方处理
            raise
        except Exception as e:
            logger.error(f"MCP session 创建失败: {str(e)}")
            raise

    def _extract_exception_detail(self, e: Exception) -> str:
        """从 ExceptionGroup 中提取详细的异常信息"""
        if isinstance(e, (ExceptionGroup, BaseExceptionGroup)):
            if hasattr(e, 'exceptions') and e.exceptions:
                details = []
                for i, exc in enumerate(e.exceptions):
                    exc_type = type(exc).__name__
                    exc_msg = str(exc)
                    detail = f"异常 {i + 1}: {exc_type}: {exc_msg}"

                    # 添加完整的traceback
                    if hasattr(exc, '__traceback__') and exc.__traceback__:
                        tb_lines = traceback.format_exception(type(exc), exc, exc.__traceback__)
                        tb_str = "".join(tb_lines)
                        detail += f"\n{tb_str}"

                    details.append(detail)

                result = "\n".join(details)
                # 同时记录原始ExceptionGroup信息
                logger.debug(f"ExceptionGroup详情: message={e.message if hasattr(e, 'message') else 'N/A'}, count={len(e.exceptions)}")
                return result
        return str(e)

    async def initialize(self) -> Dict[str, Any]:
        """
        初始化 MCP 连接
        
        Returns:
            初始化结果，包含服务器能力和配置
        """
        try:
            async with self._session() as session:
                await session.initialize()
                logger.info(f"MCP 连接初始化成功")
                return {}
        except (ExceptionGroup, BaseExceptionGroup) as e:
            # 处理 ExceptionGroup（可能来自 anyio TaskGroup）
            error_detail = self._extract_exception_detail(e)
            error_msg = f"MCP 初始化失败: {error_detail}"
            logger.error(f"{error_msg}\n完整错误堆栈: {traceback.format_exc()}")
            raise Exception(error_msg)
        except Exception as e:
            error_msg = f"MCP 初始化失败: {str(e)}"
            logger.error(f"{error_msg}\n详细错误: {traceback.format_exc()}")
            raise Exception(error_msg)

    async def list_tools(self) -> List[Dict[str, Any]]:
        """
        列出 MCP 服务器提供的所有工具
        
        Returns:
            工具列表
        """
        try:
            async with self._session(read_timeout=30.0) as session:
                await session.initialize()
                result = await session.list_tools()

                # 将工具对象转换为字典
                tools = []
                if result.tools:
                    for tool in result.tools:
                        # 尝试多种方式转换为字典
                        if hasattr(tool, 'model_dump'):
                            tool_dict = tool.model_dump()
                        elif hasattr(tool, 'dict'):
                            tool_dict = tool.dict()
                        elif hasattr(tool, '__dict__'):
                            tool_dict = tool.__dict__
                        else:
                            tool_dict = {"name": str(tool), "description": ""}
                        tools.append(tool_dict)

                logger.info(f"发现 {len(tools)} 个 MCP 工具")
                return tools
        except (ExceptionGroup, BaseExceptionGroup) as e:
            # 处理 ExceptionGroup（可能来自 anyio TaskGroup）
            error_detail = self._extract_exception_detail(e)
            error_msg = f"获取 MCP 工具列表失败: {error_detail}"
            logger.error(f"{error_msg}\n完整错误堆栈: {traceback.format_exc()}")
            raise Exception(error_msg)
        except Exception as e:
            error_msg = f"获取 MCP 工具列表失败: {str(e)}"
            logger.error(f"{error_msg}\n详细错误: {traceback.format_exc()}")
            raise Exception(error_msg)

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """
        调用 MCP 工具
        
        Args:
            tool_name: 工具名称
            arguments: 工具参数
        
        Returns:
            工具执行结果
        """
        try:
            # 使用较长的超时时间，因为工具执行可能需要较长时间
            async with self._session(read_timeout=300.0) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=arguments or {})

                # 提取结果内容
                if hasattr(result, 'content'):
                    return result.content
                elif hasattr(result, 'text'):
                    return result.text
                else:
                    # 尝试转换为字典
                    if hasattr(result, 'model_dump'):
                        return result.model_dump()
                    elif hasattr(result, 'dict'):
                        return result.dict()
                    else:
                        return str(result)
        except (ExceptionGroup, BaseExceptionGroup) as e:
            # 处理 ExceptionGroup（可能来自 anyio TaskGroup）
            error_detail = self._extract_exception_detail(e)
            error_msg = f"调用 MCP 工具 '{tool_name}' 失败: {error_detail}"
            logger.error(f"{error_msg}\n完整错误堆栈: {traceback.format_exc()}")
            raise Exception(error_msg)
        except Exception as e:
            error_msg = f"调用 MCP 工具 '{tool_name}' 失败: {str(e)}"
            logger.error(f"{error_msg}\n详细错误: {traceback.format_exc()}")
            raise Exception(error_msg)

    async def close(self):
        """关闭客户端连接（官方 SDK 使用上下文管理器，此方法保留用于兼容性）"""
        logger.debug("MCP SSE 客户端已关闭（使用上下文管理器自动管理）")
