"""Low-level, credentials-injectable S3 helpers.

Two kinds of function here:

- ``build_client`` — construct a boto3 S3 client for the *default credential
  chain* (optionally with a LocalStack endpoint or explicit static creds).
  ``apps.s3_ingest`` and ``audible_s3``'s direct mode use this; the
  assume-role provider builds its own clients from a refreshable session.
- ``raise_typed`` + ``list_objects`` / ``head_object`` / ``stream_object`` /
  ``put_object`` — operate on a *given* client (credential strategy is the
  caller's concern) and translate every botocore error into a typed
  ``AwsError``.

No DB access, no HTTP knowledge.
"""

from __future__ import annotations

import logging
from typing import IO, Iterator, Optional

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from apps.common.aws.exceptions import (
    BucketAccessDenied,
    BucketNotFound,
    BucketUpstreamError,
    BucketWrongRegion,
    KMSAccessDenied,
)

logger = logging.getLogger(__name__)


def build_client(
    *,
    region: str,
    service: str = "s3",
    endpoint_url: Optional[str] = None,
    credentials: Optional[dict] = None,
):
    """Build a boto3 client using the default credential chain (or static
    ``credentials`` when given). Forces path-style addressing when an
    ``endpoint_url`` is set (LocalStack doesn't resolve virtual-hosted style).
    """
    kwargs: dict = {"region_name": region}
    if credentials:
        kwargs["aws_access_key_id"] = credentials["access_key_id"]
        kwargs["aws_secret_access_key"] = credentials["secret_access_key"]
        if credentials.get("session_token"):
            kwargs["aws_session_token"] = credentials["session_token"]
    if endpoint_url:
        kwargs["endpoint_url"] = endpoint_url
        if service == "s3":
            kwargs["config"] = Config(s3={"addressing_style": "path"})
    return boto3.client(service, **kwargs)


def raise_typed(exc: ClientError, *, bucket: str, key: Optional[str] = None) -> None:
    """Translate a boto3 ``ClientError`` into a typed ``AwsError``.

    KMS denial is checked first so a KMS-related access error doesn't get
    flattened into a generic bucket-access error (AC6).
    """
    response = getattr(exc, "response", {}) or {}
    err = response.get("Error", {})
    code = err.get("Code", "") or ""
    http_status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    details = {"bucket": bucket}
    if key is not None:
        details["key"] = key

    if "KMS" in code or "kms" in (err.get("Message", "") or ""):
        raise KMSAccessDenied(
            "KMS key access denied for this object.", details=details
        ) from exc
    if code in ("AccessDenied", "403") or http_status == 403:
        raise BucketAccessDenied(
            "Access denied to this bucket/object.", details=details
        ) from exc
    if code in ("NoSuchBucket", "NoSuchKey", "404") or http_status == 404:
        raise BucketNotFound("Bucket or object not found.", details=details) from exc
    if code in ("PermanentRedirect", "AuthorizationHeaderMalformed"):
        raise BucketWrongRegion(
            "Bucket is in a different region.", details=details
        ) from exc

    logger.warning(
        "aws s3 upstream error: code=%s status=%s bucket=%s key=%s",
        code, http_status, bucket, key,
    )
    raise BucketUpstreamError(
        f"Couldn't reach S3 (code={code or 'unknown'}).", details=details
    ) from exc


def list_objects(client, bucket: str, prefix: str) -> Iterator[dict]:
    """Yield raw ``Contents`` entries under ``prefix`` (paginated)."""
    try:
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for entry in page.get("Contents", []):
                yield entry
    except ClientError as exc:
        raise_typed(exc, bucket=bucket)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 list failed: {exc}", details={"bucket": bucket}
        ) from exc


def head_object(client, bucket: str, key: str) -> dict:
    """Return the raw ``head_object`` response."""
    try:
        return client.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        raise_typed(exc, bucket=bucket, key=key)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 head failed: {exc}", details={"bucket": bucket, "key": key}
        ) from exc


def stream_object(
    client,
    bucket: str,
    key: str,
    *,
    chunk_size: int = 8 * 1024 * 1024,
) -> Iterator[bytes]:
    """Yield chunks of ``bucket/key`` without buffering the whole object."""
    try:
        resp = client.get_object(Bucket=bucket, Key=key)
        body = resp["Body"]
        try:
            for chunk in iter(lambda: body.read(chunk_size), b""):
                yield chunk
        finally:
            body.close()
    except ClientError as exc:
        raise_typed(exc, bucket=bucket, key=key)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 get failed: {exc}", details={"bucket": bucket, "key": key}
        ) from exc


def put_object(
    client,
    bucket: str,
    key: str,
    *,
    body: IO[bytes],
    content_type: str = "",
    kms_key_arn: str = "",
) -> dict:
    """Upload ``body`` to ``bucket/key`` with optional SSE-KMS. Returns the
    raw ``put_object`` response (caller reads the ETag for verification).
    """
    extra: dict = {}
    if content_type:
        extra["ContentType"] = content_type
    if kms_key_arn:
        extra["ServerSideEncryption"] = "aws:kms"
        extra["SSEKMSKeyId"] = kms_key_arn
    try:
        return client.put_object(Bucket=bucket, Key=key, Body=body, **extra)
    except ClientError as exc:
        raise_typed(exc, bucket=bucket, key=key)
    except BotoCoreError as exc:
        raise BucketUpstreamError(
            f"S3 put failed: {exc}", details={"bucket": bucket, "key": key}
        ) from exc
