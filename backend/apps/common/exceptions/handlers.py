import logging
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import Http404
from django.core.exceptions import PermissionDenied
from apps.common.utils.response import ResponseBuilder, ErrorCodes
import traceback
from django.conf import settings

logger = logging.getLogger("apps.common.exceptions")


def custom_exception_handler(exc, context):
    """
    Custom exception handler that returns standardized error responses
    """
    # Call REST framework's default exception handler first
    response = exception_handler(exc, context)

    # Get request info for logging
    request = context.get("request")
    view = context.get("view")

    # Log the exception
    logger.error(
        f"Exception in {view.__class__.__name__ if view else 'Unknown'}: {str(exc)}",
        extra={
            "request_path": request.path if request else None,
            "request_method": request.method if request else None,
            "user": str(request.user) if request and hasattr(request, "user") else None,
            "exception_type": type(exc).__name__,
            "traceback": traceback.format_exc(),
        },
    )

    # Handle specific exceptions
    if isinstance(exc, ValidationError):
        return ResponseBuilder.validation_error(
            message="Validation failed",
            error_details={"validation_errors": exc.messages},
        ).to_response()

    elif isinstance(exc, IntegrityError):
        return ResponseBuilder.conflict(
            message="Database integrity error",
            error_details={"database_error": str(exc)},
        ).to_response()

    elif isinstance(exc, Http404):
        return ResponseBuilder.not_found(
            message="Resource not found", error_details={"resource": str(exc)}
        ).to_response()

    elif isinstance(exc, PermissionDenied):
        return ResponseBuilder.forbidden(
            message="Access denied", error_details={"permission_error": str(exc)}
        ).to_response()

    # Handle DRF exceptions
    if response is not None:
        custom_response_data = {}

        if response.status_code == status.HTTP_400_BAD_REQUEST:
            return ResponseBuilder.validation_error(
                message="Invalid request data",
                error_details={"validation_errors": response.data},
            ).to_response()

        elif response.status_code == status.HTTP_401_UNAUTHORIZED:
            return ResponseBuilder.unauthorized(
                message="Authentication required",
                error_details={"auth_error": response.data},
            ).to_response()

        elif response.status_code == status.HTTP_403_FORBIDDEN:
            return ResponseBuilder.forbidden(
                message="Access forbidden",
                error_details={"permission_error": response.data},
            ).to_response()

        elif response.status_code == status.HTTP_404_NOT_FOUND:
            return ResponseBuilder.not_found(
                message="Resource not found",
                error_details={"resource_error": response.data},
            ).to_response()

        elif response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED:
            return ResponseBuilder.error(
                message="Method not allowed",
                error_code=ErrorCodes.INVALID_REQUEST,
                error_details={"method_error": response.data},
                status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
            ).to_response()

        elif response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            return ResponseBuilder.rate_limit_exceeded(
                message="Rate limit exceeded",
                error_details={"rate_limit_error": response.data},
            ).to_response()

        else:
            return ResponseBuilder.error(
                message="An error occurred",
                error_code=ErrorCodes.INTERNAL_SERVER_ERROR,
                error_details={"error": response.data},
                status_code=response.status_code,
            ).to_response()

    # Handle unexpected exceptions
    return ResponseBuilder.error(
        message="Internal server error",
        error_code=ErrorCodes.INTERNAL_SERVER_ERROR,
        error_details={"error": str(exc)} if settings.DEBUG else {},
    ).to_response()
