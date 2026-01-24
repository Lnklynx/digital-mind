"""WebSocket 领域事件"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional
import time


@dataclass
class WebSocketEvent:
    """WebSocket事件基类"""
    connection_id: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class SubscriptionChangedEvent(WebSocketEvent):
    """订阅变更事件"""
    conversation_uid: str = ""
    action: str = ""  # "subscribed" | "unsubscribed"
    previous_conversation_uid: Optional[str] = None


@dataclass
class MessageReceivedEvent(WebSocketEvent):
    """消息接收事件"""
    message_type: str = ""
    payload: dict = field(default_factory=dict)


@dataclass
class ConnectionClosedEvent(WebSocketEvent):
    """连接关闭事件"""
    reason: str = "normal"
