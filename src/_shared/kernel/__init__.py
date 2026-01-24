"""共享内核 (Shared Kernel)

包含HTTP响应、异常处理、错误码等应用层通用工具。
"""

from .responses import (
    StandardResponse,
    success_response,
    error_response,
)
from .exceptions import BaseAppException, ValidationError, ResourceNotFoundError
from .error_codes import ErrorCode, get_http_status
from .context import (
    RequestContext,
    get_current_user_id,
    set_request_context,
    clear_request_context,
    DEFAULT_USER_ID,
)

__all__ = [
    "StandardResponse",
    "success_response",
    "error_response",
    "BaseAppException",
    "ValidationError",
    "ResourceNotFoundError",
    "ErrorCode",
    "get_http_status",
    "RequestContext",
    "get_current_user_id",
    "set_request_context",
    "clear_request_context",
    "DEFAULT_USER_ID",
]
