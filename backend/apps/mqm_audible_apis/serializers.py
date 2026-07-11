from typing import Any, Dict, List, Optional, Tuple

from django.utils import timezone
from rest_framework import serializers

from apps.clients.models import Client


class ExternalClientSerializer(serializers.ModelSerializer):
    """
    Slim public projection of a Client for the discovery endpoint.

    Only the bare-minimum fields a partner system needs to enumerate the
    tenants it can act on. Internal audit fields (`is_deleted`, etc.) are
    stripped.
    """

    class Meta:
        model = Client
        fields = ["id", "uuid", "slug", "name", "is_active", "created_at", "updated_at"]
        read_only_fields = fields


# --------------------------------------------------------------------------- #
# Outbound MQM Audible — request body builders                                #
# --------------------------------------------------------------------------- #


def build_project_delete_payload(project, deleted_by_user) -> Dict[str, Any]:
    """Body for DELETE /api/v1/projects/{id} on the MQM Audible partner API.

    Includes our own project ``uuid`` + ``slug`` (so the partner can store
    and echo them back) and three identity formats for the user who
    deleted it (so the partner can pick whichever they prefer to store).
    The partner endpoint accepts unknown keys without 400, so this is
    a superset until they finalize field names.
    """
    # TODO(partner-fields): confirm exact field names with MQM Audible team.
    return {
        # Our project identifiers — partner stores + echoes these so we can
        # round-trip our public IDs across the integration.
        "uuid": getattr(project, "uuid", "") or "",
        "slug": getattr(project, "slug", "") or "",
        # Who-deleted identity (all three formats; partner picks one to store).
        "deleted_by": _display_name(deleted_by_user),
        "deleted_by_email": getattr(deleted_by_user, "email", "") or "",
        "deleted_by_uuid": getattr(deleted_by_user, "uuid", "") or "",
        # Soft-delete metadata.
        "is_deleted": True,
        "deleted_at": _iso(
            getattr(project, "deleted_at", None) or timezone.now()
        ),
    }


def build_project_create_payload(project, created_by_user) -> Dict[str, Any]:
    """Body for POST /api/v1/projects on the MQM Audible partner API.

    Shape matches the partner's create contract (per their connection-test
    script): integer id, project_name, description, mosaiq_user identity
    triple, client_id + client_name, and the source/target language arrays.
    Also includes our own ``uuid`` + ``slug`` for symmetry with the delete
    payload so the partner can choose to store either identifier scheme.
    """
    client_profile = getattr(project, "client", None)
    client = getattr(client_profile, "client", None) if client_profile else None
    return {
        "id": project.id,
        "uuid": getattr(project, "uuid", "") or "",
        "slug": getattr(project, "slug", "") or "",
        "project_name": project.project_name,
        "description": getattr(project, "description", "") or "",
        # Identity triple matches the delete/update payloads so the partner
        # can use a uniform schema across all three events.
        "mosaiq_user_id": getattr(created_by_user, "id", None),
        "mosaiq_user_email": getattr(created_by_user, "email", "") or "",
        "created_by": _display_name(created_by_user),
        "created_by_name": _display_name(created_by_user),
        "created_by_email": getattr(created_by_user, "email", "") or "",
        "created_by_uuid": getattr(created_by_user, "uuid", "") or "",
        "client_id": client.id if client else None,
        "client_name": getattr(client, "name", None) if client else None,
        "source_languages": [
            {
                "id": lang.id,
                "name": getattr(lang, "name", "") or "",
                "code": getattr(lang, "code", "") or "",
                "direction": getattr(lang, "direction", "") or "",
            }
            for lang in project.source_languages.all()
        ],
        "target_languages": [
            {
                "id": lang.id,
                "name": getattr(lang, "name", "") or "",
                "code": getattr(lang, "code", "") or "",
                "direction": getattr(lang, "direction", "") or "",
            }
            for lang in project.target_languages.all()
        ],
        "project_type": project.project_type,
        "created_at": _iso(getattr(project, "created_at", None) or timezone.now()),
    }


