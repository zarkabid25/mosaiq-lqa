import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status, permissions
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.authentication.serializers import CustomTokenObtainPairSerializer
from apps.clients.models import CustomerUser
from apps.users.models import CustomUser, ROLE_CHOICES

logger = logging.getLogger(__name__)
token_generator = PasswordResetTokenGenerator()


def _display_name(user, fallback_email: str) -> str:
    """Get display name for a user"""
    display_name = getattr(user, "display_name", None)
    if display_name:
        return display_name
    first_name = getattr(user, "first_name", None)
    last_name = getattr(user, "last_name", None)
    composite = (
        " ".join([p for p in [first_name, last_name] if p])
        if (first_name or last_name)
        else None
    )
    return composite or getattr(user, "full_name", None) or fallback_email



class CookieTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        if serializer.is_valid():
            remember_me = serializer.validated_data.get("remember_me", False)
            session_lifetime = timedelta(days=14) if remember_me else timedelta(hours=6)
            # Check if this is a client user
            if hasattr(serializer, "client_user") and serializer.client_user:
                # Handle client user token generation
                client_user = serializer.client_user

                # Create tokens manually for client user (use default lifetimes)
                refresh = RefreshToken()
                refresh.set_exp(lifetime=session_lifetime)
                refresh["email"] = client_user.email
                refresh["user_type"] = "client"
                refresh["role"] = "client"
                refresh["client_id"] = client_user.client.id
                refresh["client_name"] = client_user.client.name
                refresh["display_name"] = client_user.get_name()
                refresh["user_id"] = client_user.id

                access = refresh.access_token
                access["email"] = client_user.email
                access["user_type"] = "client"
                access["role"] = "client"
                access["client_id"] = client_user.client.id
                access["client_name"] = client_user.client.name
                access["display_name"] = client_user.get_name()
                access["user_id"] = client_user.id

                response_data = {
                    "access": str(access),
                    "refresh": str(refresh),
                    "user_info": {
                        "email": client_user.email,
                        "user_type": "client",
                        "role": "client",
                        "display_name": client_user.get_name(),
                        "client_id": client_user.client.id,
                        "client_name": client_user.client.name,
                    },
                }
            else:
                # Handle regular user token generation (standard JWT)
                user = serializer.user

                # Create refresh token (default lifetimes)
                refresh = serializer.get_token(user)
                refresh.set_exp(lifetime=session_lifetime)
                access = refresh.access_token

                # Ensure access token has the same structure
                access["user_id"] = user.id
                access["user_type"] = "regular"

                response_data = {
                    "access": str(access),
                    "refresh": str(refresh),
                    "user_info": {
                        "email": user.email,
                        "user_type": "regular",
                        "role": user.role,
                        "display_name": user.display_name,
                    },
                }

            # Set refresh token as HTTP-only cookie (default expiration)
            response = Response(response_data, status=status.HTTP_200_OK)
            response.set_cookie(
                key=settings.SIMPLE_JWT.get("AUTH_COOKIE", "refresh_token"),
                value=response_data["refresh"],
                httponly=settings.SIMPLE_JWT.get("AUTH_COOKIE_HTTP_ONLY", True),
                secure=settings.SIMPLE_JWT.get("AUTH_COOKIE_SECURE", False),
                samesite=settings.SIMPLE_JWT.get("AUTH_COOKIE_SAMESITE", "Lax"),
                path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/api/token/refresh/"),
                max_age=int(session_lifetime.total_seconds()),
            )

            return response
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class CookieTokenRefreshView(TokenRefreshView):
    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get("refresh_token")
        if not refresh_token:
            raise AuthenticationFailed("Refresh token not provided")

        request.data["refresh"] = refresh_token
        return super().post(request, *args, **kwargs)


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            refresh_token = request.COOKIES.get("refresh_token") or request.data.get(
                "refresh"
            )

            if not refresh_token:
                print("Refresh token not found in cookies or request data.")
                return Response(
                    {"error": "Refresh token not found in cookies or request data."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            token = RefreshToken(refresh_token)
            token.blacklist()

            response = Response({"detail": "Logged out"}, status=200)
            response.delete_cookie(
                "refresh_token",
                path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/api/token/refresh/"),
            )
            return response
        except KeyError:
            response = Response(
                {"error": "Invalid or expired token. Logged out anyway."},
                status=status.HTTP_200_OK,
            )
            response.delete_cookie(
                "refresh_token",
                path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/api/token/refresh/"),
                domain=settings.SIMPLE_JWT.get("AUTH_COOKIE_DOMAIN", None),
                samesite=settings.SIMPLE_JWT.get("AUTH_COOKIE_SAMESITE", "Lax"),
            )
            return response
        except TokenError:
            response = Response(
                {"error": "Invalid or expired token. Logged out anyway."},
                status=status.HTTP_200_OK,
            )
            response.delete_cookie(
                "refresh_token",
                path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/api/token/refresh/"),
                domain=settings.SIMPLE_JWT.get("AUTH_COOKIE_DOMAIN", None),
                samesite=settings.SIMPLE_JWT.get("AUTH_COOKIE_SAMESITE", "Lax"),
            )
            return response



class MicrosoftLoginInitAPIView(APIView):
    permission_classes = []  # Public endpoint

    def get(self, request):
        if not settings.AZURE_AD_CLIENT_ID or not settings.AZURE_AD_TENANT_ID:
            return Response(
                {"detail": "Microsoft login not configured"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        auth_url = (
            f"{settings.AZURE_AD_AUTHORITY}/oauth2/v2.0/authorize"
            f"?client_id={settings.AZURE_AD_CLIENT_ID}"
            f"&response_type=code"
            f"&redirect_uri={settings.AZURE_AD_REDIRECT_URI}"
            f"&response_mode=query"
            f"&scope={' '.join(settings.AZURE_AD_SCOPES)}"
        )
        return Response({"authorization_url": auth_url})


class MicrosoftLoginCallbackAPIView(APIView):
    permission_classes = []  # Public callback endpoint (called by Microsoft redirect)

    def get(self, request):
        # Lazy import to prevent ModuleNotFoundError during URL import if msal isn't installed yet
        try:
            from msal import ConfidentialClientApplication
        except Exception as e:
            return Response(
                {"detail": "Microsoft auth library not installed", "error": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        code = request.query_params.get("code")
        if not code:
            return Response(
                {"detail": "Missing authorization code"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        app = ConfidentialClientApplication(
            client_id=settings.AZURE_AD_CLIENT_ID,
            client_credential=settings.AZURE_AD_CLIENT_SECRET,
            authority=settings.AZURE_AD_AUTHORITY,
        )

        result = app.acquire_token_by_authorization_code(
            code=code,
            scopes=settings.AZURE_AD_SCOPES,
            redirect_uri=settings.AZURE_AD_REDIRECT_URI,
        )

        if "id_token_claims" not in result and "id_token" not in result:
            return Response(
                {
                    "detail": "Failed to authenticate with Microsoft",
                    "error": result.get("error_description"),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        claims = result.get("id_token_claims") or {}
        email = claims.get("preferred_username") or claims.get("email")
        if not email:
            return Response(
                {"detail": "Email not provided by Microsoft"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Determine role based on email domain
        domain = email.split("@")[-1].lower()
        default_role = (
            ROLE_CHOICES.PROJECT_MANAGER
            if domain == "argosmultilingual.com"
            else ROLE_CHOICES.LINGUISTIC
        )

        # Create or get user (for re-authentication)
        user, created = CustomUser.objects.get_or_create(
            email=email,
            defaults={
                "is_active": True,
                "date_joined": timezone.now(),
                "first_name": claims.get("given_name") or "",
                "last_name": claims.get("family_name") or "",
                "role": default_role,
            },
        )

        # For re-authentication: update user info and ensure active
        if not created:
            # Update user info from Microsoft claims
            updated = False
            if claims.get("given_name") and user.first_name != claims.get("given_name"):
                user.first_name = claims.get("given_name") or user.first_name
                updated = True
            if claims.get("family_name") and user.last_name != claims.get(
                "family_name"
            ):
                user.last_name = claims.get("family_name") or user.last_name
                updated = True
            if not user.is_active:
                user.is_active = True
                updated = True
            if updated:
                user.save()

        # Ensure PM role for argos domain (in case user existed before with different role)
        domain = email.split("@")[-1].lower()
        if (
            domain == "argosmultilingual.com"
            and user.role != ROLE_CHOICES.PROJECT_MANAGER
        ):
            user.role = ROLE_CHOICES.PROJECT_MANAGER
            user.save(update_fields=["role"])

        # Ensure user is saved to database
        user.save()

        # Issue our JWT
        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)

        # Set cookie if desired (following existing cookie approach)
        response = Response(
            {
                "access": access_token,
                "refresh": str(refresh),
                "email": user.email,
                "role": user.role,
                "user_id": user.id,
                "created": created,
                "message": (
                    "User created successfully"
                    if created
                    else "User authenticated successfully"
                ),
            }
        )
        response.set_cookie(
            key=settings.SIMPLE_JWT.get("AUTH_COOKIE", "refresh_token"),
            value=str(refresh),
            httponly=settings.SIMPLE_JWT.get("AUTH_COOKIE_HTTP_ONLY", True),
            secure=settings.SIMPLE_JWT.get("AUTH_COOKIE_SECURE", True),
            samesite=settings.SIMPLE_JWT.get("AUTH_COOKIE_SAMESITE", "None"),
            path=settings.SIMPLE_JWT.get("AUTH_COOKIE_PATH", "/api/token/refresh/"),
        )
        return response


# === Password Reset Views ===

class ForgotPasswordUnifiedAPIView(APIView):
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        tags=["Authentication"],
        operation_summary="Forgot Password",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["email"],
            properties={
                "email": openapi.Schema(type=openapi.TYPE_STRING, format="email")
            },
        ),
        responses={200: "Reset email sent", 404: "Email not found"},
    )
    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        if not email:
            return Response(
                {"error": "email is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Find user in either table
        user = CustomUser.objects.filter(email__iexact=email, is_active=True).first()
        user_type = "main"
        is_vendor = False
        if user:
            is_vendor = getattr(user, "role", "") == "linguist"
        else:
            user = CustomerUser.objects.filter(
                email__iexact=email, is_active=True
            ).first()
            user_type = "client" if user else None

        if not user:
            return Response(
                {"error": "User with this email does not exist"},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            token = token_generator.make_token(user)
            # Vendors get redirected to the vendor portal reset page
            if is_vendor:
                reset_url = f"https://mosaiq-lqa-vendor.argosmultilingual.com/vendor/reset-password?token={token}&type={user_type}"
            else:
                reset_url = f"{settings.FRONTEND_URL}/reset-password?token={token}&type={user_type}"

            from apps.authentication.tasks import send_password_reset_email
            send_password_reset_email.delay(
                user_name=_display_name(user, email),
                reset_url=reset_url,
                recipient_email=email,
            )

            return Response(
                {"message": "Reset email has been sent."}, status=status.HTTP_200_OK
            )
        except Exception as e:
            logger.exception(f"Failed to send unified password reset email to {email}: {str(e)}")
            return Response(
                {"error": "Failed to send reset email", "detail": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ResetPasswordUnifiedAPIView(APIView):
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        tags=["Authentication"],
        operation_summary="Reset Password",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["token", "password"],
            properties={
                "token": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Reset token from the password reset email",
                    example="cwz594-935075a0d4c2ecbd8fa16cb733a6925a",
                ),
                "password": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format="password",
                    minLength=8,
                    description="New password (minimum 8 characters)",
                    example="admin12346",
                ),
            },
        ),
        responses={200: "Password reset successful", 400: "Invalid token or input"},
    )
    def post(self, request):
        token = request.data.get("token")
        password = request.data.get("password")

        if not token or not password:
            return Response(
                {"error": "token and password are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(password) < 8:
            return Response(
                {"error": "Password must be at least 8 characters"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Find user by token - iterate through users to find the one with valid token
        # Try to find user in CustomUser table
        for user in CustomUser.objects.filter(is_active=True):
            if token_generator.check_token(user, token):
                user.set_password(password)
                user.save(update_fields=["password"])
                return Response(
                    {"message": "Password has been reset successfully"},
                    status=status.HTTP_200_OK,
                )

        # Try to find user in CustomerUser table
        for user in CustomerUser.objects.filter(is_active=True):
            if token_generator.check_token(user, token):
                user.set_password(password)
                user.save(update_fields=["password"])
                return Response(
                    {"message": "Password has been reset successfully"},
                    status=status.HTTP_200_OK,
                )

        return Response(
            {"error": "Invalid or expired token"}, status=status.HTTP_400_BAD_REQUEST
        )

