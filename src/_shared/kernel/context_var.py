"""请求上下文管理"""
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class UserInfo:
    """请求上下文"""
    user_id: str = "1"


# 默认用户ID
DEFAULT_USER_ID = "1"

# 当前请求上下文
user_info: ContextVar[UserInfo] = ContextVar("user_info", default=UserInfo())


def get_current_user_id() -> str:
    """获取当前用户ID"""
    user = user_info.get()
    return user.user_id


def set_request_context(user_id: str) -> None:
    """设置请求上下文"""
    user_info.set(UserInfo(user_id=user_id))


def clear_request_context() -> None:
    """清除请求上下文"""
    user_info.set(UserInfo())