def build_project_update_payload(project, updated_by_user) -> Dict[str, Any]:
    """Body for PATCH /api/v1/projects/{id} on the MQM Audible partner API.

    Mirrors the create payload (full project snapshot — partner re-syncs
    everything) and adds the updater identity triple plus ``updated_at``.
    ``mosaiq_user_*`` / ``created_by_name`` follow the create payload's
    "current actor" semantics, so on update they refer to the updater.
    """
    client_profile = getattr(project, "client", None)
    client = getattr(client_profile, "client", None) if client_profile else None
    return {
        "id": project.id,
        "uuid": getattr(project, "uuid", "") or "",
        "slug": getattr(project, "slug", "") or "",
        "project_name": project.project_name,
        "description": getattr(project, "description", "") or "",
        "mosaiq_user_id": getattr(updated_by_user, "id", None),
        "mosaiq_user_email": getattr(updated_by_user, "email", "") or "",
        "updated_by_name": _display_name(updated_by_user),
        "updated_by_email": getattr(updated_by_user, "email", "") or "",
        "updated_by_uuid": getattr(updated_by_user, "uuid", "") or "",
        "client_id": client.id if client else None,
        "client_name": getattr(client, "name", None) if client else None,
        "source_languages": [
            {
                "id": lang.id,
                "name": getattr(lang, "name", "") or "",
                "code": getattr(lang, "code", "") or "",
                "direction": getattr(lang, "direction", "") or "",
            }
            for lang in project.source_languages.all()
        ],
        "target_languages": [
            {
                "id": lang.id,
                "name": getattr(lang, "name", "") or "",
                "code": getattr(lang, "code", "") or "",
                "direction": getattr(lang, "direction", "") or "",
            }
            for lang in project.target_languages.all()
        ],
        "project_type": project.project_type,
        "created_at": _iso(getattr(project, "created_at", None)),
        "updated_at": _iso(
            getattr(project, "updated_at", None) or timezone.now()
        ),
    }


def _display_name(user) -> str:
    if user is None:
        return ""
    first = getattr(user, "first_name", "") or ""
    last = getattr(user, "last_name", "") or ""
    full = f"{first} {last}".strip()
    return full or getattr(user, "email", "") or ""


def _iso(dt) -> Optional[str]:
    if not dt:
        return None
    return dt.isoformat()


# --------------------------------------------------------------------------- #
# Outbound MQM Audible — Job endpoint payload builders                        #
# --------------------------------------------------------------------------- #


def _safe_segments_count(job) -> int:
    """Best-effort segment count for a job. Tries three sources in order:

    1. Caller-annotated ``ai_count`` (if a queryset annotated it).
    2. ``LQAFileProcessing.total_segments`` (set at job-start time, BEFORE
       any AIProcessingResult rows exist — important for early lifecycle
       notifications like notify_job_created / status=in-progress).
    3. ``AIProcessingResult`` row count (correct after AI completes).

    Never raises — returns 0 if every source is unreachable.
    """
    annotated = getattr(job, "ai_count", None)
    if annotated is not None:
        return int(annotated)
    try:
        fp = getattr(job, "lqa_file_processing", None)
        if fp and getattr(fp, "total_segments", None):
            return int(fp.total_segments)
    except Exception:  # noqa: BLE001
        pass
    try:
        return int(job.ai_processing_results.count())
    except Exception:
        return 0


def _lang_dict(lang) -> Optional[Dict[str, Any]]:
    """Serialize a Language model row into the partner's expected shape."""
    if lang is None:
        return None
    return {
        "id": lang.id,
        "name": getattr(lang, "name", "") or "",
        "code": getattr(lang, "code", "") or "",
        "direction": getattr(lang, "direction", "") or "",
    }


