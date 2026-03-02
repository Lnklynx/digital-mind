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


class DuplicateResourceError(BaseAppException):
    """重复资源"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.DUPLICATE_RESOURCE, message, detail)


class LLMError(BaseAppException):
    """LLM 调用错误"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.LLM_ERROR, message, detail)


class LLMTimeoutError(LLMError):
    """LLM 调用超时"""

    def __init__(self, message: str = "LLM request timeout", detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.LLM_TIMEOUT


class LLMRateLimitError(LLMError):
    """LLM 速率限制"""

    def __init__(self, message: str = "LLM rate limit exceeded", detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.LLM_RATE_LIMIT


class LLMQuotaExceededError(LLMError):
    """LLM 配额超限"""

    def __init__(self, message: str = "LLM quota exceeded", detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.LLM_QUOTA_EXCEEDED


class ToolError(BaseAppException):
    """工具执行错误"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.TOOL_ERROR, message, detail)


class ToolNotFoundError(ToolError):
    """工具不存在"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.TOOL_NOT_FOUND


class ToolExecutionFailedError(ToolError):
    """工具执行失败"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.TOOL_EXECUTION_FAILED


class SandboxError(BaseAppException):
    """沙箱执行错误"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.SANDBOX_ERROR, message, detail)


class SandboxTimeoutError(SandboxError):
    """沙箱执行超时"""

    def __init__(self, message: str = "Sandbox execution timeout", detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.SANDBOX_TIMEOUT


class SandboxResourceExceededError(SandboxError):
    """沙箱资源超限"""

    def __init__(self, message: str = "Sandbox resource exceeded", detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.SANDBOX_RESOURCE_EXCEEDED


class StorageError(BaseAppException):
    """存储错误"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.STORAGE_ERROR, message, detail)


class StorageNotFoundError(StorageError):
    """存储资源不存在"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.STORAGE_NOT_FOUND


class StorageUploadFailedError(StorageError):
    """存储上传失败"""

    def __init__(self, message: str = "Storage upload failed", detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.STORAGE_UPLOAD_FAILED


class KnowledgeError(BaseAppException):
    """知识库错误"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(ErrorCode.KNOWLEDGE_ERROR, message, detail)


class KnowledgeNotFoundError(KnowledgeError):
    """知识库不存在"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.KNOWLEDGE_NOT_FOUND


class EmbeddingError(KnowledgeError):
    """向量化错误"""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, detail)
        self.error_code = ErrorCode.EMBEDDING_ERROR
