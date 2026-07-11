from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions

from apps.authentication.views import (
    CookieTokenObtainPairView,
    CookieTokenRefreshView,
    LogoutView,
    MicrosoftLoginInitAPIView,
    MicrosoftLoginCallbackAPIView,
    ForgotPasswordUnifiedAPIView,
    ResetPasswordUnifiedAPIView,
)

schema_view = get_schema_view(
    openapi.Info(
        title="MosAIQ LQA API",
        default_version="v1",
        description="API documentation for MosAIQ LQA Backend",
        terms_of_service="https://www.mosaiq.ai/terms/",
        contact=openapi.Contact(email="support@mosaiq.ai"),
        license=openapi.License(name="Proprietary"),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)

# Main URL patterns
urlpatterns = [
    # Admin interface
    # path("admin/", admin.site.urls),
    # Swagger UI - place these first
    path(
        "swagger<format>/", schema_view.without_ui(cache_timeout=0), name="schema-json"
    ),
    path(
        "swagger/",
        schema_view.with_ui("swagger", cache_timeout=0),
        name="schema-swagger-ui",
    ),
    path("redoc/", schema_view.with_ui("redoc", cache_timeout=0), name="schema-redoc"),
    path("", RedirectView.as_view(url="/swagger/", permanent=False), name="index"),
    # Authentication endpoints
    path("api/token/", CookieTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", CookieTokenRefreshView.as_view(), name="token_refresh"),
    path("api/logout/", LogoutView.as_view(), name="logout"),
    path("api/password/forgot/", ForgotPasswordUnifiedAPIView.as_view(), name="forgot-password"),
    path("api/password/reset/", ResetPasswordUnifiedAPIView.as_view(), name="reset-password"),
    path("api/auth/microsoft/init/", MicrosoftLoginInitAPIView.as_view(), name="microsoft-login-init"),
    path("api/auth/microsoft/callback/", MicrosoftLoginCallbackAPIView.as_view(), name="microsoft-login-callback"),
    # API endpoints
    path("api/users/", include("apps.users.urls")),
    path("api/jobs/", include("apps.jobs.urls")),
    path("api/documents/", include("apps.documents.urls")),
    path("api/clients/", include("apps.clients.urls")),
    path("api/languages/", include("apps.languages.urls")),
    path("api/ai-providers/", include("apps.ai_providers.urls")),
    path("api/projects/", include("apps.projects.urls")),
    path("api/term-base/", include("apps.term_base.urls")),
    path("api/style-guide/", include("apps.style_guide.urls")),
    path("api/translation-memory/", include("apps.translation_memory.urls")),
    path("api/quality/", include("apps.quality.urls")),
    path("api/clients/<int:client_id>/taxonomy/", include("apps.taxonomy.urls")),
    path("api/lqa/", include("apps.lqa.urls")),
    path("api/vendors/", include("apps.vendors.urls")),
    # S3 bucket ingest. The two write endpoints (list, import) gate on
    # S3_INGEST_ENABLED; the status endpoint is read-only and always on
    # so the FE can keep polling rows queued before a flag flip.
    path("api/", include("apps.s3_ingest.urls")),
    # Audible S3 transport API (apps.audible_s3) — MosAIQ-owned S3 surface
    # exposed to the MQM-Audible consumer over HMAC ApiKey auth (audible:s3
    # scope). Files flow through MosAIQ; no presigned URLs.
    path("api/audible/s3/", include("apps.audible_s3.urls")),
    # External / partner API discovery endpoints. The actual resource
    # endpoints (Projects, Jobs, LQA) live under their normal /api/<app>/
    # routes; only true partner-only endpoints (e.g. clients discovery)
    # belong here.
    path("api/external/", include("apps.mqm_audible_apis.urls")),
    # M-Editor public API. All endpoints are unauthenticated (Phase 1
    # posture, per documents/mqm-editor/DESIGN-mqm-editor-app-phase-1.md).
    # Views explicitly opt out of DRF's default auth classes via
    # authentication_classes = [] + permission_classes = [AllowAny].
    path("api/m-editor/", include("apps.mqm_editor.urls")),
    # ContentQuo integration API. Token-authenticated (key+secret ->
    # bearer JWT at /auth/token/), unlike M-Editor's Phase-1 public posture.
    # ContentQuo calls upload -> review/start -> status -> output-file, and
    # M-LQA pushes a signed webhook on terminal state. Also hosts the internal
    # admin surface for issuing those credentials: ViewSet actions at
    # /api/contentquo/access-tokens/ (admin/PM JWT). See ContentQuo/ docs.
    path("api/contentquo/", include("apps.contentquo.urls")),
]

# Add static/media serving for development
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# Always serve media files (reports, uploads, etc.)
# When nginx is enabled, it handles /media/ directly; this is a fallback for non-nginx setups.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
