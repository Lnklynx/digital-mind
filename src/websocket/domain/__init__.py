"""WebSocket 领域模型"""

from .connection import Connection, ConnectionState
from .events import WebSocketEvent, SubscriptionChangedEvent, MessageReceivedEvent
from .value_objects import ConnectionId, SubscriptionInfo

__all__ = [
    "Connection",
    "ConnectionState",
    "WebSocketEvent",
    "SubscriptionChangedEvent",
    "MessageReceivedEvent",
    "ConnectionId",
    "SubscriptionInfo",
]
