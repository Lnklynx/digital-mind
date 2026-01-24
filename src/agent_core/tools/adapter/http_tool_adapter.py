import httpx

from src.agent_core.tools.infrastructure.models import AgentTool
from src.agent_core.tools.base import AbstractToolAdapter, ToolExecutionRequest, ToolExecutionResponse
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)



class HttpToolAdapter(AbstractToolAdapter):
    """
    HTTP API 工具适配器：根据配置调用外部 API。
    """

    def __init__(self):
        self.http_client = httpx.AsyncClient(timeout=15.0)
        logger.info("HttpToolAdapter 初始化完成。")

    async def execute(
            self,
            tool_config: AgentTool,
            request: ToolExecutionRequest,
    ) -> ToolExecutionResponse:
        api_config = tool_config.config
        method = api_config.get("method", "GET").upper()
        url_template = api_config.get("url")

        if not url_template:
            return ToolExecutionResponse(
                status="error",
                content="",
                error_message=f"API 工具 '{tool_config.name}' 的配置缺少 'url'。",
            )

        headers = api_config.get("headers", {})
        params = {}
        json_body = {}
        url = url_template

        # 参数映射
        param_mapping = api_config.get("param_mapping", {})
        for arg_name, arg_value in request.arguments.items():
            if arg_name in param_mapping:
                mapping_info = param_mapping[arg_name]
                location = mapping_info.get("location", "query")
                target_name = mapping_info.get("name", arg_name)

                if location == "query":
                    params[target_name] = arg_value
                elif location == "header":
                    headers[target_name] = str(arg_value)
                elif location == "body":
                    json_body[target_name] = arg_value
                elif location == "path":
                    url = url.replace(f"{{{target_name}}}", str(arg_value))

        # TODO: 处理认证

        try:
            logger.info(f"API 工具 '{tool_config.name}' 请求 | method: {method}, url: {url}, params: {params}")
            response = await self.http_client.request(
                method, url, headers=headers, params=params, json=json_body if json_body else None
            )
            response.raise_for_status()

            # TODO: 实现基于 response_selector 的结果修剪
            content = response.text
            return ToolExecutionResponse(status="success", content=content)

        except httpx.ConnectError as e:
            error_msg = f"无法连接到 API 服务器 '{url}'。请检查网络连接或 URL 是否正确。"
            logger.warning(f"工具 '{tool_config.name}' 连接失败: {error_msg} | 原始错误: {str(e)}")
            return ToolExecutionResponse(status="error", content="", error_message=error_msg)
        except httpx.TimeoutException as e:
            error_msg = f"API 请求超时: {url}"
            logger.warning(f"工具 '{tool_config.name}' 请求超时: {error_msg}")
            return ToolExecutionResponse(status="error", content="", error_message=error_msg)
        except httpx.HTTPStatusError as e:
            error_msg = f"API 调用失败，状态码: {e.response.status_code}, 响应: {e.response.text}"
            logger.warning(f"工具 '{tool_config.name}' 调用失败: {error_msg}")
            return ToolExecutionResponse(status="error", content="", error_message=error_msg)
        except Exception as e:
            error_msg = f"API 工具执行时发生意外错误: {str(e)}"
            logger.error(f"API 工具 '{tool_config.name}' 执行时发生意外错误: {e}", exc_info=True)
            return ToolExecutionResponse(status="error", content="", error_message=error_msg)

