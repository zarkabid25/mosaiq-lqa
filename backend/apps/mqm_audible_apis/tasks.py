"""Celery tasks for outbound MQM Audible partner notifications.

Every task here runs async via ``.delay()`` — never inline in a request
handler. That insulation is the core isolation contract: partner latency
or downtime must never affect our HTTP response time or success.

Gating rules each task checks before doing real work:

1. ``MQM_AUDIBLE_INTEGRATION_ENABLED`` must be ``True``. Default is False,
   so the integration ships dark until ops flips it.
2. ``project.project_type == ProjectType.MQM_BOOKS``. Non-MQM projects are
   never notified.

Retry policy: ``requests.RequestException`` (network errors, timeouts,
and 5xx via ``raise_for_status``) triggers Celery autoretry with
exponential backoff. 4xx responses are caught and logged — retrying a
malformed request never makes it succeed.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import requests
from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.jobs.models import Job
from apps.mqm_audible_apis.serializers import (
    build_job_create_payload,
    build_job_delete_payload,
    build_job_errors_payload,
    build_job_status_update_payload,
    build_project_create_payload,
    build_project_delete_payload,
    build_project_update_payload,
)
from apps.mqm_audible_apis.services import (
    cleanup_expired_nonces_v1,
    compute_signature_v1,
    decode_master_secret_v1,
    generate_nonce_v1,
)
from apps.projects.models import Project, ProjectType

logger = logging.getLogger(__name__)
User = get_user_model()


def _signed_headers(method: str, url: str, body_bytes: bytes) -> Dict[str, str]:
    """Build outbound headers for a partner request.

    Prefers MAH-v1 signing (per-request HKDF-derived key + HMAC over canonical
    request) when both ``MQM_AUDIBLE_OUTBOUND_KEY_ID`` and
    ``MQM_AUDIBLE_OUTBOUND_SECRET_B64`` are configured. Falls back to the
    legacy static Bearer header if outbound credentials aren't set — keeps
    deploys safe during the transition period.
    """
    key_id = getattr(settings, "MQM_AUDIBLE_OUTBOUND_KEY_ID", "") or ""
    secret_b64 = getattr(settings, "MQM_AUDIBLE_OUTBOUND_SECRET_B64", "") or ""

    if not key_id or not secret_b64:
        return {
            "Authorization": f"Bearer {settings.MQM_AUDIBLE_API_KEY}",
            "Content-Type": "application/json",
            "ngrok-skip-browser-warning": "true",
        }

    # Extract the on-the-wire path+query from the URL — that's exactly what
    # the partner will sign-verify against.
    parsed = urlparse(url)
    path_and_query = parsed.path + (f"?{parsed.query}" if parsed.query else "")

    timestamp = str(int(time.time()))
    nonce = generate_nonce_v1()
    master_secret = decode_master_secret_v1(secret_b64)

    signature = compute_signature_v1(
        master_secret=master_secret,
        key_id=key_id,
        timestamp=timestamp,
        nonce=nonce,
        method=method,
        path=path_and_query,
        body_bytes=body_bytes,
    )

    return {
        "X-Api-Key": key_id,
        "X-Timestamp": timestamp,
        "X-Nonce": nonce,
        "X-Signature": signature,
        "Content-Type": "application/json",
        "ngrok-skip-browser-warning": "true",
    }


def _body_bytes(payload: Optional[Dict[str, Any]]) -> bytes:
    """Serialize a payload to bytes the same way we'll send it.

    Using a stable JSON encoding here — and using ``data=body_bytes`` on
    the requests call instead of ``json=payload`` — ensures the body we
    hash is byte-identical to the body that goes on the wire. Otherwise
    requests might re-encode (e.g., reorder keys, drop whitespace) and
    the partner's body hash wouldn't match ours.
    """
    if payload is None:
        return b""
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _eligible(project: Project) -> bool:
    if not getattr(settings, "MQM_AUDIBLE_INTEGRATION_ENABLED", False):
        return False
    return project.project_type == ProjectType.MQM_BOOKS


def _job_url(project_id: int, job_id: int, suffix: str = "") -> str:
    """Build the partner URL for a job-scoped endpoint."""
    base = settings.MQM_AUDIBLE_BASE_URL.rstrip("/")
    return f"{base}/api/v1/projects/{project_id}/jobs/{job_id}{suffix}"


def _job_eligible(job: Job) -> bool:
    """Same gating as ``_eligible`` but keyed off a Job's project."""
    if not job.project:
        return False
    return _eligible(job.project)


