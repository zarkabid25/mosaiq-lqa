from django.urls import path

from apps.authentication.views import (
    CookieTokenObtainPairView,
    CookieTokenRefreshView,
    LogoutView,
    ForgotPasswordUnifiedAPIView,
    ResetPasswordUnifiedAPIView,
    MicrosoftLoginInitAPIView,
    MicrosoftLoginCallbackAPIView,
)

app_name = "authentication"

urlpatterns = [
    path("ms/login/", MicrosoftLoginInitAPIView.as_view(), name="ms-login-init"),
    path(
        "ms/callback", MicrosoftLoginCallbackAPIView.as_view(), name="ms-login-callback"
    ),
    path("token/", CookieTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", CookieTokenRefreshView.as_view(), name="token_refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("forgot/", ForgotPasswordUnifiedAPIView.as_view(), name="password-forgot"),
    path("reset/", ResetPasswordUnifiedAPIView.as_view(), name="password-reset"),
]
