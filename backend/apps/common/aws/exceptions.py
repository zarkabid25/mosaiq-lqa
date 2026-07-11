"""Typed AWS errors shared across apps.

Low-level S3 wrappers raise these; each app's DRF exception handler renders
them into its response envelope. ``http_status`` + ``code`` are the machine
contract; ``message`` is human-readable; ``details`` is optional structured
data. ``apps.s3_ingest.exceptions`` re-exports these so the two apps speak one
error vocabulary.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from rest_framework import status


class AwsError(Exception):
    """Base for all typed AWS errors."""

    http_status: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "aws_error"

    def __init__(self, message: str = "", *, details: Optional[Dict[str, Any]] = None):
        super().__init__(message or self.__class__.__name__)
        self.message = message or self.code
        self.details = details or {}


class BucketAccessDenied(AwsError):
    http_status = status.HTTP_403_FORBIDDEN
    code = "bucket_access_denied"


class BucketNotFound(AwsError):
    http_status = status.HTTP_404_NOT_FOUND
    code = "bucket_not_found"


class BucketWrongRegion(AwsError):
    http_status = status.HTTP_400_BAD_REQUEST
    code = "bucket_wrong_region"


class BucketUpstreamError(AwsError):
    """Any other boto3/botocore error — transient; callers may retry."""

    http_status = status.HTTP_502_BAD_GATEWAY
    code = "bucket_upstream_error"


class KMSAccessDenied(AwsError):
    """SSE-KMS read/write denied (missing kms:Decrypt / kms:GenerateDataKey)."""

    http_status = status.HTTP_403_FORBIDDEN
    code = "kms_access_denied"


class AssumeRoleDenied(AwsError):
    """sts:AssumeRole failed — base creds not trusted by the role (config/IAM)."""

    http_status = status.HTTP_502_BAD_GATEWAY
    code = "assume_role_denied"