def _log_skipped(kind: str, job: Job) -> None:
    """Common 'why nothing fired' log for the three Job tasks."""
    logger.info(
        "mqm_audible: skipped %s: job=%s integration_enabled=%s project_type=%s",
        kind, job.id,
        getattr(settings, "MQM_AUDIBLE_INTEGRATION_ENABLED", False),
        getattr(job.project, "project_type", None) if job.project else None,
    )


_JOB_SYNC_KINDS = frozenset({
    "notify_job_status_updated",
    "notify_job_errors_submitted",
})

# 404 on these kinds means "partner hasn't committed notify_job_created
# yet" — treat as transient and retry with backoff. Other 4xx are
# permanent (malformed payload, auth, etc.) and never retried.
_RETRY_ON_404_KINDS = frozenset({
    "notify_job_status_updated",
    "notify_job_errors_submitted",
})


def _handle_partner_response(resp, kind: str, entity_id: int) -> None:
    """Common response handling for Job tasks.

    404 on kinds in ``_RETRY_ON_404_KINDS`` → raise HTTPError so Celery
         autoretry backs off + retries (handles race with notify_job_created).
    Other 4xx → log + give up (retrying a malformed request never helps).
    5xx → ``raise_for_status`` propagates so Celery autoretries.
    2xx → log success with response body, and for job-scoped kinds
           stamp ``Job.last_audible_synced_at`` so the dashboard reflects
           the successful round-trip.
    """
    if resp.status_code == 404 and kind in _RETRY_ON_404_KINDS:
        logger.warning(
            "mqm_audible: %s 404 (race-retry): entity=%s",
            kind, entity_id,
        )
        resp.raise_for_status()  # → HTTPError → autoretry kicks in
    if 400 <= resp.status_code < 500:
        logger.error(
            "mqm_audible: %s rejected: entity=%s status=%s body=%s",
            kind, entity_id, resp.status_code, resp.text[:200],
        )
        return
    resp.raise_for_status()
    logger.info(
        "mqm_audible: %s sent: entity=%s status=%s response_body=%s",
        kind, entity_id, resp.status_code, resp.text[:500],
    )
    if kind in _JOB_SYNC_KINDS:
        # bulk-update path bypasses the Job pre_save signal storm
        # (see CLAUDE.md #20). all_objects ensures we still stamp even
        # if the job was soft-deleted between request and response.
        Job.all_objects.filter(pk=entity_id).update(
            last_audible_synced_at=timezone.now(),
        )


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def notify_project_created(self, project_id: int, created_by_user_id: int) -> None:
    """Tell MQM Audible a new project was created.

    Enqueued from ``ProjectCreateAPIView`` after the local insert succeeds.
    The view returns to the caller immediately; this task runs in the
    background. Gates on the same rules as ``notify_project_deleted``:
    ``MQM_AUDIBLE_INTEGRATION_ENABLED`` must be True AND the project's
    ``project_type`` must be ``mqm_books``.
    """
    try:
        project = Project.objects.get(id=project_id)
    except Project.DoesNotExist:
        logger.warning(
            "mqm_audible: project %s vanished before notify_create; skipping",
            project_id,
        )
        return

    if not _eligible(project):
        logger.info(
            "mqm_audible: skipped notify_project_created: project=%s "
            "integration_enabled=%s project_type=%s",
            project.id,
            getattr(settings, "MQM_AUDIBLE_INTEGRATION_ENABLED", False),
            getattr(project, "project_type", None),
        )
        return

    try:
        user = User.objects.get(id=created_by_user_id)
    except User.DoesNotExist:
        logger.warning(
            "mqm_audible: created_by user %s not found; sending without identity",
            created_by_user_id,
        )
        user = None

    payload = build_project_create_payload(project, user)
    base_url = settings.MQM_AUDIBLE_BASE_URL.rstrip("/")
    url = f"{base_url}/api/v1/projects"
    body_bytes = _body_bytes(payload)

    logger.info("mqm_audible: POST %s body=%s", url, payload)
    resp = requests.post(
        url,
        headers=_signed_headers("POST", url, body_bytes),
        data=body_bytes,
        timeout=settings.MQM_AUDIBLE_TIMEOUT_SECONDS,
    )
    if 400 <= resp.status_code < 500:
        logger.error(
            "mqm_audible: project_created rejected: project=%s status=%s body=%s",
            project.id, resp.status_code, resp.text[:200],
        )
        return

    resp.raise_for_status()
    logger.info(
        "mqm_audible: project_created sent: project=%s status=%s response_body=%s",
        project.id, resp.status_code, resp.text[:500],
    )


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def notify_project_updated(self, project_id: int, updated_by_user_id: int) -> None:
    """Tell MQM Audible a project was updated.

    Enqueued from ``ProjectUpdateAPIView`` after the local update succeeds.
    The view returns to the caller immediately; this task runs in the
    background. Same gating as the other project tasks:
    ``MQM_AUDIBLE_INTEGRATION_ENABLED`` must be True AND the project's
    ``project_type`` must be ``mqm_books``.

    Sends the full project snapshot (mirror of create) so the partner can
    re-sync state without computing a diff.
    """
    try:
        project = Project.objects.get(id=project_id)
    except Project.DoesNotExist:
        logger.warning(
            "mqm_audible: project %s vanished before notify_update; skipping",
            project_id,
        )
        return

    if not _eligible(project):
        logger.info(
            "mqm_audible: skipped notify_project_updated: project=%s "
            "integration_enabled=%s project_type=%s",
            project.id,
            getattr(settings, "MQM_AUDIBLE_INTEGRATION_ENABLED", False),
            getattr(project, "project_type", None),
        )
        return

    try:
        user = User.objects.get(id=updated_by_user_id) if updated_by_user_id else None
    except User.DoesNotExist:
        logger.warning(
            "mqm_audible: updated_by user %s not found; sending without identity",
            updated_by_user_id,
        )
        user = None

    payload = build_project_update_payload(project, user)
    base_url = settings.MQM_AUDIBLE_BASE_URL.rstrip("/")
    url = f"{base_url}/api/v1/projects/{project.id}"
    body_bytes = _body_bytes(payload)

    logger.info("mqm_audible: PATCH %s body=%s", url, payload)
    resp = requests.patch(
        url,
        headers=_signed_headers("PATCH", url, body_bytes),
        data=body_bytes,
        timeout=settings.MQM_AUDIBLE_TIMEOUT_SECONDS,
    )
    if 400 <= resp.status_code < 500:
        logger.error(
            "mqm_audible: project_updated rejected: project=%s status=%s body=%s",
            project.id, resp.status_code, resp.text[:200],
        )
        return

    resp.raise_for_status()
    logger.info(
        "mqm_audible: project_updated sent: project=%s status=%s response_body=%s",
        project.id, resp.status_code, resp.text[:500],
    )


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def notify_project_deleted(self, project_id: int, deleted_by_user_id: int) -> None:
    """Tell MQM Audible a project was soft-deleted.

    Enqueued from ``ProjectDeleteAPIView`` after the local soft-delete
    succeeds. The view returns to the caller immediately; this task runs
    in the background.
    """
    try:
        project = Project.all_objects.get(id=project_id)
    except Project.DoesNotExist:
        logger.warning(
            "mqm_audible: project %s vanished before notify; skipping", project_id,
        )
        return

    if not _eligible(project):
        # Explicit log so operators can SEE why nothing fires when the
        # integration is disabled or the project isn't an mqm_books one.
        logger.info(
            "mqm_audible: skipped notify_project_deleted: project=%s "
            "integration_enabled=%s project_type=%s",
            project.id,
            getattr(settings, "MQM_AUDIBLE_INTEGRATION_ENABLED", False),
            getattr(project, "project_type", None),
        )
        return

    try:
        user = User.objects.get(id=deleted_by_user_id)
    except User.DoesNotExist:
        logger.warning(
            "mqm_audible: deleted_by user %s not found; sending without identity",
            deleted_by_user_id,
        )
        user = None

    payload = build_project_delete_payload(project, user)
    base_url = settings.MQM_AUDIBLE_BASE_URL.rstrip("/")
    url = f"{base_url}/api/v1/projects/{project.id}"
    body_bytes = _body_bytes(payload)

    logger.info(
        "mqm_audible: DELETE %s body=%s",
        url, payload,  # full body so you can see who-deleted in logs
    )
    resp = requests.delete(
        url,
        headers=_signed_headers("DELETE", url, body_bytes),
        data=body_bytes,
        timeout=settings.MQM_AUDIBLE_TIMEOUT_SECONDS,
    )
    if 400 <= resp.status_code < 500:
        logger.error(
            "mqm_audible: project_deleted rejected: project=%s status=%s body=%s",
            project.id, resp.status_code, resp.text[:200],
        )
        return

    resp.raise_for_status()
    logger.info(
        "mqm_audible: project_deleted sent: project=%s status=%s response_body=%s",
        project.id, resp.status_code, resp.text[:500],
    )


