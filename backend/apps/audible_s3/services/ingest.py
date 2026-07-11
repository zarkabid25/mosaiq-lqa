"""Ingest orchestration: download a source object, store its bytes, record it.

The only place that knows about both S3 (via the gateway) and the DB
(``AudibleS3Object``). Idempotent on ``(bucket, key, etag, version)`` (AC7):
a re-delivery of an already-ingested object returns the existing row.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.files.base import File
from django.core.files.storage import default_storage
from django.utils import timezone

from apps.common.aws.exceptions import AwsError
from apps.audible_s3.exceptions import EmptyObject, MalformedFilename, SizeCapExceeded
from apps.audible_s3.models import AudibleS3Object
from apps.audible_s3.services import s3_gateway as gateway
from apps.audible_s3.services.parsing import FilenameParseError, parse_filename
from apps.audible_s3.services.paths import split_inbound_key

logger = logging.getLogger(__name__)


def ingest_key(*, key: str, key_id: str = "", provider=None) -> AudibleS3Object:
    """Ingest one inbound key. Raises typed ``AwsError`` subclasses on failure.

    Steps: prefix-escape guard + filename parse → head (etag/size/version) →
    zero-byte/size-cap checks → idempotency lookup/claim → stream-download to
    storage → flip state to INGESTED.
    """
    bucket = settings.AUDIBLE_AWS_BUCKET
    subfolder, filename = split_inbound_key(key, settings.AUDIBLE_AWS_INBOUND_PREFIX)
    try:
        parsed = parse_filename(filename)
    except FilenameParseError as exc:
        raise MalformedFilename(exc.message, details={"filename": filename}) from exc

    meta = gateway.head(key, provider=provider)
    if meta.size == 0:
        raise EmptyObject("Object is zero bytes.", details={"key": key})
    cap = settings.AUDIBLE_S3_MAX_FILE_SIZE_MB * 1024 * 1024
    if meta.size > cap:
        raise SizeCapExceeded(
            f"Object is {meta.size} bytes; cap is {cap}.",
            details={"size": meta.size, "cap_mb": settings.AUDIBLE_S3_MAX_FILE_SIZE_MB},
        )
    version_id = meta.version_id or ""

    obj, created = AudibleS3Object.objects.get_or_create(
        bucket=bucket,
        s3_key=key,
        etag=meta.etag,
        s3_version_id=version_id,
        defaults={
            "book_title": parsed.book_title,
            "ulid": parsed.ulid,
            "src_lang": parsed.src_lang,
            "trg_lang": parsed.trg_lang,
            "subfolder": subfolder,
            "filename": filename,
            "size": meta.size,
            "content_type": meta.content_type,
            "state": AudibleS3Object.State.PENDING,
            "imported_by_key_id": key_id,
        },
    )
    if not created and obj.state == AudibleS3Object.State.INGESTED:
        return obj  # deduped (AC7)

    try:
        stored_ref = _download_to_storage(key, filename, cap, provider)
    except AwsError as exc:
        obj.state = AudibleS3Object.State.FAILED
        obj.error_detail = {"code": exc.code, "message": exc.message}
        obj.save(update_fields=["state", "error_detail", "updated_at"])
        raise

    obj.stored_ref = stored_ref
    obj.size = meta.size
    obj.content_type = meta.content_type
    obj.state = AudibleS3Object.State.INGESTED
    obj.downloaded_at = timezone.now()
    obj.error_detail = None
    obj.save()
    logger.info("audible_s3 ingested: obj=%s s3://%s/%s", obj.uuid, bucket, key)
    return obj


def open_stored(obj: AudibleS3Object):
    """Open the stored bytes for streaming back to the consumer."""
    return default_storage.open(obj.stored_ref, "rb")


def _download_to_storage(key: str, filename: str, cap_bytes: int, provider) -> str:
    """Stream the object to a tempfile (guarding the cap), then persist via
    Django storage. Returns the stored name.
    """
    tmp = tempfile.NamedTemporaryFile(suffix=Path(filename).suffix, delete=False)
    total = 0
    try:
        for chunk in gateway.stream(key, provider=provider):
            total += len(chunk)
            if total > cap_bytes:
                raise SizeCapExceeded(
                    "Object exceeded size cap during download.",
                    details={"size_seen": total},
                )
            tmp.write(chunk)
        tmp.flush()
        tmp.close()
        with open(tmp.name, "rb") as fh:
            return default_storage.save(f"audible_s3/{filename}", File(fh))
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
