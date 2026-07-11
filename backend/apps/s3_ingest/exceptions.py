"""Typed exceptions for the S3 ingest app.

The shared AWS error family lives in ``apps.common.aws.exceptions`` and is
re-exported here so this app's historical import paths keep working and the
two S3 apps speak one error vocabulary. App-specific errors are defined below.

The DRF exception handler maps any ``AwsError`` to the structured
``{"error": {"code": ..., "message": ...}}`` envelope. Services raise these;
views never catch or render them directly.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from apps.common.aws.exceptions import (  # noqa: F401  (re-exported)
    AwsError,
    BucketAccessDenied,
    BucketNotFound,
    BucketUpstreamError,
    BucketWrongRegion,
)

# Back-compat alias: this app's historical base-exception name.
S3IngestError = AwsError


class InvalidBucketUrl(AwsError):
    http_status = status.HTTP_400_BAD_REQUEST
    code = "invalid_bucket_url"


class BucketListTooLarge(AwsError):
    http_status = status.HTTP_400_BAD_REQUEST
    code = "bucket_list_too_large"


class S3SizeCapExceeded(AwsError):
    """Raised when a single object exceeds S3_INGEST_MAX_FILE_SIZE_MB.

    The import view catches this per-key and reports it inline in the 202
    body — it does NOT bubble up to a 4xx for the whole request.
    """

    http_status = status.HTTP_400_BAD_REQUEST
    code = "s3_size_cap_exceeded"


class FeatureDisabled(AwsError):
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "feature_disabled"


def exception_handler(exc, context):
    """Render any ``AwsError`` to the structured envelope, falling back to
    DRF's default for everything else.
    """
    if isinstance(exc, AwsError):
        body = {"error": {"code": exc.code, "message": exc.message}}
        if exc.details:
            body["error"]["details"] = exc.details
        return Response(body, status=exc.http_status)
    return drf_exception_handler(exc, context)
