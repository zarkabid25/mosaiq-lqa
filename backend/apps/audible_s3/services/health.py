"""Diagnostic: does AssumeRole/creds resolve, is the bucket reachable, is KMS
usable? Returns booleans only — never leaks credentials (security review).
"""

from __future__ import annotations

import logging

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

from apps.common.aws.exceptions import AwsError
from apps.audible_s3.services.credentials import get_provider

logger = logging.getLogger(__name__)


def check() -> dict:
    """``credentials`` / ``bucket`` are booleans; ``kms`` is None when no key
    is configured, else a boolean.
    """
    result = {"credentials": False, "bucket": False, "kms": None}
    provider = get_provider()

    try:
        provider.ensure_ready()
        result["credentials"] = True
    except AwsError:
        return result  # nothing else can work without creds

    try:
        provider.s3_client().list_objects_v2(
            Bucket=settings.AUDIBLE_AWS_BUCKET,
            Prefix=settings.AUDIBLE_AWS_INBOUND_PREFIX,
            MaxKeys=1,
        )
        result["bucket"] = True
    except (ClientError, BotoCoreError) as exc:
        logger.warning("audible_s3 health: bucket check failed: %s", exc)

    if settings.AUDIBLE_AWS_BUCKET_KMS_KEY_ARN:
        result["kms"] = False
        try:
            provider.kms_client().describe_key(KeyId=settings.AUDIBLE_AWS_BUCKET_KMS_KEY_ARN)
            result["kms"] = True
        except (ClientError, BotoCoreError) as exc:
            logger.warning("audible_s3 health: kms check failed: %s", exc)

    return result
