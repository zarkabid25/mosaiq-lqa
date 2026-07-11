"""QuerySet/Manager for audible_s3 models.

Keeps the idempotency lookup (the AC7 dedupe key) in one named place so
the ingest service never reconstructs the filter inline.
"""

from __future__ import annotations

from django.db import models


class AudibleS3ObjectQuerySet(models.QuerySet):
    def for_identity(
        self,
        *,
        bucket: str,
        s3_key: str,
        etag: str,
        s3_version_id: str = "",
    ) -> "AudibleS3ObjectQuerySet":
        """The idempotency key: (bucket, s3_key, etag, s3_version_id).

        ``s3_version_id`` is normalized to "" so an unversioned re-delivery
        of the same (key, etag) dedupes against the existing row — a NULL
        here would not (NULL != NULL in SQL).
        """
        return self.filter(
            bucket=bucket,
            s3_key=s3_key,
            etag=etag,
            s3_version_id=s3_version_id or "",
        )

    def ingested(self) -> "AudibleS3ObjectQuerySet":
        return self.filter(state=self.model.State.INGESTED)
