"""错误码定义"""
from enum import IntEnum


class ErrorCode(IntEnum):
    """业务错误码"""
    # 通用错误 (90xxx)
    INTERNAL_SERVER_ERROR = 90300
    BAD_REQUEST = 90400
    NOT_FOUND = 90404
    UNKNOWN_ERROR = 90999

    # 认证错误 (91xxx)
    UNAUTHORIZED = 91401
    FORBIDDEN = 91403

    # 业务错误 (92xxx)
    VALIDATION_ERROR = 92001
    RESOURCE_NOT_FOUND = 92002
    DUPLICATE_RESOURCE = 92003

    # LLM 相关错误 (93xxx)
    LLM_ERROR = 93001
    LLM_TIMEOUT = 93002
    LLM_RATE_LIMIT = 93003
    LLM_QUOTA_EXCEEDED = 93004

    # 工具执行错误 (94xxx)
    TOOL_ERROR = 94001
    TOOL_NOT_FOUND = 94002
    TOOL_EXECUTION_FAILED = 94003

    # 沙箱执行错误 (95xxx)
    SANDBOX_ERROR = 95001
    SANDBOX_TIMEOUT = 95002
    SANDBOX_RESOURCE_EXCEEDED = 95003

    # 存储错误 (96xxx)
    STORAGE_ERROR = 96001
    STORAGE_NOT_FOUND = 96002
    STORAGE_UPLOAD_FAILED = 96003

    # 知识库错误 (97xxx)
    KNOWLEDGE_ERROR = 97001
    KNOWLEDGE_NOT_FOUND = 97002
    EMBEDDING_ERROR = 97003


def get_http_status(error_code: ErrorCode) -> int:
    """根据错误码获取 HTTP 状态码"""
    mapping = {
        ErrorCode.INTERNAL_SERVER_ERROR: 500,
        ErrorCode.BAD_REQUEST: 400,
        ErrorCode.NOT_FOUND: 404,
        ErrorCode.UNAUTHORIZED: 401,
        ErrorCode.FORBIDDEN: 403,
        ErrorCode.VALIDATION_ERROR: 400,
        ErrorCode.RESOURCE_NOT_FOUND: 404,
        ErrorCode.DUPLICATE_RESOURCE: 409,
    }
    return mapping.get(error_code, 500)
