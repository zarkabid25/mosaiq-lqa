"""Celery transport for the s3_ingest worker side.

The task is a thin wrapper around ``services.ingest.execute_import``;
all business logic lives in the service so it stays testable without a
running broker. Autoretry on ``BucketUpstreamError`` because that's the
class of failure that may resolve on its own (transient AWS 5xx, network
hiccup); permanent failures (NoSuchKey, parse failure) are written to
``S3Import.error_detail`` inside the service and never re-raise.
"""

from __future__ import annotations

import logging

from celery import shared_task

from apps.s3_ingest.exceptions import BucketUpstreamError

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    queue="default",
    autoretry_for=(BucketUpstreamError,),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=4,
)
def import_s3_object(self, file_upload_id: int) -> None:
    """Download + parse a single queued S3 import."""
    # Lazy import keeps Celery autodiscovery fast and avoids the import
    # cycle between tasks.py and services/ingest.py.
    from apps.s3_ingest.services.ingest import execute_import

    logger.info(
        "s3 ingest task starting: file_upload_id=%s attempt=%s",
        file_upload_id, self.request.retries + 1,
    )
    execute_import(file_upload_id)
