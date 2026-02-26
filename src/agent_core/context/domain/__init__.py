"""上下文领域层

包含：
- 历史摘要策略: SummarizationStrategy 接口及实现（有损提取关键信息）
- 工具压缩策略: CompressionStrategy 接口及实现（尽量无损减少体积）
"""

from .summarization import (
    SummarizationStrategy,
    SummarizationResult,
    HistorySummarizationStrategy,
)
from .compression import (
    CompressionStrategy,
    ToolResultCompressionStrategy,
)

__all__ = [
    # 历史摘要策略
    "SummarizationStrategy",
    "SummarizationResult",
    "HistorySummarizationStrategy",

    # 工具压缩策略
    "CompressionStrategy",
    "ToolResultCompressionStrategy",
]
