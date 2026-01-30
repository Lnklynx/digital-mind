"""Anthropic LLM Provider"""
from typing import AsyncIterator
from anthropic import AsyncAnthropic

from src._shared.domain import TokenUsage
from src._infrastructure.llm.domain.base import BaseLLM, LLMResponse
from src._infrastructure.llm.domain.requests import LLMRequest
from src._infrastructure.llm.infrastructure.converters.anthropic_converter import AnthropicConverter
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class AnthropicLLM(BaseLLM):
    """Anthropic Claude 模型适配"""

    def __init__(
            self,
            api_key: str,
            model: str = "claude-sonnet-4-5-20250929",
            base_url: str | None = None,
            cache_config: dict | None = None
    ):
        client_kwargs = {"api_key": api_key}
        if base_url:
            client_kwargs["base_url"] = base_url

        self.client = AsyncAnthropic(**client_kwargs)
        self.model = model
        self._converter = AnthropicConverter()
        self.cache_config = cache_config or {}

    async def _chat(self, request: LLMRequest) -> LLMResponse:
        system, messages = self._converter.to_external(request.messages)

        if self.cache_config.get("enabled") and messages:
            messages = self._apply_cache_control(messages)

        kwargs = {
            "model": self.model,
            "messages": messages,
            "max_tokens": request.max_tokens or 4096,
            "temperature": request.temperature,
        }

        if system:
            kwargs["system"] = system

        if request.tools:
            kwargs["tools"] = self._converter.convert_tools(request.tools)

        kwargs.update(request.extra_params)

        logger.info(f"[Anthropic] 调用 | model={self.model}")

        response = await self.client.messages.create(**kwargs)

        content, tool_calls = self._converter.from_external(response)

        usage = None
        if response.usage:
            usage = TokenUsage(
                prompt_tokens=response.usage.input_tokens,
                completion_tokens=response.usage.output_tokens,
                total_tokens=response.usage.input_tokens + response.usage.output_tokens,
                cached_tokens=getattr(response.usage, "cache_read_input_tokens", 0),
                cache_creation_tokens=getattr(response.usage, "cache_creation_input_tokens", 0)
            )

        return LLMResponse(content=content, tool_calls=tool_calls, usage=usage)

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        system, messages = self._converter.to_external(request.messages)

        kwargs = {
            "model": self.model,
            "messages": messages,
            "max_tokens": request.max_tokens or 4096,
            "temperature": request.temperature,
            "stream": True
        }

        if system:
            kwargs["system"] = system

        if request.tools:
            kwargs["tools"] = self._converter.convert_tools(request.tools)

        kwargs.update(request.extra_params)

        logger.info(f"[Anthropic] 流式调用 | model={self.model}")

        async with self.client.messages.stream(**kwargs) as stream:
            async for text in stream.text_stream:
                yield text

    def _apply_cache_control(self, messages: list[dict]) -> list[dict]:
        """应用 prompt caching 控制

        在最后一条 user 消息上添加 cache_control 标记
        """
        if not messages:
            return messages

        for i in range(len(messages) - 1, -1, -1):
            if messages[i]["role"] == "user":
                content = messages[i]["content"]
                if isinstance(content, str):
                    messages[i]["content"] = [
                        {
                            "type": "text",
                            "text": content,
                            "cache_control": {"type": "ephemeral"}
                        }
                    ]
                elif isinstance(content, list) and content:
                    content[-1]["cache_control"] = {"type": "ephemeral"}
                break

        return messages
