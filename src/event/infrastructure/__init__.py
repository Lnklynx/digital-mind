"""Event Infrastructure 层

包含事件总线实现。
"""

from .bus import EventBus, event_bus

__all__ = [
    "EventBus",
    "event_bus",
]
