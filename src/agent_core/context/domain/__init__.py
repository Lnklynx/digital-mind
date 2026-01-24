"""上下文领域层

包含：
- ContextWindow: 上下文窗口聚合根
- 值对象: TokenBudget, CompressionThreshold, TurnWindow
- 领域事件: ContextCompressed, ContextExhausted, etc.
- 压缩策略: CompressionStrategy接口及实现
"""

from .context_window import ContextWindow, CompressionResult
from .value_objects import TokenBudget, CompressionThreshold, TurnWindow
from .events import (
    ContextCompressed,
    ContextExhausted,
    ContextWindowCreated,
    MessageAddedToContext,
    DomainEvent,
)
from .compression import (
    CompressionStrategy,
    NoCompressionStrategy,
    SummaryCompressionStrategy,
)

__all__ = [
    # 聚合根
    "ContextWindow",
    "CompressionResult",

    # 值对象
    "TokenBudget",
    "CompressionThreshold",
    "TurnWindow",

    # 领域事件
    "ContextCompressed",
    "ContextExhausted",
    "ContextWindowCreated",
    "MessageAddedToContext",
    "DomainEvent",

    # 压缩策略
    "CompressionStrategy",
    "NoCompressionStrategy",
    "SummaryCompressionStrategy",
]
