"""
Celery delivery of ContentQuo outbound webhooks.

``deliver_review_event`` POSTs a signed callback to ContentQuo's
``callback_url`` with retry/backoff (mirrors the ``mqm_audible_apis`` delivery
pattern) and records every attempt in ``WebhookDelivery`` for audit / replay.
Idempotent: a ``review.completed`` that already delivered is never re-sent.
"""
from __future__ import annotations

import json
import logging

import requests
from celery import shared_task
from django.utils import timezone

from .models import ContentQuoReview, WebhookDelivery
from .webhooks import build_event_payload, sign_callback

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 30


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def deliver_review_event(self, review_uuid: str, event_type: str) -> None:
    """Deliver one outbound callback. Auto-retries on network error / non-2xx.

    Thin Celery wrapper — the body lives in ``deliver_review_event_once`` so it
    can be unit-tested without firing Celery's ``task_postrun`` (which closes DB
    connections in this project)."""
    deliver_review_event_once(review_uuid, event_type, attempt=self.request.retries + 1)


def deliver_review_event_once(review_uuid: str, event_type: str, attempt: int = 1) -> None:
    """Signed, audited single delivery attempt. Raises ``requests.RequestException``
    (incl. ``HTTPError`` on non-2xx) so the task wrapper's autoretry kicks in."""
    review = (
        ContentQuoReview.objects.select_related("output_file")
        .filter(uuid=review_uuid)
        .first()
    )
    if review is None:
        logger.warning("ContentQuo webhook: review %s gone; dropping %s", review_uuid, event_type)
        return

    # Idempotency: never re-send an event that already delivered.
    if WebhookDelivery.objects.filter(
        review=review, event_type=event_type, status=WebhookDelivery.STATUS_DELIVERED
    ).exists():
        logger.info("ContentQuo webhook: %s already delivered for %s; skipping", event_type, review_uuid)
        return

    url = review.callback_url
    payload = build_event_payload(review, event_type)
    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = sign_callback(
        review.webhook_secret_plain or "", method="POST", url=url, body_bytes=body_bytes
    )

    delivery = WebhookDelivery.objects.create(
        review=review,
        event_type=event_type,
        url=url,
        request_body=payload,
        signature=headers["X-CQ-Signature"],
        attempt=attempt,
        status=WebhookDelivery.STATUS_PENDING,
    )

    try:
        resp = requests.post(url, data=body_bytes, headers=headers, timeout=_TIMEOUT_SECONDS)
    except requests.RequestException:
        delivery.status = WebhookDelivery.STATUS_FAILED
        delivery.save(update_fields=["status"])
        raise  # autoretry_for catches RequestException

    delivery.response_code = resp.status_code
    delivery.response_body = (resp.text or "")[:2000]
    if 200 <= resp.status_code < 300:
        delivery.status = WebhookDelivery.STATUS_DELIVERED
        delivery.delivered_at = timezone.now()
        delivery.save(update_fields=["response_code", "response_body", "status", "delivered_at"])
        logger.info("ContentQuo webhook delivered: %s -> %s (%s)", event_type, url, resp.status_code)
        return

    delivery.status = WebhookDelivery.STATUS_FAILED
    delivery.save(update_fields=["response_code", "response_body", "status"])
    # Raise an HTTPError (subclass of RequestException) so autoretry kicks in;
    # on the final attempt the row stays 'failed' and status polling is the fallback.
    resp.raise_for_status()
