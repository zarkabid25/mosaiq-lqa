"""
Request and response serializers for the M-Editor public API.

Shapes mirror `documents/mqm-editor/Api List.yml` exactly. Field names are
copied verbatim (including `clientId` / `projectId` camelCase and the
`assignement_id` spec typo per Q3) so M-Editor doesn't have to remap.

M-Editor jobs run a two-agent pipeline (no human review). Status
lifecycle:

    created -> ai_1_processing -> ai_2_processing -> completed

Four states. The DB-level ``Job.ai_processing_status`` only knows
``in-progress`` / ``completed`` / ``failed`` etc. — it does NOT mark the
Agent 1 → Agent 2 boundary. We recover the boundary at read time by
inspecting ``Job.current_step``, which the AI pipeline updates with
progress strings like ``"Agent-1 processing N/M segments"`` and
``"Agent-2 reviewing N/M error segments"``. The substring match is
guarded by ``ai_processing_status`` being a live processing value, so
the B1 bug (``current_step`` matches ``"completed"`` after the wizard
finishes, long before AI runs) does not fire here. M-Editor jobs skip
R1 / Translator / R2 / Arbitrator entirely — once the pipeline finishes
the job is ``completed``.
"""
from __future__ import annotations

from typing import Any, Optional

from rest_framework import serializers
from rest_framework.response import Response


# ---------------------------------------------------------------------------
# M-Editor job status lifecycle
# ---------------------------------------------------------------------------

M_EDITOR_STATUS_CREATED = "created"
M_EDITOR_STATUS_AI_1_PROCESSING = "ai_1_processing"
M_EDITOR_STATUS_AI_2_PROCESSING = "ai_2_processing"
M_EDITOR_STATUS_COMPLETED = "completed"

# Retained for any caller still importing the collapsed name — it now maps
# to AI-1 (Agent 1 is always the first agent to run, so when the pipeline
# is live but we can't yet tell which agent is active, AI-1 is the safe
# default).
M_EDITOR_STATUS_AI_PROCESSING = M_EDITOR_STATUS_AI_1_PROCESSING

M_EDITOR_STATUS_CHOICES = [
    M_EDITOR_STATUS_CREATED,
    M_EDITOR_STATUS_AI_1_PROCESSING,
    M_EDITOR_STATUS_AI_2_PROCESSING,
    M_EDITOR_STATUS_COMPLETED,
]


# ---------------------------------------------------------------------------
# Output batch result enums (per Api List.yml OutputBatchResultItem
# / OutputBatchIssue)
# ---------------------------------------------------------------------------

OUTPUT_STATUS_UPDATED = "updated"
OUTPUT_STATUS_FAILED = "failed"
OUTPUT_STATUS_NO_ERROR = "no_error"
OUTPUT_STATUS_CHOICES = [OUTPUT_STATUS_UPDATED, OUTPUT_STATUS_FAILED, OUTPUT_STATUS_NO_ERROR]

OUTPUT_SEVERITY_CRITICAL = "critical"
OUTPUT_SEVERITY_MAJOR = "major"
OUTPUT_SEVERITY_MINOR = "minor"
OUTPUT_SEVERITY_NEUTRAL = "neutral"
OUTPUT_SEVERITY_CHOICES = [
    OUTPUT_SEVERITY_MAJOR,
    OUTPUT_SEVERITY_MINOR,
    OUTPUT_SEVERITY_NEUTRAL,
    OUTPUT_SEVERITY_CRITICAL,
]


# ---------------------------------------------------------------------------
# Error envelope
# ---------------------------------------------------------------------------


def error_response(
    code: str,
    message: str,
    status_code: int,
    request: Any = None,
    details: Optional[dict] = None,
) -> Response:
    """
    Build the canonical error response body. Shape is shared by all 6
    endpoints (interim shape pending Q2 / Argos's ErrorBody publication).

    ``requestId`` is read from ``request.META`` if the
    ``StandardResponseMiddleware`` has populated it; falls back to None.
    """
    body = {
        "code": code,
        "message": message,
        "details": details,
        "requestId": _request_id(request),
    }
    return Response(body, status=status_code)


