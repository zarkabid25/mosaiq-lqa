"""Read-only provenance queries for S3-imported files.

A ``FileUpload`` created through the S3 import flow gets an ``S3Import``
sidecar row (OneToOne). The presence of that row is the single source of
truth for "did this file come from S3 or a normal upload" — no extra
column on FileUpload/Job is needed.
"""

from apps.s3_ingest.models import S3Import


def file_source_kind(file_upload_id) -> str:
    """Return ``"s3"`` if the FileUpload was created via S3 import, else ``"upload"``.

    Safe on ``None`` (jobs without a file resolve to ``"upload"``).
    """
    if file_upload_id and S3Import.objects.filter(file_upload_id=file_upload_id).exists():
        return "s3"
    return "upload"
