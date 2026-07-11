"""Typed errors + DRF exception handler for the audible_s3 app.

Re-exports the shared AWS error family and adds app-specific errors. The
handler renders any ``AwsError`` into the ``{"error": {code, message}}``
envelope; it's wired per-view via ``get_exception_handler`` so the rest of the
project keeps its own handler.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from apps.common.aws.exceptions import (  # noqa: F401  (re-exported)
    AssumeRoleDenied,
    AwsError,
    BucketAccessDenied,
    BucketNotFound,
    BucketUpstreamError,
    BucketWrongRegion,
    KMSAccessDenied,
)


class FeatureDisabled(AwsError):
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "feature_disabled"


class S3PrefixEscape(AwsError):
    """Consumer-supplied key/path resolves outside the allowed prefix."""

    http_status = status.HTTP_400_BAD_REQUEST
    code = "prefix_escape"


class MalformedFilename(AwsError):
    http_status = status.HTTP_400_BAD_REQUEST
    code = "malformed_filename"


class EmptyObject(AwsError):
    http_status = status.HTTP_400_BAD_REQUEST
    code = "empty_object"


class SizeCapExceeded(AwsError):
    http_status = status.HTTP_400_BAD_REQUEST
    code = "size_cap_exceeded"


class ObjectNotFound(AwsError):
    """No ingest record matches the supplied opaque id.

    Almost always means the consumer sent the wrong identifier (e.g. a job
    id) instead of the opaque ``id`` returned by ``POST /deliveries/ingest``.
    """

    http_status = status.HTTP_404_NOT_FOUND
    code = "object_not_found"


class DeliveryObjectNotReady(AwsError):
    """Outputs requested for an object that isn't successfully ingested."""

    http_status = status.HTTP_409_CONFLICT
    code = "object_not_ready"


class PartialDelivery(AwsError):
    """One of the 3 outputs failed; written keys were rolled back."""

    http_status = status.HTTP_502_BAD_GATEWAY
    code = "partial_delivery"


def exception_handler(exc, context):
    if isinstance(exc, AwsError):
        body = {"error": {"code": exc.code, "message": exc.message}}
        if exc.details:
            body["error"]["details"] = exc.details
        return Response(body, status=exc.http_status)
    return drf_exception_handler(exc, context)
