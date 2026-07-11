"""Read-only lookups linking a job's source file to its audible_s3 record.

When MAH ingests a source object via ``POST /deliveries/ingest`` it gets an
``AudibleS3Object`` keyed by ``(bucket, s3_key, etag)``. When the same object is
later brought into a job through ``s3_ingest``, the resulting ``FileUpload``
carries an ``S3Import`` sidecar recording the same ``(bucket, key, etag)``. We
correlate the two server-side on that triple — both apps store the
quote-stripped ETag from the shared ``apps.common.aws.s3.head_object``, so the
values line up.
"""

from __future__ import annotations

from apps.audible_s3.models import AudibleS3Object
from apps.s3_ingest.models import S3Import


def delivery_object_id_for_file(file_upload_id) -> str | None:
    """Resolve a job's source FileUpload to its audible_s3 ingest id, or ``None``.

    Returns ``None`` for direct (non-S3) uploads and for S3 imports that have no
    matching audible_s3 ingest record (e.g. a different bucket/key than the
    Audible inbound object). Picks the most-recent match when several object
    versions share the same ``(bucket, key, etag)``.
    """
    if not file_upload_id:
        return None
    coords = (
        S3Import.objects
        .filter(file_upload_id=file_upload_id)
        .values("bucket", "key", "etag")
        .first()
    )
    if not coords:
        return None
    return (
        AudibleS3Object.objects
        .filter(bucket=coords["bucket"], s3_key=coords["key"], etag=coords["etag"])
        .order_by("-created_at")
        .values_list("uuid", flat=True)
        .first()
    )
