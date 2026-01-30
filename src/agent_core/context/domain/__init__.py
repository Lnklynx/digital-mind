"""上下文领域层

包含：
- 压缩策略: CompressionStrategy接口及实现
- 摘要策略: SummarizationStrategy接口及实现
- 端口定义: LLMPort接口
"""

from .compression import (
    CompressionStrategy,
    HistoryCompressionStrategy,
    SummaryCompressionStrategy,  # 兼容性别名
    CompressionResult,
)
from .summarization import (
    SummarizationStrategy,
    ToolResultSummarizationStrategy,
)
from .ports import LLMPort

__all__ = [
    # 压缩策略
    "CompressionStrategy",
    "HistoryCompressionStrategy",
    "SummaryCompressionStrategy",
    "CompressionResult",

    # 摘要策略
    "SummarizationStrategy",
    "ToolResultSummarizationStrategy",

    # 端口
    "LLMPort",
]
