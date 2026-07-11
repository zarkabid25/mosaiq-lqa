from apps.common.utils.response import ErrorCodes


class BaseCustomException(Exception):
    """Base exception class for custom exceptions"""

    def __init__(self, message: str, error_code: str = None, details: dict = None):
        self.message = message
        self.error_code = error_code or ErrorCodes.INTERNAL_SERVER_ERROR
        self.details = details or {}
        super().__init__(self.message)


class ValidationException(BaseCustomException):
    """Exception for validation errors"""

    def __init__(self, message: str, details: dict = None):
        super().__init__(message, ErrorCodes.VALIDATION_ERROR, details)


class BusinessLogicException(BaseCustomException):
    """Exception for business logic errors"""

    def __init__(self, message: str, error_code: str, details: dict = None):
        super().__init__(message, error_code, details)


class ExternalServiceException(BaseCustomException):
    """Exception for external service errors"""

    def __init__(self, message: str, service_name: str, details: dict = None):
        error_details = {"service": service_name}
        if details:
            error_details.update(details)
        super().__init__(message, ErrorCodes.EXTERNAL_SERVICE_ERROR, error_details)


class InsufficientCreditsException(BaseCustomException):
    """Exception for insufficient credits"""

    def __init__(self, message: str = "Insufficient credits", details: dict = None):
        super().__init__(message, ErrorCodes.INSUFFICIENT_CREDITS, details)


class JobProcessingException(BaseCustomException):
    """Exception for job processing errors"""

    def __init__(self, message: str, job_id: str = None, details: dict = None):
        error_details = {"job_id": job_id} if job_id else {}
        if details:
            error_details.update(details)
        super().__init__(message, ErrorCodes.JOB_PROCESSING_ERROR, error_details)
