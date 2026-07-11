"""
Token-exchange authentication for the ContentQuo public API.

The agreed flow (sequence diagram) is a mutual handshake: ContentQuo POSTs its
issued ``(key, secret)`` to ``/auth/token/`` and receives a short-lived bearer
JWT, then carries ``Authorization: Bearer <token>`` on every other call.

Credentials reuse the ``apps.mqm_audible_apis.ApiKey`` store (Fernet-encrypted
secret, scopes, tenancy, rate limit). The minted token is a SimpleJWT
``AccessToken`` carrying ``api_key_id`` + a ``token_use="contentquo"`` claim so
it cannot be replayed against internal user endpoints (which key off
``user_id``). On each request ``ContentQuoJWTAuthentication`` decodes the token,
re-loads the ``ApiKey``, and returns ``(ApiKeyPrincipal, ApiKey)`` — so the
existing scope-permission + per-key throttle compose unchanged.
"""
from datetime import timedelta
import hmac

from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status as http_status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from apps.mqm_audible_apis.authentication import ApiKeyPrincipal
from apps.mqm_audible_apis.models import ApiKey

from .serializers import TokenObtainRequestSerializer, error_response

CONTENTQUO_TOKEN_USE = "contentquo"
ACCESS_TTL = timedelta(hours=1)
SWAGGER_TAG = "ContentQuo (Public API)"


def mint_access_token(api_key: ApiKey) -> str:
    """Mint a 1-hour ContentQuo bearer token bound to ``api_key``."""
    token = AccessToken()
    token.set_exp(lifetime=ACCESS_TTL)
    token["api_key_id"] = api_key.id
    token["token_use"] = CONTENTQUO_TOKEN_USE
    return str(token)


class TokenObtainView(APIView):
    """``POST /api/contentquo/auth/token/`` — exchange key+secret for a token."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="contentquo_auth_token",
        operation_summary="Exchange an issued key+secret for a bearer token",
        operation_description=(
            "Mutual authentication. POST the key+secret issued by the Aurix "
            "team; receive a short-lived (1h) bearer JWT. Send it as "
            "`Authorization: Bearer <access_token>` on every other endpoint."
        ),
        request_body=TokenObtainRequestSerializer,
        responses={
            200: openapi.Response(
                description="Token issued",
                examples={
                    "application/json": {
                        "access_token": "<jwt>",
                        "token_type": "bearer",
                        "expires_in": 3600,
                    }
                },
            ),
            400: "INVALID_REQUEST_BODY",
            401: "INVALID_CREDENTIALS",
        },
        tags=[SWAGGER_TAG],
        security=[],
    )
    def post(self, request):
        ser = TokenObtainRequestSerializer(data=request.data)
        if not ser.is_valid():
            return error_response(
                "INVALID_REQUEST_BODY",
                "Both 'key' and 'secret' are required.",
                http_status.HTTP_400_BAD_REQUEST,
                request=request,
                details=ser.errors,
            )

        key = ser.validated_data["key"]
        secret = ser.validated_data["secret"]

        try:
            api_key = ApiKey.objects.get(
                key_id=key, is_active=True, revoked_at__isnull=True
            )
        except ApiKey.DoesNotExist:
            return error_response(
                "INVALID_CREDENTIALS",
                "Unknown or revoked key.",
                http_status.HTTP_401_UNAUTHORIZED,
                request=request,
            )

        stored = api_key.secret  # decrypts on demand; None on decrypt failure
        if not stored or not hmac.compare_digest(stored, secret):
            return error_response(
                "INVALID_CREDENTIALS",
                "Invalid key or secret.",
                http_status.HTTP_401_UNAUTHORIZED,
                request=request,
            )

        return Response(
            {
                "access_token": mint_access_token(api_key),
                "token_type": "bearer",
                "expires_in": int(ACCESS_TTL.total_seconds()),
            }
        )


class ContentQuoJWTAuthentication(BaseAuthentication):
    """Validate the ContentQuo bearer token and resolve it to its ``ApiKey``."""

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None  # no bearer token -> permission layer denies (401)

        raw = header.split(" ", 1)[1].strip()
        try:
            token = AccessToken(raw)
        except TokenError:
            raise AuthenticationFailed("Invalid or expired token.")

        if token.get("token_use") != CONTENTQUO_TOKEN_USE:
            raise AuthenticationFailed("Token is not valid for the ContentQuo API.")

        try:
            api_key = ApiKey.objects.get(
                id=token.get("api_key_id"), is_active=True, revoked_at__isnull=True
            )
        except ApiKey.DoesNotExist:
            raise AuthenticationFailed("API key is unknown or revoked.")

        return (ApiKeyPrincipal(api_key), api_key)

    def authenticate_header(self, request):
        # Presence of this header makes DRF return 401 (not 403) on auth failure.
        return "Bearer"
