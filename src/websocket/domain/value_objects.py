"""WebSocket 连接值对象"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ConnectionId:
    """连接唯一标识"""
    value: str
    
    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class SubscriptionInfo:
    """订阅信息值对象"""
    conversation_uid: str
    subscribed_at: float  # 订阅时间戳
    
    def __str__(self) -> str:
        return f"SubscriptionInfo({self.conversation_uid})"
