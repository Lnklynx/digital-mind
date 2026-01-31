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
    audio_url: str
    language: str | None = None
    format: str | None = None


@dataclass
class VisionRequest:
    """图像理解请求

    Attributes:
        model: 视觉模型名称
        prompt: 分析提示词
        image_url: 图像 URL 地址（与 image_base64 二选一）
        image_base64: Base64 编码的图像数据（与 image_url 二选一）
        detail: 细节级别 (auto/low/high)，控制图像分析精度
        max_tokens: 最大输出 token 数
        temperature: 温度参数
    """
    model: str
    prompt: str
    image_url: str | None = None
    image_base64: str | None = None
    detail: str = "auto"
    max_tokens: int | None = None
    temperature: float = 0.7


@dataclass
class ImageGenRequest:
    """图像生成请求

    Attributes:
        model: 生图模型名称
        prompt: 图像描述提示词
        negative_prompt: 负面提示词（不希望出现的内容）
        size: 图像尺寸，如 "1024x1024"
        n: 生成图像数量
        style: 艺术风格
        quality: 图像质量 (standard/hd)
    """
    model: str
    prompt: str
    negative_prompt: str | None = None
    size: str = "1024x1024"
    n: int = 1
    style: str | None = None
    quality: str = "standard"


ModelRequest = Union[LLMRequest, ASRRequest, VisionRequest, ImageGenRequest]
