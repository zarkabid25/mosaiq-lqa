"""boto3 wrapper used by the ingest service.

Boundary rules:

- No DB access. No FileUpload knowledge. This module exists so the ingest
  service can talk to S3 through a typed interface.
- Every ``botocore`` error is translated to one of our typed exceptions
  in ``apps.s3_ingest.exceptions`` before bubbling up. Callers never see
  raw ``ClientError``.
- The factory honors ``settings.AWS_S3_ENDPOINT_URL`` for LocalStack and
  switches to path-style addressing when set, since LocalStack doesn't
  resolve virtual-hosted style.
- All boto3 calls are short and bounded; listing is capped at
  ``settings.S3_INGEST_MAX_LIST_RESULTS`` to keep the request well under
  the FE's 30s timeout.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import IO, Iterator, List, Optional, Tuple

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

from apps.common.aws.s3 import build_client

from apps.s3_ingest.exceptions import (
    BucketAccessDenied,
    BucketListTooLarge,
    BucketNotFound,
    BucketUpstreamError,
    BucketWrongRegion,
)

logger = logging.getLogger(__name__)


# The set of extensions the FE accepts in the modal — mirrored here so
# `list_supported_files` only returns files the downstream pipeline can
# actually parse.
SUPPORTED_EXTENSIONS = {
    ".mqxliff",
    ".mxliff",
    ".sdlxliff",
    ".xliff",
    ".xlf",
    ".xtmxliff",
    ".xlsx",
    ".xls",
    ".csv",
    ".tsv",
}


@dataclass(frozen=True)
class S3Object:
    """One entry in a list_objects_v2 response, filtered to our shape."""

    key: str
    name: str
    size: int
    modified: datetime


@dataclass(frozen=True)
class S3ObjectMeta:
    """head_object result, normalized."""

    etag: str
    size: int
    content_type: str


def make_client(*, region: Optional[str] = None):
    """Build a boto3 S3 client honoring LocalStack env config.

    LocalStack does not resolve virtual-hosted-style addressing, so when
    AWS_S3_ENDPOINT_URL is set we force path-style.
    """
    return build_client(
        region=region or settings.AWS_REGION,
        endpoint_url=settings.AWS_S3_ENDPOINT_URL or None,
    )


def list_supported_files(
    bucket: str,
    prefix: str,
    *,
    region: Optional[str] = None,
) -> List[S3Object]:
    """Return up to ``S3_INGEST_MAX_LIST_RESULTS`` supported objects.

    Filters by ``SUPPORTED_EXTENSIONS`` and excludes "directory" markers
    (zero-byte keys ending in /). Raises ``BucketListTooLarge`` if the
    *prefix itself* contains more objects than the cap — we don't
    silently truncate, because the FE will show whatever we return and
    the user won't know files are missing.
    """
    region = region or _resolve_region(bucket)
    client = make_client(region=region)
    cap = settings.S3_INGEST_MAX_LIST_RESULTS

    out: List[S3Object] = []
    try:
        paginator = client.get_paginator("list_objects_v2")
        seen = 0
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for entry in page.get("Contents", []):
                seen += 1
                if seen > cap:
                    raise BucketListTooLarge(
                        f"Bucket prefix has more than {cap} objects; "
                        "narrow the prefix and try again.",
                        details={"cap": cap},
                    )
                key = entry["Key"]
                if key.endswith("/"):
                    continue
                name = key.rsplit("/", 1)[-1]
                ext = _ext(name)
                if ext not in SUPPORTED_EXTENSIONS:
                    continue
                out.append(
                    S3Object(
                        key=key,
                        name=name,
                        size=int(entry["Size"]),
                        modified=entry["LastModified"],
                    )
                )
    except ClientError as exc:
        _raise_typed(exc, bucket=bucket)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 list failed: {exc}", details={"bucket": bucket}
        ) from exc

    return out


def head_object(
    bucket: str,
    key: str,
    *,
    region: Optional[str] = None,
) -> S3ObjectMeta:
    """Return metadata. ETag is unquoted before being stored."""
    region = region or _resolve_region(bucket)
    client = make_client(region=region)
    try:
        resp = client.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        _raise_typed(exc, bucket=bucket, key=key)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 head failed: {exc}", details={"bucket": bucket, "key": key}
        ) from exc

    return S3ObjectMeta(
        etag=resp["ETag"].strip('"'),
        size=int(resp["ContentLength"]),
        content_type=str(resp.get("ContentType", "")),
    )


def stream_object(
    bucket: str,
    key: str,
    *,
    region: Optional[str] = None,
    chunk_size: int = 8 * 1024 * 1024,
) -> Iterator[bytes]:
    """Yield chunks of ``bucket/key`` so the worker can stream to disk
    without loading the whole object into memory.
    """
    region = region or _resolve_region(bucket)
    client = make_client(region=region)
    try:
        resp = client.get_object(Bucket=bucket, Key=key)
        body = resp["Body"]
        try:
            for chunk in iter(lambda: body.read(chunk_size), b""):
                yield chunk
        finally:
            body.close()
    except ClientError as exc:
        _raise_typed(exc, bucket=bucket, key=key)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 get failed: {exc}", details={"bucket": bucket, "key": key}
        ) from exc


# --------------------------------------------------------------------- #
# Internals                                                             #
# --------------------------------------------------------------------- #

def _resolve_region(bucket: str) -> str:
    """Call get_bucket_location to find the bucket's region.

    LocalStack returns the configured DEFAULT_REGION regardless, so this
    is a no-op there. In prod / staging it lets us avoid PermanentRedirect
    surprises when the caller didn't pass a region.
    """
    # Region resolution itself needs a client; use settings.AWS_REGION as
    # the bootstrap. S3 GetBucketLocation works against any region for
    # any bucket the caller can read.
    client = make_client(region=settings.AWS_REGION)
    try:
        resp = client.get_bucket_location(Bucket=bucket)
    except ClientError as exc:
        _raise_typed(exc, bucket=bucket)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 get_bucket_location failed: {exc}",
            details={"bucket": bucket},
        ) from exc
    # us-east-1 buckets return LocationConstraint = None per AWS docs.
    return resp.get("LocationConstraint") or "us-east-1"


def _raise_typed(exc: ClientError, *, bucket: str, key: Optional[str] = None) -> None:
    """Translate a boto3 ClientError into one of our typed exceptions."""
    err = exc.response.get("Error", {})
    code = err.get("Code", "")
    http_status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    details = {"bucket": bucket}
    if key is not None:
        details["key"] = key

    if code in ("AccessDenied", "403") or http_status == 403:
        raise BucketAccessDenied(
            "MosAIQ does not have read access to this bucket.",
            details=details,
        ) from exc
    if code in ("NoSuchBucket", "NoSuchKey", "404") or http_status == 404:
        raise BucketNotFound(
            "Bucket or object not found.", details=details
        ) from exc
    if code in ("PermanentRedirect", "AuthorizationHeaderMalformed"):
        raise BucketWrongRegion(
            "Bucket is in a different region.", details=details
        ) from exc

    logger.warning(
        "s3_ingest upstream error: code=%s status=%s bucket=%s key=%s",
        code, http_status, bucket, key,
    )
    raise BucketUpstreamError(
        f"Couldn't reach S3 (code={code or 'unknown'}).",
        details=details,
    ) from exc


def _ext(name: str) -> str:
    idx = name.rfind(".")
    return name[idx:].lower() if idx >= 0 else ""
