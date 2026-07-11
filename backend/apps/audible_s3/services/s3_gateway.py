"""Bucket/prefix-bound S3 operations for the Audible exchange.

Thin domain layer over ``apps.common.aws.s3`` + the credential provider. Reads
config from settings at call time (so ``override_settings`` works in tests).
Every op forces credential readiness first (surfaces AssumeRole failures as
``AssumeRoleDenied``). Listing is **inbound-prefix-scoped** — never the bucket
root. No DB access, no HTTP knowledge.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import IO, Iterator, List, Optional

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

from apps.common.aws import s3
from apps.audible_s3.services.credentials import get_provider
from apps.audible_s3.services.parsing import FilenameParseError, parse_filename
from apps.audible_s3.services.paths import validate_within_prefix

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ObjectMeta:
    etag: str
    size: int
    content_type: str
    version_id: str


def _bucket() -> str:
    return settings.AUDIBLE_AWS_BUCKET


def _inbound() -> str:
    return settings.AUDIBLE_AWS_INBOUND_PREFIX


def _client(provider=None):
    provider = provider or get_provider()
    provider.ensure_ready()
    return provider.s3_client()


def list_deliveries(*, provider=None) -> List[dict]:
    """List supported objects under the inbound prefix (never the root).

    Skips folder markers and zero-byte objects. Each entry includes the parsed
    fields, or ``name_valid=False`` / ``parsed=None`` when the filename doesn't
    match the expected shape (visible to the consumer, but not ingestable).
    """
    client = _client(provider)
    bucket, prefix = _bucket(), _inbound()
    out: List[dict] = []
    for entry in s3.list_objects(client, bucket, prefix):
        key = entry["Key"]
        if key.endswith("/") or int(entry.get("Size", 0)) == 0:
            continue
        name = key.rsplit("/", 1)[-1]
        try:
            p = parse_filename(name)
            parsed = {
                "book_title": p.book_title,
                "ulid": p.ulid,
                "src_lang": p.src_lang,
                "trg_lang": p.trg_lang,
            }
            name_valid = True
        except FilenameParseError:
            parsed, name_valid = None, False
        out.append(
            {
                "key": key,
                "name_valid": name_valid,
                "parsed": parsed,
                "size": int(entry["Size"]),
                "etag": entry["ETag"].strip('"'),
                "last_modified": entry["LastModified"],
            }
        )
    return out


def head(key: str, *, provider=None) -> ObjectMeta:
    """HeadObject for an inbound key (prefix-validated)."""
    validate_within_prefix(key, _inbound())
    resp = s3.head_object(_client(provider), _bucket(), key)
    return _meta(resp)


def stream(key: str, *, provider=None) -> Iterator[bytes]:
    """Stream an inbound object's bytes (prefix-validated)."""
    validate_within_prefix(key, _inbound())
    yield from s3.stream_object(_client(provider), _bucket(), key)


def upload(
    key: str,
    body: IO[bytes],
    *,
    content_type: str = "",
    provider=None,
) -> str:
    """PutObject with SSE-KMS. ``key`` must already be prefix-validated by the
    caller (``paths.build_outbound_keys`` does this). Returns the stored ETag.
    """
    resp = s3.put_object(
        _client(provider),
        _bucket(),
        key,
        body=body,
        content_type=content_type,
        kms_key_arn=settings.AUDIBLE_AWS_BUCKET_KMS_KEY_ARN,
    )
    return resp.get("ETag", "").strip('"')


def verify(key: str, *, provider=None) -> ObjectMeta:
    """HeadObject an outbound key to confirm the upload landed (AC3)."""
    resp = s3.head_object(_client(provider), _bucket(), key)
    return _meta(resp)


def delete_quietly(key: str, *, provider=None) -> None:
    """Best-effort delete used to roll back a partial delivery. Never raises."""
    try:
        _client(provider).delete_object(Bucket=_bucket(), Key=key)
    except (ClientError, BotoCoreError) as exc:  # pragma: no cover - cleanup
        logger.warning("audible_s3 rollback delete failed: key=%s err=%s", key, exc)


def _meta(resp: dict) -> ObjectMeta:
    return ObjectMeta(
        etag=resp.get("ETag", "").strip('"'),
        size=int(resp.get("ContentLength", 0)),
        content_type=str(resp.get("ContentType", "")),
        version_id=str(resp.get("VersionId", "") or ""),
    )
