"""Bridge: register an ``AudibleS3Object`` for an Audible inbound file that
entered MosAIQ through another path (``s3_ingest``), so it gets a real
``delivery_object_id`` without a separate ``POST /deliveries/ingest`` call.

This is what makes the single "import from S3 → create job" flow produce a
populated ``delivery_object_id`` whenever the imported file lives in the
Audible inbound bucket — no manual two-step, no synthetic backfill.
"""

from __future__ import annotations

import logging
from typing import Optional

from django.conf import settings

from apps.audible_s3.models import AudibleS3Object
from apps.audible_s3.services.parsing import parse_filename
from apps.audible_s3.services.paths import split_inbound_key

logger = logging.getLogger(__name__)


def register_ingested_object(
    *, bucket: str, s3_key: str, etag: str,
    stored_ref: str = "", size: int = 0, content_type: str = "",
) -> Optional[AudibleS3Object]:
    """Get-or-create the ``AudibleS3Object`` for an Audible inbound file.

    Returns ``None`` (no-op) unless ``bucket`` is the configured Audible bucket
    AND ``s3_key`` parses as an Audible inbound object. Idempotent on the
    ``(bucket, s3_key, etag)`` identity the delivery matcher uses, so a
    re-import — or a later real ``ingest_key`` — reuses the same row instead of
    duplicating it.

    ``stored_ref`` should point at the already-downloaded bytes (the s3_ingest
    ``file_source``) so ``GET /deliveries/{id}/content`` can stream them; the
    outbound ``/outputs`` delivery only needs ``subfolder``/``filename``, which
    are parsed from the key.
    """
    if not bucket or bucket != getattr(settings, "AUDIBLE_AWS_BUCKET", ""):
        return None

    existing = AudibleS3Object.objects.filter(
        bucket=bucket, s3_key=s3_key, etag=etag,
    ).first()
    if existing is not None:
        return existing

    try:
        subfolder, filename = split_inbound_key(
            s3_key, settings.AUDIBLE_AWS_INBOUND_PREFIX,
        )
        parsed = parse_filename(filename)
    except Exception:  # noqa: BLE001 — not an Audible inbound file; skip
        return None

    obj = AudibleS3Object.objects.create(
        bucket=bucket,
        s3_key=s3_key,
        etag=etag,
        s3_version_id="",
        book_title=parsed.book_title,
        ulid=parsed.ulid,
        src_lang=parsed.src_lang,
        trg_lang=parsed.trg_lang,
        subfolder=subfolder,
        filename=filename,
        size=size or 0,
        content_type=content_type or "",
        stored_ref=stored_ref or "",
        state=AudibleS3Object.State.INGESTED,
        imported_by_key_id="s3_ingest",
    )
    logger.info(
        "audible_s3 registered via s3_ingest: obj=%s s3://%s/%s",
        obj.uuid, bucket, s3_key,
    )
    return obj
