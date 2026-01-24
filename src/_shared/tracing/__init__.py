"""LangSmith 追踪集成

横切关注点模块，提供分布式追踪能力。

Usage:
    from src._shared.tracing import traceable, init_tracing

    # 应用启动时初始化
    init_tracing()

    # 使用装饰器
    @traceable(name="my_function", run_type="chain")
    async def my_function():
        ...
"""
from .config import init_tracing, is_tracing_enabled
from .decorators import traceable

__all__ = ["init_tracing", "is_tracing_enabled", "traceable"]
