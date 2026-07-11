import logging

from django.utils import timezone
from rest_framework import authentication, exceptions

from apps.mqm_audible_apis.models import ApiKey
from apps.mqm_audible_apis.services import (
    build_string_to_sign,
    claim_nonce_v1,
    decode_master_secret_v1,
    parse_iso_timestamp,
    timestamp_within_skew,
    timestamp_within_skew_v1,
    verify_signature,
    verify_signature_v1,
)


logger = logging.getLogger("apps.mqm_audible_apis.access")


HEADER_KEY_ID = "HTTP_X_API_KEY"
HEADER_TIMESTAMP = "HTTP_X_TIMESTAMP"
HEADER_SIGNATURE = "HTTP_X_SIGNATURE"
HEADER_NONCE = "HTTP_X_NONCE"   # MAH-v1 only — its presence selects the new scheme


class ApiKeyPrincipal:
    """
    Stand-in for `request.user` when the request is authenticated by an ApiKey.

    DRF requires `request.user` to expose `is_authenticated`. We use this
    lightweight object instead of binding to a real User row — the API key
    represents a service account, not a person.

    No `client_id` attribute by design. A partner key may permit many
    clients; views must call `permits(client_id)` against the requested
    tenant. Use the `apps.mqm_audible_apis.utils.requested_client_id(request)`
    helper to extract the requested tenant from the URL/query/body.
    """

    is_external = True
    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False
    is_active = True

    def __init__(self, api_key: ApiKey):
        self.api_key = api_key
        self.id = f"apikey:{api_key.key_id}"
        self.pk = self.id

    def __str__(self) -> str:
        return self.id

    def has_scope(self, scope: str) -> bool:
        return self.api_key.has_scope(scope)

    def permits(self, client_id: int | None) -> bool:
        return self.api_key.permits(client_id)

    def accessible_client_ids(self) -> set[int] | None:
        return self.api_key.accessible_client_ids()