def _file_metadata(job) -> Dict[str, Any]:
    """Compact snapshot of the source file the job is running on.

    Pulled from ``Job.file_upload`` (a ``FileUpload``) and the one-to-one
    ``Job.file_processing`` (``LQAFileProcessing``) so the partner can
    surface "what file is this job working on" without a follow-up call.
    Best-effort — a missing FileUpload / missing-on-disk source / unset
    file_processing row should never block notify_job_created.
    """
    fu = getattr(job, "file_upload", None)
    try:
        fp = getattr(job, "file_processing", None)
    except Exception:  # noqa: BLE001 — reverse OneToOne can raise DoesNotExist
        fp = None

    file_name = ""
    extension = ""
    category = ""
    file_size_bytes: Optional[int] = None
    headers: Dict[str, Any] = {}
    file_upload_id: Optional[int] = None
    file_upload_uuid = ""
    parse_status = ""

    if fu is not None:
        file_upload_id = getattr(fu, "id", None)
        file_upload_uuid = getattr(fu, "uuid", "") or ""
        file_name = getattr(fu, "file_name", "") or ""
        extension = (getattr(fu, "file_type", "") or "").lower()
        parse_status = getattr(fu, "parse_status", "") or ""
        if getattr(fu, "is_excel_file", False):
            category = "excel"
        elif getattr(fu, "is_csv_file", False):
            category = "csv"
        elif getattr(fu, "is_xliff_file", False):
            category = "xliff"
        try:
            file_size_bytes = fu.file_source.size if fu.file_source else None
        except (OSError, ValueError):
            # File missing on disk (cleanup cron ran, or local-dev volume
            # wiped) — partner gets None instead of a 500.
            file_size_bytes = None
        try:
            headers = dict(fu.headers or {})
        except Exception:  # noqa: BLE001 — JSONField is dict, but be safe
            headers = {}

    sheet_name = getattr(fp, "sheet_name", None) if fp else None
    src_column = (
        (getattr(fp, "src_column", None) if fp else None)
        or getattr(job, "source_column", None)
    )
    trg_column = (
        (getattr(fp, "trg_column", None) if fp else None)
        or getattr(job, "target_column", None)
    )

    # Book metadata (title / subtitle / description) is extracted by the v2
    # parser from <group id="metadata"> in XLIFF 2.0 book files and cached on
    # FileUpload.headers. Files without that group simply yield empty dicts.
    book_meta = headers.get("book_metadata") or {}
    empty = {"source": "", "target": ""}

    return {
        "file_upload_id": file_upload_id,
        "file_upload_uuid": file_upload_uuid,
        "file_name": file_name,
        "extension": extension,
        "file_type": category,
        "file_size_bytes": file_size_bytes,
        "parse_status": parse_status,
        "total_segments": _safe_segments_count(job),
        "source_column": src_column,
        "target_column": trg_column,
        "sheet_name": sheet_name,
        "title": book_meta.get("title") or empty,
        "subtitle": book_meta.get("subtitle") or empty,
        "description": book_meta.get("description") or empty,
        "headers": headers,
    }


