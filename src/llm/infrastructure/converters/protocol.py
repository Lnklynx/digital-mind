"""消息转换器协议定义"""
from typing import Protocol, TypeVar
from src.llm.domain.messages import ChatMessage

T = TypeVar("T")


class MessageConverter(Protocol[T]):
    """消息转换器协议
    
    定义内部消息格式与外部格式之间的双向转换接口。
    """

    def to_external(self, messages: list[ChatMessage]) -> list[T]:
        """将内部消息转换为外部格式"""
        ...

    def from_external(self, messages: list[T]) -> list[ChatMessage]:
        """将外部格式转换为内部消息"""
        ...

