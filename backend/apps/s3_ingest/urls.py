from django.urls import path

from apps.s3_ingest.views import (
    S3ImportStatusView,
    S3ImportView,
    S3ListView,
)


app_name = "s3_ingest"

urlpatterns = [
    path(
        "projects/<int:project_id>/s3/list/",
        S3ListView.as_view(),
        name="s3-list",
    ),
    path(
        "projects/<int:project_id>/s3/import/",
        S3ImportView.as_view(),
        name="s3-import",
    ),
    path(
        "projects/<int:project_id>/s3/imports/<int:file_upload_id>/status/",
        S3ImportStatusView.as_view(),
        name="s3-import-status",
    ),
]
