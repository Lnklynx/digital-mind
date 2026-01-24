"""错误码定义"""
from enum import IntEnum


class ErrorCode(IntEnum):
    """业务错误码"""
    # 通用错误 (90xxx)
    INTERNAL_SERVER_ERROR = 90300
    BAD_REQUEST = 90400
    NOT_FOUND = 90404

    # 认证错误 (91xxx)
    UNAUTHORIZED = 91401
    FORBIDDEN = 91403

    # 业务错误 (92xxx)
    VALIDATION_ERROR = 92001
    RESOURCE_NOT_FOUND = 92002
    DUPLICATE_RESOURCE = 92003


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
