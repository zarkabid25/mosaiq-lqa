from functools import wraps
from apps.common.utils.response_cache import response_cache
from apps.common.utils.response import StandardResponse


def cache_response(ttl: int = 300, cache_key_params: list = None):
    """
    Decorator to cache API responses
    """

    def decorator(func):
        @wraps(func)
        def wrapper(self, request, *args, **kwargs):
            # Generate cache parameters
            cache_params = {}
            if cache_key_params:
                for param in cache_key_params:
                    if param in kwargs:
                        cache_params[param] = kwargs[param]

            # Try to get cached response
            cached_response = response_cache.get_cached_response(
                request, f"{self.__class__.__name__}.{func.__name__}", cache_params
            )

            if cached_response:
                return cached_response.to_response()

            # Execute original function
            response = func(self, request, *args, **kwargs)

            # Cache the response if it's successful
            if (
                hasattr(response, "data")
                and isinstance(response.data, dict)
                and response.data.get("status") == "success"
            ):

                # Convert DRF Response to StandardResponse for caching
                standard_response = StandardResponse(
                    data=response.data.get("data"),
                    message=response.data.get("message"),
                    status_code=response.status_code,
                    response_status=response.data.get("status"),
                    meta=response.data.get("meta", {}),
                )

                response_cache.cache_response(
                    request,
                    f"{self.__class__.__name__}.{func.__name__}",
                    standard_response,
                    ttl,
                    cache_params,
                )

            return response

        return wrapper

    return decorator
