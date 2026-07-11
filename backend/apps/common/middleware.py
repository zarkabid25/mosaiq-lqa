import json
import uuid
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
from django.conf import settings


class StandardResponseMiddleware(MiddlewareMixin):
    """
    Middleware to standardize API responses
    """

    def process_request(self, request):
        # Generate request ID for tracking
        request.request_id = str(uuid.uuid4())
        return None

    def process_response(self, request, response):
        # Only process JSON responses
        if not hasattr(response, "content") or not response.content:
            return response

        try:
            # Check if response is already JSON
            if response.get("Content-Type", "").startswith("application/json"):
                return response

            # For non-JSON responses, wrap in standard format
            if response.status_code >= 400:
                # Error response
                data = {
                    "success": False,
                    "message": response.reason_phrase,
                    "data": None,
                    "request_id": getattr(request, "request_id", None),
                    "status_code": response.status_code,
                }
            else:
                # Success response
                data = {
                    "success": True,
                    "message": "Success",
                    "data": (
                        response.content.decode()
                        if hasattr(response, "content")
                        else None
                    ),
                    "request_id": getattr(request, "request_id", None),
                    "status_code": response.status_code,
                }

            return JsonResponse(data, status=response.status_code)

        except Exception as e:
            # If there's an error processing the response, return original
            return response


class ResponseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # Add custom logic here (e.g., modifying the response)
        return response
