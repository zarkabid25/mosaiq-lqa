"""Ingest orchestration: the only place that knows both about S3 AND
about the FileUpload pipeline.

Two entry points:

  - ``prepare_imports(project, bucket, keys, user)``
        Synchronous, called from the import view. Does head_object per
        key, runs idempotency lookups, creates FileUpload + S3Import
        stub rows for the new ones, and enqueues a Celery task for each.
        Returns one result entry per requested key.

  - ``execute_import(file_upload_id)``
        Called by the Celery task. Downloads the S3 object to a tempfile,
        runs FileParserServiceV2.validate_and_extract_headers, persists
        the bytes via Django storage, and flips parse_status.
"""

from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.core.files.base import ContentFile, File
from django.db import transaction

from apps.lqa.models import FileUpload
from apps.lqa.processors.v2 import FileParseError
from apps.lqa.services.file_parser_service_v2 import FileParserServiceV2
from apps.projects.models import Project
from apps.s3_ingest.exceptions import (
    BucketUpstreamError,
    S3IngestError,
    S3SizeCapExceeded,
)
from apps.s3_ingest.models import S3Import
from apps.s3_ingest.services import s3_client

logger = logging.getLogger(__name__)


@dataclass
class ImportResult:
    """One per requested key. Serialized 1:1 into the 202 body."""

    key: str
    status: str  # "queued" | "deduped" | "rejected"
    file_upload_id: Optional[int] = None
    error: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"key": self.key, "status": self.status}
        if self.file_upload_id is not None:
            out["file_upload_id"] = self.file_upload_id
        if self.error is not None:
            out["error"] = self.error
        return out


def prepare_imports(
    *,
    project: Project,
    bucket: str,
    keys: List[str],
    user,
    region: Optional[str] = None,
) -> List[ImportResult]:
    """Run the synchronous part of the import flow.

    For each key:
      1. head_object → (etag, size)
      2. If size > S3_INGEST_MAX_FILE_SIZE_MB → rejected (no row created)
      3. If (project, bucket, key, etag) already in S3Import → deduped
         (returns the existing file_upload_id)
      4. Otherwise: create FileUpload(parse_status='pending') stub +
         S3Import, enqueue import_s3_object on commit

    Failures from head_object surface as ``rejected`` per-key, with the
    typed exception's ``code`` + ``message``. The whole request still
    succeeds — partial failures are normal and expected.
    """
    # Import here to avoid an import cycle with apps.s3_ingest.tasks.
    from apps.s3_ingest.tasks import import_s3_object

    cap_bytes = settings.S3_INGEST_MAX_FILE_SIZE_MB * 1024 * 1024
    results: List[ImportResult] = []

    for key in keys:
        try:
            meta = s3_client.head_object(bucket, key, region=region)
        except S3IngestError as exc:
            results.append(_rejected(key, exc))
            continue

        if meta.size > cap_bytes:
            results.append(
                _rejected(
                    key,
                    S3SizeCapExceeded(
                        f"Object is {meta.size} bytes; cap is {cap_bytes}.",
                        details={
                            "size": meta.size,
                            "cap_mb": settings.S3_INGEST_MAX_FILE_SIZE_MB,
                        },
                    ),
                )
            )
            continue

        existing = (
            S3Import.objects.filter(
                project=project,
                bucket=bucket,
                key=key,
                etag=meta.etag,
            )
            .select_related("file_upload")
            .first()
        )
        if existing is not None:
            results.append(
                ImportResult(
                    key=key,
                    status="deduped",
                    file_upload_id=existing.file_upload_id,
                )
            )
            continue

        resolved_region = region or settings.AWS_REGION
        file_upload = _create_stub_pair(
            project=project,
            bucket=bucket,
            key=key,
            etag=meta.etag,
            region=resolved_region,
            user=user,
        )

        # Enqueue only after the transaction commits; otherwise the
        # worker may run .get(...) before our row is visible.
        transaction.on_commit(
            lambda fu_id=file_upload.id: import_s3_object.delay(fu_id)
        )

        results.append(
            ImportResult(
                key=key, status="queued", file_upload_id=file_upload.id
            )
        )

    return results


def execute_import(file_upload_id: int) -> None:
    """Worker side: download, parse, finalize.

    Failure handling has three classes, intentionally distinct:

    1. ``BucketUpstreamError`` (transient AWS 5xx, network blip) is the
       only exception we re-raise so the Celery task's ``autoretry_for``
       kicks in.
    2. Any other ``S3IngestError`` subclass (``BucketAccessDenied``,
       ``BucketNotFound``, ``BucketWrongRegion``, ``S3SizeCapExceeded``)
       is a permanent failure for this attempt — mark the row failed
       with structured error_detail and return normally. Retrying would
       fail the same way.
    3. ``FileParseError`` from the v2 parser — same treatment as (2).

    Anything else is an unexpected bug; log + mark failed so the row
    isn't stuck at 'pending', then re-raise so Sentry / celery.log
    captures it.
    """
    s3_import = (
        S3Import.objects.select_related("file_upload")
        .get(file_upload_id=file_upload_id)
    )
    file_upload = s3_import.file_upload

    tmp_path: Optional[Path] = None
    try:
        tmp_path = _download_to_tempfile(s3_import)
        try:
            headers = FileParserServiceV2.validate_and_extract_headers(
                tmp_path, file_name=file_upload.file_name
            )
        except FileParseError as exc:
            _mark_failed(
                s3_import,
                file_upload,
                code=getattr(exc, "error_code", "parse_failed"),
                message=exc.message or str(exc),
            )
            return

        _save_bytes_to_file_source(file_upload, tmp_path)
        file_upload.headers = headers
        file_upload.parse_status = "validated"
        # file_source's underlying file was rewritten — its `name`
        # attribute changed in-memory and we have to persist it, or the
        # DB row keeps pointing at the deleted placeholder.
        file_upload.save(update_fields=[
            "file_source", "headers", "parse_status", "updated_at"
        ])
        logger.info(
            "s3 ingest accepted: file_upload_id=%s s3://%s/%s",
            file_upload.id, s3_import.bucket, s3_import.key,
        )
        _register_audible_object(s3_import, file_upload)
    except BucketUpstreamError:
        # Let Celery's autoretry_for handle this — DO NOT mark failed.
        # The row stays at parse_status='pending' for the retry attempt.
        raise
    except S3IngestError as exc:
        # Terminal: object gone, access revoked, region wrong, size
        # exceeded mid-download. Retrying would fail the same way.
        _mark_failed(
            s3_import, file_upload, code=exc.code, message=exc.message,
        )
    except Exception as exc:  # pragma: no cover — unexpected
        logger.exception(
            "s3 ingest unexpected error: file_upload_id=%s s3://%s/%s",
            file_upload.id, s3_import.bucket, s3_import.key,
        )
        _mark_failed(
            s3_import,
            file_upload,
            code="internal_error",
            message=f"Unexpected error: {exc}",
        )
        raise
    finally:
        if tmp_path is not None:
            _safe_delete(tmp_path)


