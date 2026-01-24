"""请求上下文管理"""
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Optional


@dataclass
class RequestContext:
    """请求上下文"""
    user_id: int


# 当前请求上下文
_request_context: ContextVar[Optional[RequestContext]] = ContextVar("request_context", default=None)

# 默认用户（开发阶段写死）
DEFAULT_USER_ID = 1


def get_current_user_id() -> int:
    """获取当前用户ID"""
    ctx = _request_context.get()
    return ctx.user_id if ctx else DEFAULT_USER_ID


def set_request_context(ctx: RequestContext) -> None:
    """设置请求上下文"""
    _request_context.set(ctx)


def clear_request_context() -> None:
    """清除请求上下文"""
    _request_context.set(None)
