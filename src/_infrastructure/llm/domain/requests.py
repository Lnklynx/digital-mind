"""分类型模型请求定义"""
from dataclasses import dataclass, field
from typing import Union, Any

from .messages import ChatMessage


@dataclass
class LLMRequest:
    """LLM 对话请求"""
    model: str
    messages: list[ChatMessage]
    tools: list[dict] | None = None
    tool_choice: str | None = "auto"
    parallel_tool_calls: bool = False
    temperature: float = 0.7
    max_tokens: int | None = None
    top_p: float | None = None
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    stop: list[str] | None = None
    extra_params: dict[str, Any] = field(default_factory=dict)


@dataclass
class ASRRequest:
    """语音识别请求"""
    model: str
    audio_data: bytes | None = None
    audio_url: str | None = None
    language: str | None = None
    format: str | None = None

    def __post_init__(self):
        if not self.audio_data and not self.audio_url:
            raise ValueError("必须提供 audio_data 或 audio_url 中的一个")


@dataclass
class VisionRequest:
    """图像理解请求"""
    model: str
    image_data: bytes | None = None
    image_url: str | None = None
    prompt: str | None = None


ModelRequest = Union[LLMRequest, ASRRequest, VisionRequest]
