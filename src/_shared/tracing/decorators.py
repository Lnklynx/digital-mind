"""追踪装饰器"""
from functools import wraps
from typing import Callable, TypeVar, ParamSpec, Literal

from .config import is_tracing_enabled

P = ParamSpec("P")
T = TypeVar("T")

RunType = Literal["chain", "llm", "tool", "retriever", "embedding"]


def traceable(
        name: str | None = None,
        run_type: RunType = "chain",
        metadata: dict | None = None,
):
    """条件性追踪装饰器

    仅在 LangSmith 追踪启用时生效，否则无开销。

    Args:
        name: 追踪名称，默认使用函数名
        run_type: 运行类型（chain/llm/tool/retriever/embedding）
        metadata: 附加元数据

    Example:
        @traceable(name="agent_execute", run_type="chain")
        async def execute(self, task):
            ...
    """

    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        if not is_tracing_enabled():
            return func

        from langsmith import traceable as ls_traceable

        trace_name = name or func.__name__
        return ls_traceable(
            name=trace_name,
            run_type=run_type,
            metadata=metadata or {},
        )(func)

    return decorator