def _register_audible_object(s3_import, file_upload) -> None:
    """Best-effort bridge: when an imported file lives in the Audible inbound
    bucket, register its ``AudibleS3Object`` so the job's ``delivery_object_id``
    resolves automatically. Never raises — a bridge failure must not fail the
    s3 import.
    """
    try:
        from apps.audible_s3.services.bridge import register_ingested_object
        register_ingested_object(
            bucket=s3_import.bucket,
            s3_key=s3_import.key,
            etag=s3_import.etag,
            stored_ref=getattr(file_upload.file_source, "name", "") or "",
        )
    except Exception:  # noqa: BLE001
        logger.warning(
            "audible_s3 bridge failed for file_upload_id=%s (non-fatal)",
            file_upload.id, exc_info=True,
        )


# --------------------------------------------------------------------- #
# Internals                                                             #
# --------------------------------------------------------------------- #

def _rejected(key: str, exc: S3IngestError) -> ImportResult:
    return ImportResult(
        key=key,
        status="rejected",
        error={"code": exc.code, "message": exc.message, **(
            {"details": exc.details} if exc.details else {}
        )},
    )


def _create_stub_pair(
    *,
    project: Project,
    bucket: str,
    key: str,
    etag: str,
    region: str,
    user,
) -> FileUpload:
    """Create the FileUpload + S3Import pair inside one transaction.

    FileUpload.file_source has no null=True, so we seed it with an empty
    ContentFile named after the original key. The worker overwrites it
    with the real bytes via Django storage when execute_import runs.
    """
    name = key.rsplit("/", 1)[-1] or key

    with transaction.atomic():
        file_upload = FileUpload(
            file_name=name,
            parse_status="pending",
            created_by=user,
        )
        # save=False because we want a single .save() call on the model.
        file_upload.file_source.save(name, ContentFile(b""), save=False)
        file_upload.save()

        S3Import.objects.create(
            file_upload=file_upload,
            project=project,
            bucket=bucket,
            key=key,
            etag=etag,
            region=region,
            imported_by=user,
        )

    return file_upload


def _download_to_tempfile(s3_import: S3Import) -> Path:
    suffix = Path(s3_import.file_upload.file_name).suffix or ""
    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    cap_bytes = settings.S3_INGEST_MAX_FILE_SIZE_MB * 1024 * 1024
    total = 0
    try:
        for chunk in s3_client.stream_object(
            s3_import.bucket, s3_import.key, region=s3_import.region
        ):
            total += len(chunk)
            if total > cap_bytes:
                # The object grew between head and get. Treat as
                # permanent (size cap) and surface to error_detail.
                tmp.close()
                _safe_delete(Path(tmp.name))
                raise S3SizeCapExceeded(
                    f"Object exceeded {cap_bytes} bytes during download.",
                    details={"size_seen": total,
                             "cap_mb": settings.S3_INGEST_MAX_FILE_SIZE_MB},
                )
            tmp.write(chunk)
    finally:
        tmp.close()
    return Path(tmp.name)


def _save_bytes_to_file_source(file_upload: FileUpload, src_path: Path) -> None:
    """Overwrite ``file_upload.file_source`` with the bytes at ``src_path``.

    Replaces whatever placeholder bytes are currently stored, using
    Django storage's normal save() so paths / hashing / signed URLs all
    work unchanged.
    """
    # Delete the previous placeholder so storage doesn't keep both.
    if file_upload.file_source.name:
        file_upload.file_source.delete(save=False)

    with open(src_path, "rb") as fh:
        file_upload.file_source.save(
            file_upload.file_name, File(fh), save=False
        )


def _mark_failed(
    s3_import: S3Import,
    file_upload: FileUpload,
    *,
    code: str,
    message: str,
) -> None:
    s3_import.error_detail = {"code": code, "message": message}
    s3_import.save(update_fields=["error_detail"])
    file_upload.parse_status = "failed"
    file_upload.save(update_fields=["parse_status", "updated_at"])
    logger.warning(
        "s3 ingest failed: file_upload_id=%s s3://%s/%s code=%s",
        file_upload.id, s3_import.bucket, s3_import.key, code,
    )


def _safe_delete(path: Path) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        logger.warning("s3_ingest temp-file cleanup failed: path=%s err=%s", path, exc)
