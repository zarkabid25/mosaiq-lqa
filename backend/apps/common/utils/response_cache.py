import redis
import json
import hashlib
from django.conf import settings
from django.core.cache import cache
from typing import Any, Optional
from apps.common.utils.response import StandardResponse, ResponseBuilder


class ResponseCacheManager:
    """
    Redis-based response caching for scalability
    """

    def __init__(self):
        self.redis_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            decode_responses=True,
        )
        self.default_ttl = getattr(settings, "RESPONSE_CACHE_TTL", 300)  # 5 minutes

    def _generate_cache_key(self, request, view_name: str, params: dict = None) -> str:
        """Generate cache key based on request parameters"""
        key_parts = [
            view_name,
            request.method,
            request.path,
            (
                str(request.user.id)
                if hasattr(request, "user") and request.user.is_authenticated
                else "anonymous"
            ),
        ]

        if params:
            key_parts.append(json.dumps(params, sort_keys=True))

        if request.GET:
            key_parts.append(request.GET.urlencode())

        key_string = "|".join(key_parts)
        return f"response_cache:{hashlib.md5(key_string.encode()).hexdigest()}"

    def get_cached_response(
        self, request, view_name: str, params: dict = None
    ) -> Optional[StandardResponse]:
        """Get cached response if available"""
        cache_key = self._generate_cache_key(request, view_name, params)

        try:
            cached_data = self.redis_client.get(cache_key)
            if cached_data:
                data = json.loads(cached_data)
                return StandardResponse(
                    data=data.get("data"),
                    message=data.get("message"),
                    status_code=data.get("status_code", 200),
                    response_status=data.get("response_status", "success"),
                    meta=data.get("meta", {}),
                )
        except Exception as e:
            # Log error but don't fail the request
            import logging

            logger = logging.getLogger("apps.common.cache")
            logger.error(f"Cache retrieval error: {str(e)}")

        return None

    def cache_response(
        self,
        request,
        view_name: str,
        response: StandardResponse,
        ttl: int = None,
        params: dict = None,
    ):
        """Cache response for future requests"""
        cache_key = self._generate_cache_key(request, view_name, params)
        ttl = ttl or self.default_ttl

        try:
            cache_data = {
                "data": response.data,
                "message": response.message,
                "status_code": response.status_code,
                "response_status": response.response_status,
                "meta": response.meta,
            }

            self.redis_client.setex(cache_key, ttl, json.dumps(cache_data, default=str))
        except Exception as e:
            # Log error but don't fail the request
            import logging

            logger = logging.getLogger("apps.common.cache")
            logger.error(f"Cache storage error: {str(e)}")

    def invalidate_cache_pattern(self, pattern: str):
        """Invalidate cache entries matching pattern"""
        try:
            keys = self.redis_client.keys(f"response_cache:*{pattern}*")
            if keys:
                self.redis_client.delete(*keys)
        except Exception as e:
            import logging

            logger = logging.getLogger("apps.common.cache")
            logger.error(f"Cache invalidation error: {str(e)}")


# Global cache manager instance
response_cache = ResponseCacheManager()
