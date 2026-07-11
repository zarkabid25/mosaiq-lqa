from functools import wraps
from master_app.utils.response import ResponseBuilder
import logging

logger = logging.getLogger("master_app.decorators")


def validate_client_registration(func):
    """
    Decorator to validate client registration data
    """

    @wraps(func)
    def wrapper(self, request, *args, **kwargs):
        # Check required fields
        # required_fields = ['email', 'password', 'confirm_password', 'first_name', 'last_name']
        # missing_fields = []
        required_fields = (
            ["email", "password", "first_name", "last_name", "display_name"],
        )
        missing_fields = []

        for field in required_fields:
            if field not in request.data or not request.data[field]:
                missing_fields.append(field)

        if missing_fields:
            return ResponseBuilder.validation_error(
                message="Missing required fields",
                error_details={"missing_fields": missing_fields},
            ).to_response()

        # Validate email format
        email = request.data.get("email", "").strip()
        if not email or "@" not in email:
            return ResponseBuilder.validation_error(
                message="Invalid email format",
                error_details={"email": "Please provide a valid email address"},
            ).to_response()

        # Validate password match
        password = request.data.get("password", "")
        confirm_password = request.data.get("confirm_password", "")

        if password != confirm_password:
            return ResponseBuilder.validation_error(
                message="Passwords do not match",
                error_details={"password": "Password and confirm password must match"},
            ).to_response()

        # Validate password strength
        if len(password) < 8:
            return ResponseBuilder.validation_error(
                message="Password too weak",
                error_details={
                    "password": "Password must be at least 8 characters long"
                },
            ).to_response()

        return func(self, request, *args, **kwargs)

    return wrapper
