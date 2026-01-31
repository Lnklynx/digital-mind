"""LLM 抽象基类和响应数据结构"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from src._shared.domain import ToolCall, TokenUsage
from .requests import ASRRequest, LLMRequest, VisionRequest, ImageGenRequest, ModelRequest


@dataclass
class LLMResponse:
    """LLM 响应，包含文本和工具调用信息"""

    content: str = field(metadata={"description": "LLM 生成的文本内容"})
    reasoning_content: str | None = field(
        default=None,
        metadata={"description": "深度思考模式的思考过程内容"}
    )
    tool_calls: list[ToolCall] = field(
        default_factory=list,
        metadata={"description": "工具调用列表"}
    )
    usage: TokenUsage | None = field(
        default=None,
        metadata={"description": "Token 消耗统计"}
    )
    metadata: dict[str, Any] = field(
        default_factory=dict,
        metadata={"description": "Provider 特定的元数据"}
    )

    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


@dataclass
class VisionResponse:
    """视觉模型响应"""

    content: str = field(metadata={"description": "图像分析结果文本"})
    usage: TokenUsage | None = field(
        default=None,
        metadata={"description": "Token 消耗统计"}
    )
    metadata: dict[str, Any] = field(
        default_factory=dict,
        metadata={"description": "Provider 特定的元数据"}
    )


@dataclass
class ImageGenResponse:
    """图像生成响应"""

    images: list[str] = field(
        default_factory=list,
        metadata={"description": "生成的图像 URL 列表"}
    )
    revised_prompt: str | None = field(
        default=None,
        metadata={"description": "模型修订后的提示词（如 DALL-E 3）"}
    )
    metadata: dict[str, Any] = field(
        default_factory=dict,
        metadata={"description": "Provider 特定的元数据"}
    )


@dataclass
class ModelResponse:
    """统一模型响应"""
    content: str | None = None
    reasoning_content: str | None = None
    tool_calls: list[ToolCall] | None = None
    audio_data: bytes | None = None
    images: list[str] | None = None
    revised_prompt: str | None = None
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
            content=response.content,
            reasoning_content=response.reasoning_content,
            tool_calls=response.tool_calls if response.tool_calls else None,
            usage=response.usage,
            extra=response.metadata,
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


class BaseVision(BaseProvider):
    """视觉模型基类"""

    async def invoke(self, request: ModelRequest) -> ModelResponse:
        if not isinstance(request, VisionRequest):
            raise TypeError(f"Expected VisionRequest, got {type(request)}")
        response = await self._analyze(request)
        return ModelResponse(
            content=response.content,
            usage=response.usage,
            extra=response.metadata,
        )

    @abstractmethod
    async def _analyze(self, request: VisionRequest) -> VisionResponse:
        """分析图像

        Args:
            request: 视觉请求

        Returns:
            VisionResponse: 图像分析结果
        """
        pass


class BaseImageGen(BaseProvider):
    """图像生成模型基类"""

    async def invoke(self, request: ModelRequest) -> ModelResponse:
        if not isinstance(request, ImageGenRequest):
            raise TypeError(f"Expected ImageGenRequest, got {type(request)}")
        response = await self._generate(request)
        return ModelResponse(
            images=response.images,
            revised_prompt=response.revised_prompt,
            extra=response.metadata,
        )

    @abstractmethod
    async def _generate(self, request: ImageGenRequest) -> ImageGenResponse:
        """生成图像

        Args:
            request: 图像生成请求

        Returns:
            ImageGenResponse: 生成的图像结果
        """
        pass
