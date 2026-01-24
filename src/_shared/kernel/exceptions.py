"""自定义异常"""
from typing import Any, Optional

from .error_codes import ErrorCode


class BaseAppException(Exception):
    """应用基础异常"""

    def __init__(
        self,
        error_code: ErrorCode,
        message: str = "",
        detail: Optional[Any] = None,
    ):
        self.error_code = error_code
        self.message = message or str(error_code)
        self.detail = detail
        super().__init__(self.message)


class ValidationError(BaseAppException):
    """验证错误"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.VALIDATION_ERROR, message, detail)


class ResourceNotFoundError(BaseAppException):
    """资源不存在"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.RESOURCE_NOT_FOUND, message, detail)
