"""LLM Domain 层

核心类型已移至共享内核 (src/_shared/domain/)，此处重导出以保持兼容。
"""

from src._shared.domain import ChatMessage, ToolCall, TokenUsage

from .base import BaseLLM, LLMResponse
from .entities import LLMConfig
from .requests import LLMRequest

__all__ = [
    "LLMConfig",
    "LLMRequest",
    "LLMResponse",
    "BaseLLM",
    "TokenUsage",
    "ToolCall",
    "ChatMessage",
]
