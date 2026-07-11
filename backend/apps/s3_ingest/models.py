"""S3Import — sidecar to FileUpload that records the (bucket, key, etag)
that produced it, so re-imports are idempotent on (project, bucket, key,
etag).

The composite unique constraint is the load-bearing thing here: a second
import of the same object (same etag) returns the existing FileUpload,
while a re-import after the customer overwrote the file (new etag)
creates a fresh row.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class S3Import(models.Model):
    file_upload = models.OneToOneField(
        "lqa.FileUpload",
        on_delete=models.CASCADE,
        related_name="s3_import",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="s3_imports",
        db_index=True,
    )

    bucket = models.CharField(max_length=255)
    # AWS S3 keys can be up to 1024 bytes; we mirror that as a CharField
    # max_length so the FE's "you exceeded" message can come from us
    # rather than from a DB integrity error.
    key = models.CharField(max_length=1024)
    # AWS returns ETags wrapped in double quotes; we strip those at write
    # time, so the stored value is a bare hex string (or hex-dash-N for
    # multipart uploads).
    etag = models.CharField(max_length=64)
    region = models.CharField(max_length=32)

    imported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="s3_imports",
    )
    imported_at = models.DateTimeField(auto_now_add=True)

    error_detail = models.JSONField(
        null=True,
        blank=True,
        help_text=(
            "Populated when the download or parse fails terminally. "
            "Shape: {code, message}. Null while pending or on success."
        ),
    )

    class Meta:
        unique_together = [("project", "bucket", "key", "etag")]
        indexes = [models.Index(fields=["project", "bucket", "key"])]
        ordering = ("-imported_at",)

    def __str__(self) -> str:
        return f"s3://{self.bucket}/{self.key} (project={self.project_id})"
