class ResponseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Skip middleware for non-API paths and Swagger/static paths
        if any(
            [
                not request.path.startswith("/api/"),
                request.path.startswith("/swagger/"),
                request.path.startswith("/redoc/"),
                request.path.startswith("/static/"),
                request.path.startswith("/admin/"),
                request.path.endswith(".json"),
                request.path.endswith(".yaml"),
                request.path.endswith(".js"),
                request.path.endswith(".css"),
                request.path.endswith(".png"),
                request.path.endswith(".ico"),
            ]
        ):
            response = self.get_response(request)
            return response

        response = self.get_response(request)

        # Don't wrap the response if it's already wrapped
        if hasattr(response, "data") and isinstance(response.data, dict):
            if all(key in response.data for key in ["success", "message", "data"]):
                return response

        # Only wrap JSON responses
        if "application/json" in response.get("Content-Type", ""):
            try:
                data = response.data if hasattr(response, "data") else response.content
                wrapped_data = {
                    "success": 200 <= response.status_code < 300,
                    "message": (
                        "Success" if 200 <= response.status_code < 300 else "Error"
                    ),
                    "data": data,
                    "status_code": response.status_code,
                }
                response.data = wrapped_data
                response._is_rendered = False
                response.render()
            except Exception:
                pass

        return response


class StandardResponseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)
