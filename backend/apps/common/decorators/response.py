import logging
from functools import wraps
from django.http import JsonResponse, Http404
from rest_framework.exceptions import APIException
from apps.common.utils.response import ResponseBuilder, ErrorCodes
from apps.common.exceptions.custom import BaseCustomException

logger = logging.getLogger("apps.common.decorators")


def handle_exceptions(error_message: str = "An error occurred"):
    """
    Decorator to handle exceptions and return standardized responses.

    DRF's `APIException` subclasses (PermissionDenied, ValidationError,
    NotFound, NotAuthenticated, Throttled, etc.) and Django's Http404 are
    re-raised so DRF's own exception handler converts them to the right
    4xx status. Without this, `raise PermissionDenied("...")` from inside
    a decorated view would become a 500.
    """

    def decorator(func):
        @wraps(func)
        def wrapper(self, request, *args, **kwargs):
            try:
                return func(self, request, *args, **kwargs)
            except (APIException, Http404):
                # Let DRF / Django's own handlers produce the right 4xx.
                raise
            except BaseCustomException as e:
                logger.warning(f"Custom exception in {func.__name__}: {str(e)}")
                return ResponseBuilder.error(
                    message=e.message, error_code=e.error_code, error_details=e.details
                ).to_response()
            except Exception as e:
                logger.error(f"Unexpected error in {func.__name__}: {str(e)}")
                return ResponseBuilder.error(
                    message=error_message,
                    error_code=ErrorCodes.INTERNAL_SERVER_ERROR,
                    error_details={"error": str(e)},
                ).to_response()

        return wrapper

    return decorator


def log_api_call(log_level: str = "INFO"):
    """
    Decorator to log API calls
    """

    def decorator(func):
        @wraps(func)
        def wrapper(self, request, *args, **kwargs):
            log_method = getattr(logger, log_level.lower())
            log_method(
                f"API call: {request.method} {request.path}",
                extra={
                    "user": str(request.user) if hasattr(request, "user") else None,
                    "view": self.__class__.__name__,
                    "method": func.__name__,
                },
            )

            response = func(self, request, *args, **kwargs)

            log_method(
                f"API response: {response.status_code} for {request.method} {request.path}",
                extra={
                    "status_code": response.status_code,
                    "user": str(request.user) if hasattr(request, "user") else None,
                },
            )

            return response

        return wrapper

    return decorator


def validate_request_data(required_fields: list = None, optional_fields: list = None):
    """
    Decorator to validate request data
    """

    def decorator(func):
        @wraps(func)
        def wrapper(self, request, *args, **kwargs):
            data = request.data if hasattr(request, "data") else {}

            # Check required fields
            if required_fields:
                missing_fields = [
                    field for field in required_fields if field not in data
                ]
                if missing_fields:
                    return ResponseBuilder.validation_error(
                        message="Missing required fields",
                        error_details={"missing_fields": missing_fields},
                    ).to_response()

            # Check for unexpected fields
            if required_fields or optional_fields:
                allowed_fields = set(required_fields or []) | set(optional_fields or [])
                unexpected_fields = [
                    field for field in data.keys() if field not in allowed_fields
                ]
                if unexpected_fields:
                    return ResponseBuilder.validation_error(
                        message="Unexpected fields in request",
                        error_details={"unexpected_fields": unexpected_fields},
                    ).to_response()

            return func(self, request, *args, **kwargs)

        return wrapper

    return decorator