class ApiKeyAuthentication(authentication.BaseAuthentication):
    """
    Header-salted HMAC authentication for external consumers.

    Wire contract:
        X-API-Key:    public key id
        X-Timestamp:  ISO-8601 UTC, e.g. "2026-05-14T12:34:56.789Z"
        X-Signature:  hex(HMAC-SHA256(secret,
                          f"{METHOD}\\n{full_path}\\n{timestamp}\\n{sha256_hex(body)}"))

    On success returns (ApiKeyPrincipal, ApiKey instance) so views can
    branch on `isinstance(request.auth, ApiKey)` (preferred) or
    `getattr(request.user, 'is_external', False)`.

    Returning None (vs raising) lets the next auth class in
    DEFAULT_AUTHENTICATION_CLASSES try when the X-API-Key header is absent —
    that way internal JWT users are unaffected.
    """

    def authenticate(self, request):
        key_id = request.META.get(HEADER_KEY_ID)
        if not key_id:
            # No X-API-Key → let next auth class (JWT) try.
            return None

        # Dispatch by presence of X-Nonce: present → MAH-v1, absent → legacy.
        # Both schemes use X-API-Key + X-Timestamp + X-Signature; only MAH-v1
        # adds the X-Nonce header for replay protection. This keeps the
        # legacy scheme working while partners migrate.
        nonce = request.META.get(HEADER_NONCE)
        if nonce:
            return self._authenticate_mah_v1(request, key_id, nonce)
        return self._authenticate_legacy(request, key_id)

    # ------------------------------------------------------------------ #
    # MAH-v1 (HKDF-SHA256 + HMAC-SHA256 + nonce + Unix-second timestamp) #
    # ------------------------------------------------------------------ #

    def _authenticate_mah_v1(self, request, key_id: str, nonce: str):
        timestamp = request.META.get(HEADER_TIMESTAMP)
        signature = request.META.get(HEADER_SIGNATURE)
        if not timestamp or not signature:
            raise exceptions.AuthenticationFailed(
                "Missing X-Timestamp or X-Signature header."
            )

        # Quick shape check on nonce so we don't store garbage. 32-char hex.
        if len(nonce) != 32 or not all(c in "0123456789abcdef" for c in nonce):
            raise exceptions.AuthenticationFailed(
                "X-Nonce must be 32 lowercase hex chars."
            )

        if not timestamp_within_skew_v1(timestamp):
            raise exceptions.AuthenticationFailed(
                "X-Timestamp outside acceptable skew window."
            )

        try:
            api_key = ApiKey.objects.select_related("client").get(
                key_id=key_id, is_active=True,
            )
        except ApiKey.DoesNotExist:
            raise exceptions.AuthenticationFailed("Unknown or revoked API key.")

        secret_b64 = api_key.secret
        if not secret_b64:
            logger.error("ApiKey %s has unrecoverable encrypted_secret", key_id)
            raise exceptions.AuthenticationFailed("API key is misconfigured on the server.")

        try:
            master_secret = decode_master_secret_v1(secret_b64)
        except Exception:
            logger.error("ApiKey %s secret is not valid base64", key_id)
            raise exceptions.AuthenticationFailed("API key is misconfigured on the server.")

        body_bytes = request.body or b""
        ok = verify_signature_v1(
            master_secret=master_secret,
            key_id=key_id,
            timestamp=timestamp,
            nonce=nonce,
            method=request.method,
            path=request.get_full_path(),
            body_bytes=body_bytes,
            provided_signature=signature,
        )
        if not ok:
            raise exceptions.AuthenticationFailed("Invalid signature.")

        # Atomic replay-check: claim the (key_id, nonce) row. If the INSERT
        # fails on the unique constraint, the same nonce was already used
        # within the TTL window → replay → reject. This happens AFTER the
        # signature check so an invalid signature can't poison the nonce
        # cache.
        if not claim_nonce_v1(key_id=key_id, nonce=nonce):
            raise exceptions.AuthenticationFailed("Replay detected: X-Nonce already used.")

        self._touch_last_used(api_key, key_id)

        principal = ApiKeyPrincipal(api_key)
        logger.info(
            "external_api MAH-v1 auth ok key_id=%s client_id=%s path=%s nonce=%s",
            key_id, api_key.client_id, request.get_full_path(), nonce[:8],
        )
        return (principal, api_key)

    # ------------------------------------------------------------------ #
    # Legacy (ISO-8601 timestamp, HMAC over plain string, no nonce)      #
    # ------------------------------------------------------------------ #

    def _authenticate_legacy(self, request, key_id: str):
        timestamp = request.META.get(HEADER_TIMESTAMP)
        signature = request.META.get(HEADER_SIGNATURE)
        if not timestamp or not signature:
            raise exceptions.AuthenticationFailed("Missing X-Timestamp or X-Signature header.")

        ts = parse_iso_timestamp(timestamp)
        if ts is None:
            raise exceptions.AuthenticationFailed("X-Timestamp is not a valid ISO-8601 UTC timestamp.")
        if not timestamp_within_skew(ts):
            raise exceptions.AuthenticationFailed("X-Timestamp outside acceptable skew window.")

        try:
            api_key = ApiKey.objects.select_related("client").get(key_id=key_id, is_active=True)
        except ApiKey.DoesNotExist:
            raise exceptions.AuthenticationFailed("Unknown or revoked API key.")

        secret = api_key.secret
        if not secret:
            logger.error("ApiKey %s has unrecoverable encrypted_secret", key_id)
            raise exceptions.AuthenticationFailed("API key is misconfigured on the server.")

        body_bytes = request.body or b""
        string_to_sign = build_string_to_sign(
            method=request.method,
            full_path=request.get_full_path(),
            timestamp=timestamp,
            body_bytes=body_bytes,
        )

        if not verify_signature(secret, string_to_sign, signature):
            raise exceptions.AuthenticationFailed("Invalid signature.")

        self._touch_last_used(api_key, key_id)

        principal = ApiKeyPrincipal(api_key)
        logger.info(
            "external_api legacy auth ok key_id=%s client_id=%s path=%s",
            key_id, api_key.client_id, request.get_full_path(),
        )
        return (principal, api_key)

    # ------------------------------------------------------------------ #
    # Shared                                                             #
    # ------------------------------------------------------------------ #

    def _touch_last_used(self, api_key: ApiKey, key_id: str):
        """Best-effort last_used_at update — never fail the request on this."""
        try:
            ApiKey.objects.filter(pk=api_key.pk).update(last_used_at=timezone.now())
        except Exception:
            logger.warning("Failed to update last_used_at for ApiKey %s", key_id, exc_info=True)

    def authenticate_header(self, request):
        return "HMAC"
