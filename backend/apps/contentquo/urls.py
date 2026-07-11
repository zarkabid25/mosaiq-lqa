"""
URL conf for the ContentQuo public API.

Mounted at ``/api/contentquo/`` in ``config/urls.py``. Callers exchange an
issued key+secret at ``/auth/token/`` for a bearer JWT, then carry
``Authorization: Bearer <token>`` on every other call.

See ``ContentQuo/DESIGN-contentquo-app.md`` §7 for the endpoint contracts.
"""
from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views
from .access_token_views import AccessTokenViewSet
from .auth import TokenObtainView

app_name = "contentquo"

# Internal admin surface (admin/PM JWT) for issuing + managing the ApiKey
# credentials handed to ContentQuo. ViewSet actions, not bespoke endpoints:
#   GET/POST  /api/contentquo/access-tokens/
#   PATCH/DELETE /api/contentquo/access-tokens/<pk>/
router = SimpleRouter()
router.register(r"access-tokens", AccessTokenViewSet, basename="access-token")

urlpatterns = [
    path("health/", views.ContentQuoHealthView.as_view(), name="health"),
    # Mutual auth: key+secret -> short-lived bearer JWT.
    path("auth/token/", TokenObtainView.as_view(), name="auth_token"),
    # Ingest a segment array -> file_upload_id.
    path("upload-json-file/", views.UploadJsonFileView.as_view(), name="upload_json_file"),
    # Start an LQA review for an uploaded batch -> job_id.
    path("review/start/", views.ReviewStartView.as_view(), name="review_start"),
    # Poll a review's status.
    path("jobs/<str:job_id>/status/", views.JobStatusView.as_view(), name="job_status"),
    # Download the MQM-scored output JSON.
    path("output-file/<str:output_file_id>/", views.OutputFileView.as_view(), name="output_file"),
] + router.urls