def _request_id(request: Any) -> Optional[str]:
    if request is None:
        return None
    meta = getattr(request, "META", None) or {}
    return (
        meta.get("HTTP_X_REQUEST_ID")
        or meta.get("X-Request-ID")
        or getattr(request, "request_id", None)
    )


# ---------------------------------------------------------------------------
# File upload (2.1)
# ---------------------------------------------------------------------------


class FileUploadRequestSerializer(serializers.Serializer):
    """Multipart form: file (required)."""

    file = serializers.FileField(required=True)


class FileUploadMetadataSerializer(serializers.Serializer):
    """JSON-file metadata extracted from the InputBatchFile envelope."""

    batch_id = serializers.CharField(allow_blank=True)
    sourceLanguage = serializers.CharField(allow_blank=True)
    targetLanguage = serializers.CharField(allow_blank=True)
    segment_count = serializers.IntegerField()
    total_words = serializers.IntegerField()


class FileUploadResponseSerializer(serializers.Serializer):
    """Matches the spec FileUploadResponse object.

    For tabular formats (csv / xlsx / xls) the response carries ``headers``
    (the column-name list pulled from the file). For JSON uploads, the
    response carries ``metadata`` (the InputBatchFile envelope:
    ``batch_id``, ``sourceLanguage``, ``targetLanguage``,
    ``segment_count``, ``total_words``). Exactly one of
    ``headers`` / ``metadata`` is populated per response.
    """

    id = serializers.IntegerField()
    file_name = serializers.CharField()
    headers = serializers.ListField(
        child=serializers.CharField(), required=False
    )
    metadata = FileUploadMetadataSerializer(required=False)
    file_type = serializers.ChoiceField(choices=["csv", "xlsx", "xls", "json"])


# ---------------------------------------------------------------------------
# AI providers (2.2)
# ---------------------------------------------------------------------------


class AIProviderModelSerializer(serializers.Serializer):
    """Matches the spec AIProviderModel object."""

    model_id = serializers.CharField()
    provider = serializers.CharField()
    model_name = serializers.CharField()
    is_active = serializers.BooleanField()


# ---------------------------------------------------------------------------
# Quality frameworks (2.3)
# ---------------------------------------------------------------------------


class QualityFrameworkSerializer(serializers.Serializer):
    """Matches the spec QualityFramework object."""

    id = serializers.IntegerField()
    clientId = serializers.CharField()  # echoes the input tms_client_id
    name = serializers.CharField()
    is_default = serializers.BooleanField()
    createdAt = serializers.DateTimeField()


# ---------------------------------------------------------------------------
# Term bases (M-Editor surface — not in Api List.yml directly)
# ---------------------------------------------------------------------------


class TermBaseConfigSerializer(serializers.Serializer):
    """Shape mirrors QualityFrameworkSerializer for consistency.

    `clientId` echoes the input tms_client_id. `source_language` /
    `target_language` are BCP-47 codes (e.g. "en-US") or null when the
    config isn't language-pair scoped.
    """

    id = serializers.IntegerField()
    clientId = serializers.CharField()
    name = serializers.CharField()
    is_default = serializers.BooleanField()
    is_processed = serializers.BooleanField()
    source_language = serializers.CharField(allow_null=True)
    target_language = serializers.CharField(allow_null=True)
    createdAt = serializers.DateTimeField()


# ---------------------------------------------------------------------------
# Style guides (M-Editor surface — not in Api List.yml directly)
# ---------------------------------------------------------------------------


class StyleGuideConfigSerializer(serializers.Serializer):
    """Shape matches TermBaseConfigSerializer for symmetry."""

    id = serializers.IntegerField()
    clientId = serializers.CharField()
    name = serializers.CharField()
    is_default = serializers.BooleanField()
    is_processed = serializers.BooleanField()
    source_language = serializers.CharField(allow_null=True)
    target_language = serializers.CharField(allow_null=True)
    createdAt = serializers.DateTimeField()


