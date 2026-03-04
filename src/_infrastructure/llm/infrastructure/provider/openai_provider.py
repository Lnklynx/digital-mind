"""OpenAI LLM Provider"""
from typing import AsyncIterator
import json

from openai import AsyncOpenAI

from src._shared.domain import TokenUsage

from src._infrastructure.llm.domain.base import BaseLLM, LLMResponse
from src._infrastructure.llm.domain.requests import LLMRequest
from src._shared.domain import ToolCall
from src._infrastructure.llm.infrastructure.converters import OpenAIConverter
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class OpenAILLM(BaseLLM):
    """OpenAI 模型适配"""

    def __init__(self, api_key: str, model: str = "gpt-4o", base_url: str | None = None):
        client_kwargs = {"api_key": api_key}
        if base_url:
            client_kwargs["base_url"] = base_url
        self.client = AsyncOpenAI(**client_kwargs)
        self.model = model
        self._converter = OpenAIConverter()

    async def _chat(self, request: LLMRequest) -> LLMResponse:
        formatted_messages = self._converter.to_external(request.messages)

        kwargs = {
            "model": self.model,
            "messages": formatted_messages,
            "temperature": request.temperature
        }

        if request.tools:
            kwargs["tools"] = request.tools
            kwargs["tool_choice"] = "auto"
        if request.max_tokens:
            kwargs["max_tokens"] = request.max_tokens
        if request.top_p:
            kwargs["top_p"] = request.top_p
        if request.frequency_penalty:
            kwargs["frequency_penalty"] = request.frequency_penalty
        if request.presence_penalty:
            kwargs["presence_penalty"] = request.presence_penalty
        if request.stop:
            kwargs["stop"] = request.stop

        kwargs.update(request.extra_params)

        logger.info(f"[OpenAI API] 调用开始 | model={self.model}, messages_count={len(formatted_messages)}")
        response = await self.client.chat.completions.create(**kwargs)
        logger.info(f"[OpenAI API] 调用完成 | model={self.model}, usage={response.usage}")

        message = response.choices[0].message
        content = message.content or ""
        tool_calls = []

        if message.tool_calls:
            for tc in message.tool_calls:
                try:
                    arguments = json.loads(tc.function.arguments) if isinstance(
                        tc.function.arguments, str) else tc.function.arguments
                    tool_calls.append(ToolCall(
                        id=tc.id,
                        name=tc.function.name,
                        arguments=arguments
                    ))
                except Exception:
                    continue

        # 解析 usage
        usage = None
        if response.usage:
            cached = 0
            if hasattr(response.usage, 'prompt_tokens_details') and response.usage.prompt_tokens_details:
                if hasattr(response.usage.prompt_tokens_details, 'cached_tokens'):
                    cached = response.usage.prompt_tokens_details.cached_tokens or 0

            usage = TokenUsage(
                prompt_tokens=response.usage.prompt_tokens,
                completion_tokens=response.usage.completion_tokens,
                total_tokens=response.usage.total_tokens,
                cached_tokens=cached,
                cache_creation_tokens=0
            )

        return LLMResponse(content=content, tool_calls=tool_calls, usage=usage)

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        import json
        
        formatted_messages = self._converter.to_external(request.messages)

        kwargs = {
            "model": self.model,
            "messages": formatted_messages,
            "temperature": request.temperature,
            "stream": True
        }

        if request.tools:
            kwargs["tools"] = request.tools
            kwargs["tool_choice"] = "auto"
        if request.max_tokens:
            kwargs["max_tokens"] = request.max_tokens
        if request.top_p:
            kwargs["top_p"] = request.top_p
        if request.frequency_penalty:
            kwargs["frequency_penalty"] = request.frequency_penalty
        if request.presence_penalty:
            kwargs["presence_penalty"] = request.presence_penalty
        if request.stop:
            kwargs["stop"] = request.stop

        kwargs.update(request.extra_params)

        stream = await self.client.chat.completions.create(**kwargs)
        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if not delta:
                continue
                
            chunk_data = {}
            if delta.content:
                chunk_data["content"] = delta.content
            if hasattr(delta, "reasoning_content") and delta.reasoning_content:
                chunk_data["reasoning_content"] = delta.reasoning_content
            if delta.tool_calls:
                chunk_data["tool_calls"] = [
                    {
                        "index": tc.index,
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name if tc.function else None,
                            "arguments": tc.function.arguments if tc.function else None
                        }
                    }
                    for tc in delta.tool_calls
                ]
            
            if chunk_data:
                yield json.dumps({"delta": chunk_data})
