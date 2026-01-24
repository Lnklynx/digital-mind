"""Context领域事件

定义上下文管理相关的领域事件。
"""
from dataclasses import dataclass
from typing import Any


@dataclass
class DomainEvent:
    """领域事件基类"""
    pass


@dataclass
class ContextCompressed(DomainEvent):
    """上下文已压缩事件

    当上下文窗口执行压缩操作后触发。

    Attributes:
        conversation_uid: 会话UID
        original_message_count: 压缩前消息数
        compressed_message_count: 压缩后消息数
        original_tokens: 压缩前token数
        compressed_tokens: 压缩后token数
        compression_strategy: 使用的压缩策略
        turns_compressed: 压缩的轮次数
        metadata: 额外元数据
    """
    conversation_uid: str
    original_message_count: int
    compressed_message_count: int
    original_tokens: int
    compressed_tokens: int
    compression_strategy: str
    turns_compressed: int = 0
    metadata: dict[str, Any] | None = None


@dataclass
class ContextExhausted(DomainEvent):
    """上下文已耗尽事件

    当上下文窗口无法继续添加更多消息时触发（即使压缩也无法腾出空间）。

    Attributes:
        conversation_uid: 会话UID
        current_tokens: 当前token数
        max_tokens: 最大token数
        message_count: 当前消息数
        reason: 耗尽原因
    """
    conversation_uid: str
    current_tokens: int
    max_tokens: int
    message_count: int
    reason: str = "无法继续压缩"


@dataclass
class ContextWindowCreated(DomainEvent):
    """上下文窗口已创建事件

    当为会话创建新的上下文窗口时触发。

    Attributes:
        conversation_uid: 会话UID
        max_tokens: 最大token数
        compression_threshold: 压缩阈值
        max_turns: 最大轮次数
    """
    conversation_uid: str
    max_tokens: int
    compression_threshold: float
    max_turns: int


@dataclass
class MessageAddedToContext(DomainEvent):
    """消息已添加到上下文事件

    当新消息添加到上下文窗口时触发。

    Attributes:
        conversation_uid: 会话UID
        message_role: 消息角色（user/assistant/tool）
        message_tokens: 消息token数
        total_tokens: 添加后的总token数
        usage_ratio: 当前使用率
    """
    conversation_uid: str
    message_role: str
    message_tokens: int
    total_tokens: int
    usage_ratio: float