# --------------------------------------------------------------------------- #
# Job-level outbound tasks                                                    #
# --------------------------------------------------------------------------- #


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def notify_job_created(
    self, job_id: int, created_by_user_id: int, source: str = "upload",
    delivery_object_id: str = None,
) -> None:
    """Tell MQM Audible a new job was created under an mqm_books project.

    Called from ``JobCreateAPIView`` after the local insert succeeds.
    Without this, subsequent PATCH status updates 404 on the partner side
    (they have the project, not the job). Same gating as the project
    tasks — integration flag + project_type=mqm_books.

    ``source`` is ``"s3"`` or ``"upload"`` — whether the job's file was
    pulled from an S3 bucket import or uploaded directly.

    ``delivery_object_id`` is the audible_s3 ingest id
    (``AudibleS3Object.uuid``) correlated to this job's source file by
    (bucket, key, etag), or ``None`` when there's no matching ingest record.
    The consumer uses it to address ``POST /deliveries/{id}/outputs``.
    """
    try:
        job = Job.objects.get(id=job_id)
    except Job.DoesNotExist:
        logger.warning(
            "mqm_audible: job %s vanished before notify_create; skipping", job_id,
        )
        return

    if not _job_eligible(job):
        _log_skipped("notify_job_created", job)
        return

    try:
        user = User.objects.get(id=created_by_user_id)
    except User.DoesNotExist:
        logger.warning(
            "mqm_audible: created_by user %s not found; sending without identity",
            created_by_user_id,
        )
        user = None

    payload = build_job_create_payload(
        job, user, source=source, delivery_object_id=delivery_object_id,
    )
    base_url = settings.MQM_AUDIBLE_BASE_URL.rstrip("/")
    url = f"{base_url}/api/v1/projects/{job.project.id}/jobs"
    body_bytes = _body_bytes(payload)

    logger.info("mqm_audible: POST %s body=%s", url, payload)
    resp = requests.post(
        url,
        headers=_signed_headers("POST", url, body_bytes),
        data=body_bytes,
        timeout=settings.MQM_AUDIBLE_TIMEOUT_SECONDS,
    )
    if 400 <= resp.status_code < 500:
        logger.error(
            "mqm_audible: job_created rejected: job=%s status=%s body=%s",
            job.id, resp.status_code, resp.text[:200],
        )
        return

    resp.raise_for_status()
    logger.info(
        "mqm_audible: job_created sent: job=%s status=%s response_body=%s",
        job.id, resp.status_code, resp.text[:500],
    )


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def notify_job_status_updated(
    self,
    job_id: int,
    ai_processing_status: str,
    current_stage: str = None,
    completed_steps: list = None,
    failure_reason: str = None,
) -> None:
    """PATCH the partner with a job's new AI processing status.

    Called from ``apps/lqa/tasks.ai_processing_task`` on each status
    transition (pending → processing → completed | failed). For ``failed``
    transitions, pass ``failure_reason`` so the partner can surface it
    in their UI.
    """
    try:
        job = Job.all_objects.get(id=job_id)
    except Job.DoesNotExist:
        logger.warning(
            "mqm_audible: job %s vanished before notify_status; skipping", job_id,
        )
        return

    if not _job_eligible(job):
        _log_skipped("notify_job_status_updated", job)
        return

    payload = build_job_status_update_payload(
        job, ai_processing_status,
        current_stage=current_stage,
        completed_steps=completed_steps,
        failure_reason=failure_reason,
    )
    url = _job_url(job.project.id, job.id)
    body_bytes = _body_bytes(payload)
    logger.info("mqm_audible: PATCH %s body=%s", url, payload)
    resp = requests.patch(
        url, headers=_signed_headers("PATCH", url, body_bytes), data=body_bytes,
        timeout=settings.MQM_AUDIBLE_TIMEOUT_SECONDS,
    )
    _handle_partner_response(resp, "notify_job_status_updated", job.id)


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def notify_job_deleted(self, job_id: int, deleted_by_user_id: int) -> None:
    """DELETE the job on the partner side.

    Called when a job is hard- or soft-deleted on our side. Sends the
    same who-deleted identity tuple as ``notify_project_deleted`` so the
    partner can log + display it.
    """
    try:
        job = Job.all_objects.get(id=job_id)
    except Job.DoesNotExist:
        logger.warning(
            "mqm_audible: job %s vanished before notify_delete; skipping", job_id,
        )
        return

    if not _job_eligible(job):
        _log_skipped("notify_job_deleted", job)
        return

    try:
        user = User.objects.get(id=deleted_by_user_id)
    except User.DoesNotExist:
        logger.warning(
            "mqm_audible: deleted_by user %s not found; sending without identity",
            deleted_by_user_id,
        )
        user = None

    payload = build_job_delete_payload(job, user)
    url = _job_url(job.project.id, job.id)
    body_bytes = _body_bytes(payload)
    logger.info("mqm_audible: DELETE %s body=%s", url, payload)
    resp = requests.delete(
        url, headers=_signed_headers("DELETE", url, body_bytes), data=body_bytes,
        timeout=settings.MQM_AUDIBLE_TIMEOUT_SECONDS,
    )
    _handle_partner_response(resp, "notify_job_deleted", job.id)


