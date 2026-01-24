"""LLM 抽象基类和响应数据结构"""
from abc import ABC, abstractmethod
from typing import AsyncIterator, Any
from dataclasses import dataclass, field

from .messages import ChatMessage, ToolCall
from .requests import LLMRequest, ASRRequest, ModelRequest


@dataclass
class TokenUsage:
    """Token 消耗统计"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached_tokens: int = 0
    cache_creation_tokens: int = 0


@dataclass
class LLMResponse:
    """LLM 响应，包含文本和工具调用信息"""

    content: str = field(metadata={"description": "LLM 生成的文本内容"})
    tool_calls: list[ToolCall] = field(
        default_factory=list,
        metadata={"description": "工具调用列表"}
    )
    usage: TokenUsage | None = field(
        default=None,
        metadata={"description": "Token 消耗统计"}
    )

    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


@dataclass
class ModelResponse:
    """统一模型响应"""
    text: str | None = None
    tool_calls: list[ToolCall] | None = None
    audio_data: bytes | None = None
    usage: TokenUsage | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class BaseProvider(ABC):
    """模型提供者基类"""

    @abstractmethod
    async def invoke(self, request: ModelRequest) -> ModelResponse:
        pass


class BaseLLM(BaseProvider):
    """LLM 基类"""

    async def invoke(self, request: ModelRequest) -> ModelResponse:
        if not isinstance(request, LLMRequest):
            raise TypeError(f"Expected LLMRequest, got {type(request)}")
        response = await self._chat(request)
        return ModelResponse(
            text=response.content,
            tool_calls=response.tool_calls if response.tool_calls else None,
            usage=response.usage,
        )

    @abstractmethod
    async def _chat(self, request: LLMRequest) -> LLMResponse:
        pass

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        raise NotImplementedError


class BaseASR(BaseProvider):
    """ASR 基类"""

    async def invoke(self, request: ModelRequest) -> ModelResponse:
        if not isinstance(request, ASRRequest):
            raise TypeError(f"Expected ASRRequest, got {type(request)}")
        return await self._transcribe(request)

    @abstractmethod
    async def _transcribe(self, request: ASRRequest) -> ModelResponse:
        pass
