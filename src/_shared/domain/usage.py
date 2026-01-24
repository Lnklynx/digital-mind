"""共享 Token 使用统计类型

定义跨界限上下文使用的 Token 消耗统计结构。
"""

from dataclasses import dataclass


@dataclass
class TokenUsage:
    """Token 消耗统计

    跨界限上下文共享的 Token 使用统计契约。

    Attributes:
        prompt_tokens: 输入 Token 数量
        completion_tokens: 输出 Token 数量
        total_tokens: 总 Token 数量
        cached_tokens: 缓存命中的 Token 数量
        cache_creation_tokens: 用于创建缓存的 Token 数量
    """

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached_tokens: int = 0
    cache_creation_tokens: int = 0