@shared_task(
    bind=True,
    autoretry_for=(requests.RequestException,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def notify_job_errors_submitted(
    self,
    job_id: int,
    sections: list,
    quality_issues: list,
    target_word_count: int = None,
    workflow_graph_data: dict = None,
) -> None:
    """Bulk-submit AI sections + quality issues to the partner.

    Called from ``ai_processing_task`` once all AI results are persisted
    on our side. ``sections`` and ``quality_issues`` are expected to
    already be in the partner's documented shape (the caller transforms
    our ``AIProcessingResult`` rows). Body can be large (1000s of items
    per job) — Celery's serializer + Redis broker handle ~10MB cleanly;
    if you ever exceed that, chunk before calling.
    """
    try:
        job = Job.all_objects.get(id=job_id)
    except Job.DoesNotExist:
        logger.warning(
            "mqm_audible: job %s vanished before notify_errors; skipping", job_id,
        )
        return

    if not _job_eligible(job):
        _log_skipped("notify_job_errors_submitted", job)
        return

    payload = build_job_errors_payload(
        sections, quality_issues,
        target_word_count=target_word_count,
        workflow_graph_data=workflow_graph_data,
    )
    url = _job_url(job.project.id, job.id, "/errors")
    body_bytes = _body_bytes(payload)
    # Don't log the full body — it can be MBs. Log a summary instead.
    logger.info(
        "mqm_audible: POST %s sections=%d issues=%d target_words=%s body_bytes=%d",
        url, len(payload["sections"]), len(payload["quality_issues"]),
        payload.get("target_word_count"), len(body_bytes),
    )
    resp = requests.post(
        url, headers=_signed_headers("POST", url, body_bytes), data=body_bytes,
        timeout=settings.MQM_AUDIBLE_TIMEOUT_SECONDS,
    )
    _handle_partner_response(resp, "notify_job_errors_submitted", job.id)


# --------------------------------------------------------------------------- #
# Maintenance                                                                 #
# --------------------------------------------------------------------------- #


@shared_task
def cleanup_expired_mah_v1_nonces() -> int:
    """Delete expired MAH-v1 replay-protection nonces.

    Register in Celery beat once per minute via Django admin → Periodic
    Tasks → add task ``apps.mqm_audible_apis.tasks.cleanup_expired_mah_v1_nonces``
    with crontab ``* * * * *``.

    Doing this on a schedule (not per-request) keeps the verification
    path a single atomic INSERT — the UNIQUE constraint stops replays
    independently of cleanup cadence; this task just reclaims space.
    """
    deleted = cleanup_expired_nonces_v1()
    if deleted:
        logger.info("mqm_audible: cleaned up %d expired MAH-v1 nonces", deleted)
    return deleted