# ---------------------------------------------------------------------------
# Job create / job status (2.4 / 2.5)
# ---------------------------------------------------------------------------


class JobCreateRequestSerializer(serializers.Serializer):
    """
    Input body for POST /api/m-editor/jobs/. Field names match the spec's
    JobCreateRequest, including the `assignement_id` typo (Q3).

    Deviation from spec: `ai_batch_size` is OPTIONAL here. The spec marks it
    required but M-Editor jobs use the platform default (700) and Argos has
    no use case for overriding it in Phase 1. If sent, the value is honored.
    """

    projectId = serializers.CharField(required=True, max_length=64)
    clientId = serializers.CharField(required=True, max_length=64)
    batch_file_id = serializers.IntegerField(required=True)
    quality_framework = serializers.IntegerField(required=True)

    # Optional
    ai_batch_size = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    assignement_id = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=128
    )
    source_language = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=16
    )
    target_language = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=16
    )
    ai_provider_model_1 = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=128
    )
    ai_provider_model_2 = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=128
    )


class JobResponseSerializer(serializers.Serializer):
    """
    Output body for POST /api/m-editor/jobs/ and GET
    /api/m-editor/jobs/{jobId}/. Matches the spec JobResponse.

    `status` follows the M-Editor lifecycle (see module docstring) — values
    are restricted to M_EDITOR_STATUS_CHOICES. `ai_provider_model_3` echoes
    the request (POST path) or is null (GET path — not persisted at the DB
    level in Phase 1). `response_file_id` is null until the result pipeline
    lands in a follow-up phase.
    """

    jobId = serializers.CharField()
    clientId = serializers.CharField()
    projectId = serializers.CharField()
    status = serializers.ChoiceField(choices=M_EDITOR_STATUS_CHOICES)
    ai_provider_model_1 = serializers.CharField(allow_null=True)
    ai_provider_model_2 = serializers.CharField(allow_null=True)
    createdAt = serializers.DateTimeField()
    response_file_id = serializers.CharField(allow_null=True)


# ---------------------------------------------------------------------------
# Output batch result file (Api List.yml OutputBatchResultFile)
# ---------------------------------------------------------------------------


class OutputBatchIssueSerializer(serializers.Serializer):
    """Matches the spec OutputBatchIssue object."""

    category = serializers.CharField()
    severity = serializers.ChoiceField(choices=OUTPUT_SEVERITY_CHOICES)
    comment = serializers.CharField(allow_blank=True)


class OutputBatchResultItemSerializer(serializers.Serializer):
    """Matches the spec OutputBatchResultItem object.

    `segmentSig` and `targetId` round-trip from the input batch file
    (preserved by `GenericFileParser._parse_json` as the `Segment ID` /
    `Target ID` DataFrame columns).
    """

    segmentSig = serializers.CharField()
    targetId = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=OUTPUT_STATUS_CHOICES)
    suggestion = serializers.CharField(allow_blank=True, required=False)
    issues = OutputBatchIssueSerializer(many=True, required=False)


class OutputBatchResultFileSerializer(serializers.Serializer):
    """Matches the spec OutputBatchResultFile object.

    `id` echoes the `response_file_id` issued at job creation. `batch_id`
    echoes the INPUT batch file's top-level `id` so M-Editor can correlate
    the result back to the batch it sent — the two ids are independent
    (`id` identifies the result file, `batch_id` identifies the input
    batch). `results` is an array of per-segment outcomes.
    """

    id = serializers.CharField()
    batch_id = serializers.CharField(allow_blank=True)
    results = OutputBatchResultItemSerializer(many=True)


# ---------------------------------------------------------------------------
# Test endpoint: tag-tenant
# ---------------------------------------------------------------------------


class TagTenantRequestSerializer(serializers.Serializer):
    """Input body for POST /api/m-editor/_test/tag-tenant/.

    Both ids are internal integer PKs (Client.id / Project.id), not the
    external tms_*_id strings — this endpoint is what populates those.
    """

    client_id = serializers.IntegerField(required=True, min_value=1)
    project_id = serializers.IntegerField(required=True, min_value=1)
