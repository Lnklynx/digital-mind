"""Google Gemini LLM Provider"""
from typing import AsyncIterator
import json
import httpx
import uuid

from src._shared.domain import TokenUsage, ToolCall
from src._infrastructure.llm.domain.base import BaseLLM, LLMResponse
from src._infrastructure.llm.domain.requests import LLMRequest
from src._infrastructure.llm.infrastructure.converters.gemini_converter import GeminiConverter
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class GeminiLLM(BaseLLM):
    """Google Gemini 模型适配

    支持两种模式：
    1. SDK 模式（use_http=False）：使用官方 google-generativeai SDK
    2. HTTP 模式（use_http=True）：直接使用 HTTP API，支持自定义 base_url
    """

    def __init__(
            self,
            api_key: str,
            model: str = "gemini-2.0-flash-exp",
            use_http: bool = False,
            base_url: str | None = None,
            cache_config: dict | None = None
    ):
        self.api_key = api_key
        self.model_name = model
        self.use_http = use_http
        self._converter = GeminiConverter()
        self.cache_config = cache_config or {}

        if use_http:
            # HTTP 模式：使用 httpx 直接调用 REST API
            self.client = httpx.AsyncClient(timeout=300.0)
            # 使用自定义 base_url 或默认 Google API URL
            self.base_url = base_url or "https://generativelanguage.googleapis.com"
            logger.info(f"[Gemini] 使用 HTTP 模式 | base_url={self.base_url}")
        else:
            # SDK 模式：使用官方 SDK
            try:
                import google.generativeai as genai
                genai.configure(api_key=api_key)
                self.genai = genai
                logger.info(f"[Gemini] 使用 SDK 模式")
            except ImportError:
                raise ImportError("google-generativeai not installed. Install with: pip install google-generativeai")

    async def _chat(self, request: LLMRequest) -> LLMResponse:
        """异步调用 Gemini API"""
        if self.use_http:
            return await self._chat_via_http(request)
        else:
            return await self._chat_via_sdk(request)

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """流式调用 Gemini API"""
        if self.use_http:
            async for chunk in self._stream_via_http(request):
                yield chunk
        else:
            async for chunk in self._stream_via_sdk(request):
                yield chunk

    async def _chat_via_sdk(self, request: LLMRequest) -> LLMResponse:
        """通过 SDK 调用 Gemini API"""
        system_instruction, contents = self._converter.to_external(request.messages)

        generation_config = {
            "temperature": request.temperature,
        }
        if request.max_tokens:
            generation_config["max_output_tokens"] = request.max_tokens
        if request.top_p:
            generation_config["top_p"] = request.top_p

        model_kwargs = {}
        if system_instruction:
            model_kwargs["system_instruction"] = system_instruction

        tools = None
        if request.tools:
            tools = [self._converter.convert_tools(request.tools)]

        model = self.genai.GenerativeModel(
            model_name=self.model_name,
            **model_kwargs
        )

        logger.info(f"[Gemini SDK] 调用 | model={self.model_name}")

        response = await model.generate_content_async(
            contents,
            generation_config=generation_config,
            tools=tools,
        )

        content, tool_calls, gemini_metadata = self._converter.from_external(response)

        usage = None
        if hasattr(response, 'usage_metadata') and response.usage_metadata:
            metadata = response.usage_metadata
            usage = TokenUsage(
                prompt_tokens=getattr(metadata, 'prompt_token_count', 0),
                completion_tokens=getattr(metadata, 'candidates_token_count', 0),
                total_tokens=getattr(metadata, 'total_token_count', 0),
                cached_tokens=getattr(metadata, 'cached_content_token_count', 0),
                cache_creation_tokens=0
            )

        return LLMResponse(content=content, tool_calls=tool_calls, usage=usage, metadata=gemini_metadata)

    async def _stream_via_sdk(self, request: LLMRequest) -> AsyncIterator[str]:
        """通过 SDK 流式调用 Gemini API"""
        system_instruction, contents = self._converter.to_external(request.messages)

        generation_config = {
            "temperature": request.temperature,
        }
        if request.max_tokens:
            generation_config["max_output_tokens"] = request.max_tokens
        if request.top_p:
            generation_config["top_p"] = request.top_p

        model_kwargs = {}
        if system_instruction:
            model_kwargs["system_instruction"] = system_instruction

        tools = None
        if request.tools:
            tools = [self._converter.convert_tools(request.tools)]

        model = self.genai.GenerativeModel(
            model_name=self.model_name,
            **model_kwargs
        )

        logger.info(f"[Gemini SDK] 流式调用 | model={self.model_name}")

        response = await model.generate_content_async(
            contents,
            generation_config=generation_config,
            tools=tools,
            stream=True
        )

        async for chunk in response:
            if chunk.text:
                yield chunk.text

    async def _chat_via_http(self, request: LLMRequest) -> LLMResponse:
        """通过 HTTP 直接调用 Gemini REST API"""
        system_instruction, contents = self._converter.to_external(request.messages)

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
            }
        }

        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        if request.max_tokens:
            payload["generationConfig"]["maxOutputTokens"] = request.max_tokens
        if request.top_p:
            payload["generationConfig"]["topP"] = request.top_p

        if request.tools:
            payload["tools"] = [self._converter.convert_tools(request.tools)]

        url = f"{self.base_url}/v1beta/models/{self.model_name}:generateContent?key={self.api_key}"

        logger.info(f"[Gemini HTTP] 调用 | model={self.model_name}")

        response = await self.client.post(url, json=payload)
        response.raise_for_status()
        result = response.json()

        # 解析响应
        content_parts = []
        tool_calls = []
        gemini_metadata = {}
        tool_signatures = {}
        text_signature = None

        if "candidates" in result and result["candidates"]:
            candidate = result["candidates"][0]
            if "content" in candidate and "parts" in candidate["content"]:
                for part in candidate["content"]["parts"]:
                    signature = part.get("thoughtSignature")

                    if "text" in part:
                        content_parts.append(part["text"])
                        if signature:
                            text_signature = signature

                    if "functionCall" in part:
                        fc = part["functionCall"]
                        # 生成唯一 ID：使用 name + UUID 后缀
                        tool_id = f"{fc.get('name', 'unknown')}_{uuid.uuid4().hex[:8]}"
                        tool_call = ToolCall(
                            id=tool_id,
                            name=fc.get("name", ""),
                            arguments=fc.get("args", {})
                        )
                        tool_calls.append(tool_call)
                        if signature:
                            tool_signatures[tool_id] = signature

        content = "".join(content_parts)

        if tool_signatures:
            gemini_metadata["gemini_tool_signatures"] = tool_signatures
        if text_signature:
            gemini_metadata["gemini_text_signature"] = text_signature

        # 解析 usage
        usage = None
        if "usageMetadata" in result:
            metadata = result["usageMetadata"]
            usage = TokenUsage(
                prompt_tokens=metadata.get("promptTokenCount", 0),
                completion_tokens=metadata.get("candidatesTokenCount", 0),
                total_tokens=metadata.get("totalTokenCount", 0),
                cached_tokens=metadata.get("cachedContentTokenCount", 0),
                cache_creation_tokens=0
            )

        return LLMResponse(content=content, tool_calls=tool_calls if tool_calls else None, usage=usage, metadata=gemini_metadata)

    async def _stream_via_http(self, request: LLMRequest) -> AsyncIterator[str]:
        """通过 HTTP 流式调用 Gemini REST API"""
        system_instruction, contents = self._converter.to_external(request.messages)

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
            }
        }

        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        if request.max_tokens:
            payload["generationConfig"]["maxOutputTokens"] = request.max_tokens
        if request.top_p:
            payload["generationConfig"]["topP"] = request.top_p

        if request.tools:
            payload["tools"] = [self._converter.convert_tools(request.tools)]

        url = f"{self.base_url}/v1beta/models/{self.model_name}:streamGenerateContent?key={self.api_key}&alt=sse"

        logger.info(f"[Gemini HTTP] 流式调用 | model={self.model_name}")

        async with self.client.stream("POST", url, json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue

                try:
                    chunk_data = json.loads(line[6:])
                    if "candidates" in chunk_data and chunk_data["candidates"]:
                        candidate = chunk_data["candidates"][0]
                        if "content" in candidate and "parts" in candidate["content"]:
                            for part in candidate["content"]["parts"]:
                                if "text" in part and part["text"]:
                                    yield part["text"]
                except (json.JSONDecodeError, KeyError):
                    continue
