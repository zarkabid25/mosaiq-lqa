import logging
from typing import Any, Dict, List, Optional, Union
from datetime import datetime
from django.http import JsonResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django.conf import settings
import uuid
import traceback

logger = logging.getLogger("master_app.response")


class ResponseStatus:
    """Standard response status constants"""

    SUCCESS = "success"
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ErrorCodes:
    """Standard error codes"""

    # Client errors (400-499)
    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    AUTHORIZATION_ERROR = "AUTHORIZATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    INVALID_REQUEST = "INVALID_REQUEST"

    # Server errors (500-599)
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    DATABASE_ERROR = "DATABASE_ERROR"
    EXTERNAL_SERVICE_ERROR = "EXTERNAL_SERVICE_ERROR"

    # Custom business logic errors
    INSUFFICIENT_CREDITS = "INSUFFICIENT_CREDITS"
    JOB_PROCESSING_ERROR = "JOB_PROCESSING_ERROR"
    FILE_PROCESSING_ERROR = "FILE_PROCESSING_ERROR"
    AI_SERVICE_ERROR = "AI_SERVICE_ERROR"


class StandardResponse:
    """
    Standard JSON response structure for consistent API responses
    """

    def __init__(
        self,
        data: Any = None,
        message: str = None,
        status_code: int = status.HTTP_200_OK,
        response_status: str = ResponseStatus.SUCCESS,
        error_code: str = None,
        error_details: Dict = None,
        meta: Dict = None,
        pagination: Dict = None,
        request_id: str = None,
        timestamp: datetime = None,
    ):

        self.data = data
        self.message = message
        self.status_code = status_code
        self.response_status = response_status
        self.error_code = error_code
        self.error_details = error_details or {}
        self.meta = meta or {}
        self.pagination = pagination
        self.request_id = request_id or str(uuid.uuid4())
        self.timestamp = timestamp or datetime.now()

    def to_dict(self) -> Dict:
        """Convert response to dictionary"""
        response_dict = {
            "status": self.response_status,
            "message": self.message,
            "data": self.data,
            "meta": {
                "timestamp": self.timestamp.isoformat(),
                "request_id": self.request_id,
                "version": getattr(settings, "API_VERSION", "1.0"),
                **self.meta,
            },
        }

        # Add pagination if present
        if self.pagination:
            response_dict["pagination"] = self.pagination

        # Add error details if this is an error response
        if self.response_status == ResponseStatus.ERROR:
            response_dict["error"] = {
                "code": self.error_code,
                "details": self.error_details,
                "status_code": self.status_code,
            }

        return response_dict

    def to_response(self) -> Response:
        """Convert to DRF Response object"""
        return Response(data=self.to_dict(), status=self.status_code)

    def to_json_response(self) -> JsonResponse:
        """Convert to Django JsonResponse"""
        return JsonResponse(data=self.to_dict(), status=self.status_code)


class ResponseBuilder:
    """
    Builder pattern for creating standardized responses
    """

    @staticmethod
    def success(
        data: Any = None,
        message: str = "Operation completed successfully",
        meta: Dict = None,
        pagination: Dict = None,
        status_code: int = status.HTTP_200_OK,
    ) -> StandardResponse:
        """Build a success response"""
        return StandardResponse(
            data=data,
            message=message,
            status_code=status_code,
            response_status=ResponseStatus.SUCCESS,
            meta=meta,
            pagination=pagination,
        )

    @staticmethod
    def created(
        data: Any = None,
        message: str = "Resource created successfully",
        meta: Dict = None,
    ) -> StandardResponse:
        """Build a creation success response"""
        return StandardResponse(
            data=data,
            message=message,
            status_code=status.HTTP_201_CREATED,
            response_status=ResponseStatus.SUCCESS,
            meta=meta,
        )

    @staticmethod
    def no_content(
        message: str = "Operation completed successfully",
    ) -> StandardResponse:
        """Build a no content response"""
        return StandardResponse(
            message=message,
            status_code=status.HTTP_204_NO_CONTENT,
            response_status=ResponseStatus.SUCCESS,
        )

    @staticmethod
    def error(
        message: str,
        error_code: str = ErrorCodes.INTERNAL_SERVER_ERROR,
        error_details: Dict = None,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        data: Any = None,
    ) -> StandardResponse:
        """Build an error response"""
        return StandardResponse(
            data=data,
            message=message,
            status_code=status_code,
            response_status=ResponseStatus.ERROR,
            error_code=error_code,
            error_details=error_details or {},
        )

    @staticmethod
    def validation_error(
        message: str = "Validation failed", error_details: Dict = None, data: Any = None
    ) -> StandardResponse:
        """Build a validation error response"""
        return StandardResponse(
            data=data,
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            response_status=ResponseStatus.ERROR,
            error_code=ErrorCodes.VALIDATION_ERROR,
            error_details=error_details or {},
        )

    @staticmethod
    def not_found(
        message: str = "Resource not found", error_details: Dict = None
    ) -> StandardResponse:
        """Build a not found error response"""
        return StandardResponse(
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            response_status=ResponseStatus.ERROR,
            error_code=ErrorCodes.NOT_FOUND,
            error_details=error_details or {},
        )

    @staticmethod
    def unauthorized(
        message: str = "Authentication required", error_details: Dict = None
    ) -> StandardResponse:
        """Build an unauthorized error response"""
        return StandardResponse(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            response_status=ResponseStatus.ERROR,
            error_code=ErrorCodes.AUTHENTICATION_ERROR,
            error_details=error_details or {},
        )

    @staticmethod
    def forbidden(
        message: str = "Access forbidden", error_details: Dict = None
    ) -> StandardResponse:
        """Build a forbidden error response"""
        return StandardResponse(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            response_status=ResponseStatus.ERROR,
            error_code=ErrorCodes.AUTHORIZATION_ERROR,
            error_details=error_details or {},
        )

    @staticmethod
    def conflict(
        message: str = "Resource conflict", error_details: Dict = None
    ) -> StandardResponse:
        """Build a conflict error response"""
        return StandardResponse(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            response_status=ResponseStatus.ERROR,
            error_code=ErrorCodes.CONFLICT,
            error_details=error_details or {},
        )

    @staticmethod
    def rate_limit_exceeded(
        message: str = "Rate limit exceeded", error_details: Dict = None
    ) -> StandardResponse:
        """Build a rate limit error response"""
        return StandardResponse(
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            response_status=ResponseStatus.ERROR,
            error_code=ErrorCodes.RATE_LIMIT_EXCEEDED,
            error_details=error_details or {},
        )

    @staticmethod
    def warning(
        data: Any = None,
        message: str = "Operation completed with warnings",
        meta: Dict = None,
    ) -> StandardResponse:
        """Build a warning response"""
        return StandardResponse(
            data=data,
            message=message,
            status_code=status.HTTP_200_OK,
            response_status=ResponseStatus.WARNING,
            meta=meta,
        )
