from rest_framework.throttling import SimpleRateThrottle

from apps.mqm_audible_apis.models import ApiKey


class ApiKeyRateThrottle(SimpleRateThrottle):
    """
    Per-key, per-minute throttle backed by Django cache (Redis).

    Only fires for ApiKey-authenticated requests. Internal JWT requests
    are exempt (returns None from get_cache_key → DRF skips throttling).

    Each key carries its own `rate_limit_per_minute`, so we override `parse_rate`
    to read from the key rather than DRF settings.
    """

    scope = "external_api_key"

    def get_cache_key(self, request, view):
        if not isinstance(request.auth, ApiKey):
            return None
        return f"throttle_external_api_key_{request.auth.key_id}"

    def get_rate(self):
        # Default; overridden per-request in allow_request.
        return "60/min"

    def parse_rate(self, rate):
        # Default rate when called from base class init. Real per-key rate
        # is computed in allow_request.
        return (60, 60)

    def allow_request(self, request, view):
        if not isinstance(request.auth, ApiKey):
            return True

        per_minute = max(1, int(request.auth.rate_limit_per_minute or 60))
        self.num_requests = per_minute
        self.duration = 60

        self.key = self.get_cache_key(request, view)
        if self.key is None:
            return True

        self.history = self.cache.get(self.key, [])
        self.now = self.timer()

        while self.history and self.history[-1] <= self.now - self.duration:
            self.history.pop()

        if len(self.history) >= self.num_requests:
            return self.throttle_failure()
        return self.throttle_success()
