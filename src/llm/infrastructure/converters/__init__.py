"""消息格式转换器模块

提供系统内部 ChatMessage 与各外部格式之间的双向转换。
"""
from .protocol import MessageConverter
from .openai_converter import OpenAIConverter
from .langchain_converter import LangChainConverter
from .qwen_converter import QwenConverter

__all__ = [
    "MessageConverter",
    "OpenAIConverter",
    "LangChainConverter",
    "QwenConverter",
]