def build_job_create_payload(
    job, created_by_user, source: str = "upload",
    delivery_object_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Body for POST /api/v1/projects/{project_id}/jobs.

    Mirrors the project-create payload shape (id + uuid + slug + identity
    triple + created_at) and adds job-specific fields: parent project_id,
    language pair, segment / word counts, AI model selections, initial
    AI processing status. The partner accepts unknown keys without 400,
    so this is a deliberate superset until they finalize their schema.

    ``source`` is ``"s3"`` or ``"upload"`` — where the job's file came from.
    """
    project = getattr(job, "project", None)
    ai1_provider = getattr(job, "ai1_provider", None)
    ai2_provider = getattr(job, "ai2_provider", None)
    return {
        "id": job.id,
        "uuid": getattr(job, "uuid", "") or "",
        "slug": getattr(job, "slug", "") or "",
        "project_id": project.id if project else None,
        "job_name": getattr(job, "name", "") or "",
        "source_language": _lang_dict(getattr(job, "source_language", None)),
        "target_language": _lang_dict(getattr(job, "target_language", None)),
        "total_segments": _safe_segments_count(job),
        "total_words": int(getattr(job, "total_words_count", 0) or 0),
        "ai1_provider": getattr(ai1_provider, "provider", None) if ai1_provider else None,
        "ai1_model": getattr(job, "ai1_model_name", "") or "",
        "ai2_provider": getattr(ai2_provider, "provider", None) if ai2_provider else None,
        "ai2_model": getattr(job, "ai2_model_name", "") or "",
        "ai_processing_status": getattr(job, "ai_processing_status", "") or "created",
        "mosaiq_user_id": getattr(created_by_user, "id", None),
        "mosaiq_user_email": getattr(created_by_user, "email", "") or "",
        "created_by_name": _display_name(created_by_user),
        "created_at": _iso(getattr(job, "created_at", None) or timezone.now()),
        "source": source,
        "delivery_object_id": delivery_object_id,
        "metadata": _file_metadata(job),
    }


def build_job_status_update_payload(
    job,
    ai_processing_status: str,
    current_stage: Optional[str] = None,
    completed_steps: Optional[list] = None,
    failure_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Body for PATCH /api/v1/projects/{pid}/jobs/{jid} (status update).

    Mirrors the partner's documented body shape, plus our ``uuid``/``slug``
    so they can echo us back. ``ai_processing_status`` is one of
    ``pending`` / ``processing`` / ``completed`` / ``failed``;
    ``ai_failure_reason`` is included only when status == ``failed`` AND
    a reason was supplied.
    """
    payload: Dict[str, Any] = {
        "uuid": getattr(job, "uuid", "") or "",
        "slug": getattr(job, "slug", "") or "",
        "ai_processing_status": ai_processing_status,
        # Job has no `total_segments` field — derive it from the
        # AIProcessingResult related set instead. One COUNT query per task
        # firing is negligible.
        "total_segments": _safe_segments_count(job),
        # The Job model field is `total_words_count`, NOT `total_words` —
        # easy to get wrong since the JSON key is `total_words`.
        "total_words": int(getattr(job, "total_words_count", 0) or 0),
    }
    if current_stage is not None:
        payload["current_stage"] = current_stage
    if completed_steps is not None:
        payload["completed_steps"] = list(completed_steps)
    if ai_processing_status == "failed" and failure_reason:
        payload["ai_failure_reason"] = failure_reason
    return payload


def build_job_delete_payload(job, deleted_by_user) -> Dict[str, Any]:
    """Body for DELETE /api/v1/projects/{pid}/jobs/{jid}.

    Same who-deleted identity shape as ``build_project_delete_payload``,
    keyed off the job rather than the project.
    """
    return {
        "uuid": getattr(job, "uuid", "") or "",
        "slug": getattr(job, "slug", "") or "",
        "deleted_by": _display_name(deleted_by_user),
        "deleted_by_email": getattr(deleted_by_user, "email", "") or "",
        "deleted_by_uuid": getattr(deleted_by_user, "uuid", "") or "",
        "is_deleted": True,
        "deleted_at": _iso(
            getattr(job, "deleted_at", None) or timezone.now()
        ),
    }


def build_job_errors_payload(
    sections: list,
    quality_issues: list,
    target_word_count: Optional[int] = None,
    workflow_graph_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Body for POST /api/v1/projects/{pid}/jobs/{jid}/errors.

    Bulk submission of AI sections + quality issues. The caller is
    responsible for transforming our ``AIProcessingResult`` rows into the
    partner's documented section + quality_issue schema before invoking;
    this helper just shapes the envelope.
    """
    payload: Dict[str, Any] = {
        "sections": list(sections),
        "quality_issues": list(quality_issues),
    }
    if target_word_count is not None:
        payload["target_word_count"] = int(target_word_count)
    if workflow_graph_data is not None:
        payload["workflow_graph_data"] = workflow_graph_data
    return payload


# --------------------------------------------------------------------------- #
# AIProcessingResult → partner schema transformation                          #
# --------------------------------------------------------------------------- #


def build_job_errors_from_ai_results(job) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Walk ``AIProcessingResult`` rows for ``job`` and shape them into the
    partner's ``(sections, quality_issues)`` tuple.

    - ``sections``       — every AI result row (segments **with** and
                           **without** errors are both included).
    - ``quality_issues`` — one entry per **non-TM-suppressed populated
                           error slot** (CLAUDE.md rule #15: any new
                           error-count filter on ``AIProcessingResult``
                           MUST exclude ``error_N_is_tm_suppressed=True``).

    Used by both the outbound push (``notify_job_errors_submitted``) and
    the inbound pull (``ExternalJobAIResultsAPIView``) so the partner-side
    view of the data is consistent whichever way they receive it.
    """
    # Lazy import — avoids any chance of an import cycle with apps.lqa.
    from apps.lqa.models import AIProcessingResult

    rows = AIProcessingResult.objects.filter(job=job).order_by("segment_order")

    sections: List[Dict[str, Any]] = []
    quality_issues: List[Dict[str, Any]] = []

    for r in rows:
        segment_id = str(r.segment_order)
        sections.append({
            "segment_id": segment_id,
            "source_text": r.original_source or "",
            "target_text": r.original_target or "",
            # Fall back to original_target when AI didn't propose an edit so
            # downstream consumers always have a usable string to render.
            "edited_target_text": r.edited_target or r.original_target or "",
        })

        for n in (1, 2, 3):
            if getattr(r, f"error_{n}_is_tm_suppressed", False):
                continue
            category = getattr(r, f"error_{n}_category", "") or ""
            if not category:
                continue
            quality_issues.append({
                "segment_id": segment_id,
                "category": category,
                "severity": getattr(r, f"error_{n}_severity", "") or "",
                "rationale": getattr(r, f"rationale_{n}", "") or "",
                "reviewer_name": "MosAIQ AI Agent",
            })

    return sections, quality_issues
