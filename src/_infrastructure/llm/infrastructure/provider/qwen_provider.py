"""Qwen/DashScope LLM Provider"""
from typing import AsyncIterator
import json
import uuid
import httpx

from src._shared.domain import TokenUsage

from src._infrastructure.llm.domain.base import BaseLLM, LLMResponse
from src._infrastructure.llm.domain.requests import LLMRequest
from src._shared.domain import ChatMessage, ToolCall, TextContent
from src._infrastructure.llm.infrastructure.converters.qwen_converter import QwenConverter
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class QwenLLM(BaseLLM):
    """阿里云千问模型适配（通过 DashScope API）"""

    def __init__(
            self,
            api_key: str,
            model: str = "qwen3.5-plus",
            use_http: bool = False,
            base_url: str | None = None,
            cache_config: dict | None = None,
            enable_thinking: bool = False,
    ):
        self.api_key = api_key
        self.model = model
        self.use_http = use_http
        self.enable_thinking = enable_thinking
        self._converter = QwenConverter()

        # 解析缓存配置
        self.cache_config = self._parse_cache_config(cache_config or {})

        if use_http:
            self.client = httpx.AsyncClient(timeout=300.0)
            # 使用自定义 base_url 或默认 DashScope URL
            self.api_url = base_url or "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation"
        else:
            # SDK 模式暂不支持自定义 base_url（DashScope SDK 限制）
            try:
                import dashscope
                dashscope.api_key = api_key
            except ImportError:
                raise ImportError("dashscope not installed. Install with: pip install dashscope")

    async def _chat(self, request: LLMRequest) -> LLMResponse:
        """异步调用千问 API"""
        if self.use_http:
            return await self._chat_via_http(request)
        else:
            return await self._chat_via_sdk(request)

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """流式调用千问 API"""
        if self.use_http:
            async for chunk in self._stream_via_http(request):
                yield chunk
        else:
            async for chunk in self._stream_via_sdk(request):
                yield chunk

    async def _stream_via_sdk(self, request: LLMRequest) -> AsyncIterator[str]:
        """通过DashScope SDK异步流式访问"""
        from dashscope import AioGeneration

        # 自动应用缓存策略（对业务层透明）
        formatted_messages = self._prepare_messages_with_cache(request.messages)

        kwargs = {
            "model": self.model,
            "messages": formatted_messages,
            "temperature": request.temperature,
            "stream": True,
            "incremental_output": True,  # 增量输出
            "enable_thinking": self.enable_thinking,  # 深度思考支持
        }

        if request.tools:
            kwargs["tools"] = request.tools
        if request.max_tokens:
            kwargs["max_tokens"] = request.max_tokens
        if request.top_p:
            kwargs["top_p"] = request.top_p

        kwargs.update(request.extra_params)

        responses = await AioGeneration.call(**kwargs)

        reasoning_header_shown = False
        answer_header_shown = False

        async for response in responses:
            if response.status_code == 200:
                message = response.output.choices[0].message

                # 处理思考内容
                reasoning_content = message.get("reasoning_content", "")
                if reasoning_content:
                    if not reasoning_header_shown:
                        yield "\n" + "=" * 20 + "思考过程" + "=" * 20 + "\n"
                        reasoning_header_shown = True
                    yield reasoning_content

                # 处理回复内容
                content = message.get("content", "")
                if content:
                    if not answer_header_shown:
                        yield "\n" + "=" * 20 + "完整回复" + "=" * 20 + "\n"
                        answer_header_shown = True
                    yield content
            else:
                raise RuntimeError(f"Qwen streaming error: {response.message}")

    async def _stream_via_http(self, request: LLMRequest) -> AsyncIterator[str]:
        """通过HTTP异步流式访问 (SSE)"""
        # 自动应用缓存策略（对业务层透明）
        formatted_messages = self._prepare_messages_with_cache(request.messages)

        payload = {
            "model": self.model,
            "input": {
                "messages": formatted_messages
            },
            "parameters": {
                "temperature": request.temperature,
                "enable_thinking": self.enable_thinking,  # 深度思考支持
            }
        }

        if request.tools:
            payload["parameters"]["tools"] = request.tools
        if request.tool_choice:
            payload["parameters"]["tool_choice"] = request.tool_choice
        if request.max_tokens:
            payload["parameters"]["max_tokens"] = request.max_tokens
        if request.top_p:
            payload["parameters"]["top_p"] = request.top_p

        for key, value in request.extra_params.items():
            if key not in ["tools", "tool_choice", "max_tokens", "top_p", "temperature", "enable_thinking"]:
                payload["parameters"][key] = value

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        reasoning_header_shown = False
        answer_header_shown = False

        try:
            async with self.client.stream("POST", self.api_url, json=payload, headers=headers) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue

                    try:
                        chunk_data = json.loads(line[6:])
                        if chunk_data.get("event") == "[DONE]":
                            break

                        output = chunk_data.get("output", {})
                        if "choices" in output and output["choices"]:
                            message = output["choices"][0].get("message", {})

                            # 处理思考内容
                            reasoning_content = message.get("reasoning_content", "")
                            if reasoning_content:
                                if not reasoning_header_shown:
                                    yield "\n" + "=" * 20 + "思考过程" + "=" * 20 + "\n"
                                    reasoning_header_shown = True
                                yield reasoning_content

                            # 处理回复内容
                            content = message.get("content", "")
                            if content:
                                if not answer_header_shown:
                                    yield "\n" + "=" * 20 + "完整回复" + "=" * 20 + "\n"
                                    answer_header_shown = True
                                yield content
                    except (json.JSONDecodeError, KeyError):
                        continue
        except httpx.HTTPStatusError as e:
            try:
                error_data = e.response.json()
                error_msg = error_data.get("message", str(e))
            except:
                error_msg = str(e)
            raise RuntimeError(f"Qwen API error: {error_msg}")

    async def _chat_via_http(self, request: LLMRequest) -> LLMResponse:
        """通过HTTP直接访问DashScope API"""
        # 自动应用缓存策略（对业务层透明）
        formatted_messages = self._prepare_messages_with_cache(request.messages)

        payload = {
            "model": self.model,
            "input": {
                "messages": formatted_messages
            },
            "parameters": {
                "temperature": request.temperature,
                "enable_thinking": self.enable_thinking,  # 深度思考支持
            }
        }

        if request.tools:
            payload["parameters"]["tools"] = request.tools
        if request.tool_choice:
            payload["parameters"]["tool_choice"] = request.tool_choice
        if request.max_tokens:
            payload["parameters"]["max_tokens"] = request.max_tokens
        if request.top_p:
            payload["parameters"]["top_p"] = request.top_p

        for key, value in request.extra_params.items():
            if key not in ["tools", "tool_choice", "max_tokens", "top_p", "temperature", "enable_thinking"]:
                payload["parameters"][key] = value

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        try:
            logger.info(f"[Qwen HTTP] 请求参数 | payload={json.dumps(payload, ensure_ascii=False)}")
            response = await self.client.post(self.api_url, json=payload, headers=headers)
            response.raise_for_status()
            result = response.json()
            logger.info(f"[Qwen HTTP] 响应内容 | result={json.dumps(result, ensure_ascii=False)}")

            output = result.get("output", {})
            tool_calls = []

            reasoning_content = ""
            if "choices" in output and output["choices"]:
                message = output["choices"][0].get("message", {})
                content = message.get("content", "")
                # ToDo 多模态模型返回content为数组
                if self.model == 'qwen3.5-plus' and content:
                    content = content[0].get("text", "")
                reasoning_content = message.get("reasoning_content", "") or None  # 获取思考内容，转换为 None 如果为空

                if "tool_calls" in message:
                    for tc in message["tool_calls"]:
                        try:
                            function = tc.get("function", {})
                            arguments = function.get("arguments", {})
                            if isinstance(arguments, str):
                                arguments = json.loads(arguments)
                            tool_calls.append(ToolCall(
                                id=tc.get("id", ""),
                                name=function.get("name", ""),
                                arguments=arguments
                            ))
                        except Exception:
                            continue
            elif "text" in output:
                content = output["text"]
            else:
                raise RuntimeError(f"Qwen API error: Invalid response format: {result}")

            usage = None
            if "usage" in result:
                u = result["usage"]
                # 解析缓存信息（在 prompt_tokens_details 中）
                cached = 0
                cache_creation = 0
                if "prompt_tokens_details" in u:
                    details = u["prompt_tokens_details"]
                    cached = details.get("cached_tokens", 0)
                    cache_creation = details.get("cache_creation_input_tokens", 0)

                usage = TokenUsage(
                    prompt_tokens=u.get("input_tokens", 0),
                    completion_tokens=u.get("output_tokens", 0),
                    total_tokens=u.get("total_tokens", 0),
                    cached_tokens=cached,
                    cache_creation_tokens=cache_creation
                )

            return LLMResponse(
                content=content,
                reasoning_content=reasoning_content if self.enable_thinking else None,
                tool_calls=tool_calls,
                usage=usage
            )
        except httpx.HTTPStatusError as e:
            try:
                error_data = e.response.json()
                error_msg = error_data.get("message", str(e))
            except:
                error_msg = str(e)
            raise RuntimeError(f"Qwen API error: {error_msg}")
        except Exception as e:
            raise RuntimeError(f"Qwen API error: {str(e)}")

    async def _chat_via_sdk(self, request: LLMRequest) -> LLMResponse:
        """通过DashScope SDK访问API"""
        from dashscope import AioGeneration

        # 自动应用缓存策略（对业务层透明）
        formatted_messages = self._prepare_messages_with_cache(request.messages)

        kwargs = {
            "model": self.model,
            "messages": formatted_messages,
            "temperature": request.temperature,
            "stream": False,
            "enable_thinking": self.enable_thinking,  # 深度思考支持
        }

        if request.tools:
            kwargs["tools"] = request.tools
        if request.tool_choice:
            kwargs["tool_choice"] = request.tool_choice
        if request.max_tokens:
            kwargs["max_tokens"] = request.max_tokens
        if request.top_p:
            kwargs["top_p"] = request.top_p

        kwargs.update(request.extra_params)

        logger.info(f"[Qwen API] 调用开始 | model={self.model}, messages_count={len(formatted_messages)}, enable_thinking={self.enable_thinking}")
        response = await AioGeneration.call(**kwargs)
        logger.info(f"[Qwen API] 调用完成 | model={self.model}, status={response.status_code}")

        logger.info(f"[Qwen] SDK响应 | status: {response.status_code}, message: {getattr(response, 'message', 'N/A')}")

        if response.status_code == 200:
            message = response.output.choices[0].message
            content = message.get("content", "")
            reasoning_content = message.get("reasoning_content", "") or None  # 获取思考内容，转换为 None 如果为空

            tool_calls = []

            # 记录原始响应，用于调试
            logger.info(f"[Qwen] 原始响应 | content: {content[:200] if content else 'None'}, "
                        f"has_tool_calls: {'tool_calls' in message}, "
                        f"tool_calls: {message.get('tool_calls', [])}")

            if "tool_calls" in message:
                for tc in message["tool_calls"]:
                    try:
                        function = tc.get("function", {})
                        arguments = function.get("arguments", {})
                        if isinstance(arguments, str):
                            arguments = json.loads(arguments)
                        tool_calls.append(ToolCall(
                            id=tc.get("id", ""),
                            name=function.get("name", ""),
                            arguments=arguments
                        ))
                    except Exception:
                        continue
            elif content:
                try:
                    content_json = json.loads(content.strip())
                    if isinstance(content_json, dict) and "name" in content_json and "arguments" in content_json:
                        tool_calls.append(ToolCall(
                            id=f"call_{uuid.uuid4().hex[:8]}",
                            name=content_json.get("name", ""),
                            arguments=content_json.get("arguments", {})
                        ))
                        content = ""
                except (json.JSONDecodeError, TypeError, AttributeError):
                    pass

            # 解析 usage (SDK)
            usage = None
            if hasattr(response, "usage") and response.usage:
                u = response.usage
                # 解析缓存信息（在 prompt_tokens_details 中）
                cached = 0
                cache_creation = 0
                if hasattr(u, "prompt_tokens_details") and u.prompt_tokens_details:
                    details = u.prompt_tokens_details
                    cached = getattr(details, "cached_tokens", 0) or 0
                    cache_creation = getattr(details, "cache_creation_input_tokens", 0) or 0

                usage = TokenUsage(
                    prompt_tokens=getattr(u, "input_tokens", 0),
                    completion_tokens=getattr(u, "output_tokens", 0),
                    total_tokens=getattr(u, "total_tokens", 0),
                    cached_tokens=cached,
                    cache_creation_tokens=cache_creation
                )

            return LLMResponse(
                content=content,
                reasoning_content=reasoning_content if self.enable_thinking else None,
                tool_calls=tool_calls,
                usage=usage
            )
        else:
            logger.error(f"[Qwen] API错误 | status: {response.status_code}, message: {response.message}, "
                         f"request_id: {getattr(response, 'request_id', 'N/A')}")
            raise RuntimeError(f"Qwen API error: {response.message}")

    def _parse_cache_config(self, config: dict) -> dict:
        """解析缓存配置，设置默认值

        Args:
            config: 缓存配置字典

        Returns:
            解析后的配置字典
        """
        return {
            "enabled": config.get("enabled", False),
        }

    def _prepare_messages_with_cache(self, messages: list[ChatMessage]) -> list[dict]:
        """准备消息并自动添加缓存标记

        这是缓存逻辑的核心方法，对业务层完全透明

        Args:
            messages: 原始消息列表

        Returns:
            转换后的 DashScope 格式消息列表
        """
        if not self.cache_config["enabled"]:
            # 缓存未启用，直接转换
            return self._converter.to_external(messages)

        # 应用自动缓存策略
        messages_with_cache = self._apply_auto_cache_strategy(messages)

        # 转换为 DashScope 格式
        result = self._converter.to_external(messages_with_cache)

        logger.info(f"[QwenCache] 转换完成 | 输入消息数: {len(messages_with_cache)}, 输出消息数: {len(result)}")
        logger.info(f"[QwenCache] 转换结果 | result={result}")

        return result

    def _apply_auto_cache_strategy(self, messages: list[ChatMessage]) -> list[ChatMessage]:
        """自动应用缓存策略

        优化策略：
        1. 识别系统消息的多内容块结构，为每个内容块添加缓存标记
           - Layer 1 (静态提示词): 长期缓存
           - Layer 2 (任务上下文): 短期缓存
        2. 标记最后一条消息（无论类型），以最大化缓存命中效果

        缓存机制：Qwen 支持最多20个缓存点，基于前缀匹配

        Args:
            messages: 原始消息列表

        Returns:
            添加缓存标记后的消息列表
        """
        if not messages:
            return messages

        result = []

        # 遍历消息
        for idx, msg in enumerate(messages):
            is_last = (idx == len(messages) - 1)

            # 处理系统消息的多内容块结构
            if msg.role == "system" and isinstance(msg.content, list):
                # 为每个内容块添加缓存标记
                new_content_blocks = []
                for block in msg.content:
                    if isinstance(block, TextContent):
                        new_content_blocks.append(TextContent(
                            text=block.text,
                            cache_control={"type": "ephemeral"}
                        ))
                    else:
                        new_content_blocks.append(block)

                new_msg = ChatMessage(
                    role=msg.role,
                    content=new_content_blocks,
                    tool_calls=msg.tool_calls,
                    tool_call_id=msg.tool_call_id,
                    db_id=msg.db_id,
                    cache_control=msg.cache_control,
                    metadata=msg.metadata.copy() if msg.metadata else {},
                    content_type=msg.content_type
                )
                result.append(new_msg)
                logger.info(f"[QwenCache] 标记系统消息的多内容块 | idx={idx}, blocks={len(new_content_blocks)}")

            # 如果消息已经有缓存标记，保留它
            elif msg.cache_control:
                result.append(msg)
                logger.info(f"[QwenCache] 保留已有缓存标记 | idx={idx}, role={msg.role}")

            # 如果是最后一条消息，且还没有缓存标记，添加标记
            elif is_last:
                new_msg = ChatMessage(
                    role=msg.role,
                    content=msg.content,
                    tool_calls=msg.tool_calls,
                    tool_call_id=msg.tool_call_id,
                    db_id=msg.db_id,
                    cache_control={"type": "ephemeral"},
                    metadata=msg.metadata.copy() if msg.metadata else {},
                    content_type=msg.content_type
                )
                result.append(new_msg)
                logger.info(f"[QwenCache] 标记最后一条消息 | idx={idx}, role={msg.role}")

            else:
                result.append(msg)

        # 统计缓存点数（包括内容块级别的缓存）
        cache_points = 0
        for m in result:
            if m.cache_control:
                cache_points += 1
            if isinstance(m.content, list):
                cache_points += sum(1 for block in m.content if hasattr(block, 'cache_control') and block.cache_control)

        logger.info(f"[QwenCache] 缓存策略应用完成 | 消息总数: {len(messages)}, 缓存点数: {cache_points}")
        return result
