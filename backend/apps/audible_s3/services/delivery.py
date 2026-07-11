"""Delivery orchestration: upload the 3 outputs to the outbound prefix.

Same subfolder + same source filename for the corrected .xlf; configured
suffixes for the two .xlsx (AC3 / OQ-8). Upload → HeadObject-verify each →
**all-or-nothing**: any failure rolls back the keys written this attempt and
raises a clear partial-delivery error the consumer can retry idempotently.
"""

from __future__ import annotations

import logging
import time
from typing import List, Tuple

from django.conf import settings
from django.utils import timezone

from apps.common.aws.exceptions import AwsError, BucketUpstreamError
from apps.audible_s3.exceptions import DeliveryObjectNotReady, PartialDelivery
from apps.audible_s3.models import AudibleS3Delivery, AudibleS3Object
from apps.audible_s3.services import s3_gateway as gateway
from apps.audible_s3.services.paths import build_outbound_keys

logger = logging.getLogger(__name__)

SLOTS = ("corrected", "errors", "survey")
_CONTENT_TYPES = {
    "corrected": "application/xml",
    "errors": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "survey": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
_MAX_RETRIES = 2


def deliver_outputs(
    *,
    obj: AudibleS3Object,
    files: dict,
    key_id: str = "",
    provider=None,
) -> Tuple[AudibleS3Delivery, List[dict]]:
    """``files`` maps each slot in ``SLOTS`` to an uploaded file object."""
    if obj.state != AudibleS3Object.State.INGESTED:
        raise DeliveryObjectNotReady(
            "Source object is not ingested.", details={"state": obj.state}
        )

    keys = build_outbound_keys(
        subfolder=obj.subfolder,
        filename=obj.filename,
        outbound_prefix=settings.AUDIBLE_AWS_OUTBOUND_PREFIX,
        errors_suffix=settings.AUDIBLE_S3_OUTPUT_ERRORS_SUFFIX,
        survey_suffix=settings.AUDIBLE_S3_OUTPUT_SURVEY_SUFFIX,
    )
    delivery = AudibleS3Delivery.objects.create(
        audible_object=obj,
        corrected_key=keys["corrected"],
        errors_key=keys["errors"],
        survey_key=keys["survey"],
        state=AudibleS3Delivery.State.PENDING,
        delivered_by_key_id=key_id,
    )

    written: List[str] = []
    results: List[dict] = []
    try:
        for slot in SLOTS:
            key = keys[slot]
            _upload_with_retry(key, files[slot], _CONTENT_TYPES[slot], provider)
            written.append(key)
            meta = gateway.verify(key, provider=provider)
            verified = bool(meta.etag)
            setattr(delivery, f"{slot}_verified", verified)
            results.append(
                {"slot": slot, "key": key, "verified": verified,
                 "etag": meta.etag, "size": meta.size}
            )
            if not verified:
                raise PartialDelivery(
                    "Upload could not be verified.", details={"key": key}
                )

        delivery.state = AudibleS3Delivery.State.DELIVERED
        delivery.delivered_at = timezone.now()
        delivery.save()
        logger.info("audible_s3 delivered: obj=%s keys=%s", obj.uuid, list(keys.values()))
        return delivery, results

    except AwsError as exc:
        for k in written:  # roll back this attempt's writes (best-effort)
            gateway.delete_quietly(k, provider=provider)
        delivery.state = (
            AudibleS3Delivery.State.PARTIAL if written
            else AudibleS3Delivery.State.FAILED
        )
        delivery.error_detail = {
            "code": exc.code, "message": exc.message, "rolled_back": written,
        }
        delivery.save()
        logger.warning(
            "audible_s3 delivery failed: obj=%s code=%s rolled_back=%s",
            obj.uuid, exc.code, written,
        )
        raise


def _upload_with_retry(key: str, fileobj, content_type: str, provider) -> str:
    """Upload, retrying transient upstream errors with linear backoff. The
    retried PutObject overwrites the same key cleanly (idempotent).
    """
    attempt = 0
    while True:
        try:
            fileobj.seek(0)
        except (AttributeError, OSError):
            pass
        try:
            return gateway.upload(key, fileobj, content_type=content_type, provider=provider)
        except BucketUpstreamError:
            attempt += 1
            if attempt > _MAX_RETRIES:
                raise
            time.sleep(0.5 * attempt)
