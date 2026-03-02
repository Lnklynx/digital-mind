"""异常类测试"""
import pytest
from src._shared.kernel.exceptions import (
    BaseAppException,
    ValidationError,
    ResourceNotFoundError,
)
from src._shared.kernel.error_codes import ErrorCode


class TestBaseAppException:
    def test_basic_exception(self):
        exc = BaseAppException(ErrorCode.INTERNAL_SERVER_ERROR, "Something went wrong")
        assert exc.error_code == ErrorCode.INTERNAL_SERVER_ERROR
        assert exc.message == "Something went wrong"
        assert exc.detail is None

    def test_exception_with_detail(self):
        detail = {"field": "name", "reason": "required"}
        exc = BaseAppException(
            ErrorCode.VALIDATION_ERROR,
            "Validation failed",
            detail=detail,
        )
        assert exc.detail == detail
        assert str(exc) == "Validation failed"

    def test_default_message_from_error_code(self):
        exc = BaseAppException(ErrorCode.RESOURCE_NOT_FOUND)
        assert exc.message == str(ErrorCode.RESOURCE_NOT_FOUND)


class TestValidationError:
    def test_creation(self):
        exc = ValidationError("Name is required", detail={"field": "name"})
        assert exc.error_code == ErrorCode.VALIDATION_ERROR
        assert exc.message == "Name is required"
        assert exc.detail == {"field": "name"}

    def test_inherits_from_base(self):
        exc = ValidationError("Test")
        assert isinstance(exc, BaseAppException)


class TestResourceNotFoundError:
    def test_creation(self):
        exc = ResourceNotFoundError("Conversation not found", detail={"id": "123"})
        assert exc.error_code == ErrorCode.RESOURCE_NOT_FOUND
        assert exc.message == "Conversation not found"

    def test_inherits_from_base(self):
        exc = ResourceNotFoundError("Test")
        assert isinstance(exc, BaseAppException)
