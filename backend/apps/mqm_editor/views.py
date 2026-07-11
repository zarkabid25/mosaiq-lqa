"""
M-Editor public API views — the 6 endpoints from `documents/mqm-editor/Api List.yml`.

All endpoints are unauthenticated (Phase 1 posture). Each view explicitly
sets ``authentication_classes = []`` to defeat the project-wide
``DualUserJWTAuthentication`` + ``ApiKeyAuthentication`` defaults
(``REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]`` in
``config/settings.py``). Permission is ``AllowAny``.

Storage strategy: this app owns no models. Job rows live in
``apps.jobs.Job``, files in ``apps.lqa.FileUpload`` — both attributed to a
single seeded system user (``m_editor_system@aurix.local``) so all
M-Editor activity can be filtered with one user lookup.

See ``documents/mqm-editor/DESIGN-mqm-editor-app-phase-1.md`` for the
full design rationale, identity-resolution flow, and error taxonomy.
"""
from __future__ import annotations

import io
import json
import logging
import shlex
import uuid as _uuid
from typing import Optional

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import FileResponse, Http404
from django.test import Client as DjangoTestClient
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status as http_status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.ai_providers.models import AIProvider
from apps.clients.models import Client
from apps.common.ai_model_config import get_all_models
from apps.common.identifiers import generate_uuid
from apps.jobs.models import Job
from apps.lqa.models import FileUpload
from apps.lqa.services.file_parser_service_v2 import FileParserServiceV2
from apps.mqm_editor.serializers import (
    AIProviderModelSerializer,
    FileUploadRequestSerializer,
    FileUploadResponseSerializer,
    JobCreateRequestSerializer,
    JobResponseSerializer,
    M_EDITOR_STATUS_AI_1_PROCESSING,
    M_EDITOR_STATUS_AI_2_PROCESSING,
    M_EDITOR_STATUS_CHOICES,
    M_EDITOR_STATUS_COMPLETED,
    M_EDITOR_STATUS_CREATED,
    OUTPUT_STATUS_NO_ERROR,
    OUTPUT_STATUS_UPDATED,
    OutputBatchResultFileSerializer,
    QualityFrameworkSerializer,
    StyleGuideConfigSerializer,
    TagTenantRequestSerializer,
    TermBaseConfigSerializer,
    error_response,
)
from apps.projects.models import Project
from apps.quality.models import QualityFramework
from apps.style_guide.models import StyleGuideConfig
from apps.term_base.models import TermBaseConfig

logger = logging.getLogger(__name__)
User = get_user_model()

SYSTEM_USER_EMAIL = "m_editor_system@aurix.local"
SWAGGER_TAG = "MQM Editor (Public API)"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _system_user():
    """Resolve the seeded system user. Raises if the migration hasn't run."""
    return User.objects.get(email=SYSTEM_USER_EMAIL)


# ---------------------------------------------------------------------------
# 1) POST /api/m-editor/file-upload/
# ---------------------------------------------------------------------------


class MEditorFileUploadView(APIView):
    """Accept a batch file (JSON / CSV / XLSX / XLS), return its id + headers."""

    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]

    @swagger_auto_schema(
        operation_id="mqm_editor_file_upload",
        operation_summary="Upload a batch file for M-Editor",
        operation_description=(
            "Accepts a JSON / CSV / XLSX / XLS file via multipart/form-data. "
            "Validates the file via the existing v2 parser pipeline and "
            "persists a FileUpload row owned by the system user. Returns the "
            "integer file id that subsequent POST /jobs/ uses as "
            "`batch_file_id`. No authentication required."
        ),
        manual_parameters=[
            openapi.Parameter(
                "file",
                openapi.IN_FORM,
                description="Binary file (JSON, CSV, XLSX, XLS).",
                type=openapi.TYPE_FILE,
                required=True,
            ),
        ],
        responses={
            201: openapi.Response(
                description=(
                    "File uploaded and validated. Tabular formats "
                    "(csv / xlsx / xls) carry the column-name list in "
                    "``headers``. JSON uploads carry a ``metadata`` "
                    "summary (batch id + language pair + segment / "
                    "word counts)."
                ),
                examples={
                    "application/json": {
                        "id": 42,
                        "file_name": "argos_batch.json",
                        "metadata": {
                            "batch_id": "argos_batch_001",
                            "sourceLanguage": "en-US",
                            "targetLanguage": "fr-FR",
                            "segment_count": 50,
                            "total_words": 234,
                        },
                        "file_type": "json",
                    }
                },
            ),
            400: "INVALID_REQUEST_BODY or FILE_PARSE_FAILED",
            500: "INTERNAL_ERROR",
        },
        tags=[SWAGGER_TAG],
    )
    def post(self, request):
        request_ser = FileUploadRequestSerializer(data=request.data)
        if not request_ser.is_valid():
            return error_response(
                "INVALID_REQUEST_BODY",
                "Missing or invalid file in multipart body.",
                http_status.HTTP_400_BAD_REQUEST,
                request=request,
                details=request_ser.errors,
            )

        file_obj = request_ser.validated_data["file"]

        try:
            result = FileParserServiceV2.process_bulk_upload(
                files=[file_obj],
                user=_system_user(),
            )
        except User.DoesNotExist:
            logger.error("M-Editor system user missing — has migration 0001 run?")
            return error_response(
                "INTERNAL_ERROR",
                "System user not provisioned. Run migrations.",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )
        except Exception:
            logger.exception("M-Editor file-upload: unexpected error")
            return error_response(
                "INTERNAL_ERROR",
                "Unexpected error processing file upload.",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )

        per_file = (result.get("files") or [None])[0]
        if per_file is None or per_file.get("parse_status") == "failed":
            return error_response(
                "FILE_PARSE_FAILED",
                "File failed validation.",
                http_status.HTTP_400_BAD_REQUEST,
                request=request,
                details=per_file or {},
            )

        try:
            file_upload = FileUpload.objects.get(id=per_file["id"])
        except FileUpload.DoesNotExist:
            logger.error("v2 service reported success but FileUpload id missing")
            return error_response(
                "INTERNAL_ERROR",
                "File persisted but row not found.",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )

        # Derive file_type from the filename — the spec response enum is
        # narrow (csv/xlsx/xls/json) while the parser's internal `format`
        # key uses a wider taxonomy (xliff, mqxliff, etc.) that doesn't
        # belong on this surface.
        file_type = _infer_file_type(file_upload.file_name)

        body = {
            "id": file_upload.id,
            "file_name": file_upload.file_name,
            "file_type": file_type,
        }
        if file_type == "json":
            body["metadata"] = _json_metadata(file_upload.headers or {})
        else:
            body["headers"] = _header_names(file_upload.headers or {})
        return Response(
            FileUploadResponseSerializer(body).data,
            status=http_status.HTTP_201_CREATED,
        )


def _infer_file_type(file_name: str) -> str:
    name = (file_name or "").lower()
    for ext in ("xlsx", "xls", "csv", "json"):
        if name.endswith(f".{ext}"):
            return ext
    return "csv"


def _header_names(headers_dict: dict) -> list:
    """Extract a plain list of column names from the headers JSON.

    The v2 parser stores variable shapes in ``FileUpload.headers``
    depending on format (tabular → ``{"columns": [...]}``, XLIFF →
    language metadata, etc.). We try a few common keys and fall back to
    the JSON's own string values to keep the spec response shape stable.
    """
    if not headers_dict:
        return []
    for key in ("columns", "headers", "column_names"):
        val = headers_dict.get(key)
        if isinstance(val, list):
            return [str(v) for v in val]
    # Fallback: stringify scalar values (e.g. XLIFF source_language / target_language)
    return [str(v) for v in headers_dict.values() if isinstance(v, (str, int))]


def _json_metadata(headers_dict: dict) -> dict:
    """Project the JSON-file metadata block out of ``FileUpload.headers``.

    For JSON uploads the v2 parser stores the InputBatchFile envelope
    fields (batch id + language pair + segment / word counts) alongside
    the canonical column list. The column list is always ``["Source",
    "Target"]`` (the parser normalises every JSON to that shape), so
    exposing it on the upload response is useless — callers see the real
    file's metadata here instead.
    """
    return {
        "batch_id": str(headers_dict.get("batch_id") or ""),
        "sourceLanguage": str(headers_dict.get("source_language") or ""),
        "targetLanguage": str(headers_dict.get("target_language") or ""),
        "segment_count": int(headers_dict.get("segment_count") or 0),
        "total_words": int(headers_dict.get("total_words") or 0),
    }


# ---------------------------------------------------------------------------
# 2) GET /api/m-editor/ai-providers/
# ---------------------------------------------------------------------------


class MEditorAIProvidersView(APIView):
    """Flat list of AI models, one entry per (provider, model) pair."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="mqm_editor_ai_providers",
        operation_summary="List available AI provider models",
        operation_description=(
            "Returns a flattened list of all models from ai_models.yml, "
            "one row per (provider, model). `is_active` is true when the "
            "provider has an AIProvider DB row and its quota is not "
            "exceeded; false otherwise. No authentication required."
        ),
        responses={
            200: openapi.Response(
                description="List of AI provider models",
                examples={
                    "application/json": [
                        {
                            "model_id": "gpt-5.4",
                            "provider": "openai",
                            "model_name": "gpt-5.4",
                            "is_active": True,
                        }
                    ]
                },
            ),
            500: "INTERNAL_ERROR",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request):
        try:
            all_models = get_all_models()
        except Exception:
            logger.exception("Failed to read ai_models.yml")
            return error_response(
                "INTERNAL_ERROR",
                "Could not load AI model registry.",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )

        provider_active = {
            row.provider: (not row.is_exceeded)
            for row in AIProvider.objects.all()
            if row.provider
        }

        items = []
        for provider, models_list in all_models.items():
            is_active = provider_active.get(provider, False)
            for model_name in models_list:
                items.append(
                    {
                        "model_id": model_name,
                        "provider": provider,
                        "model_name": model_name,
                        "is_active": is_active,
                    }
                )

        return Response(
            AIProviderModelSerializer(items, many=True).data,
            status=http_status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# 3) GET /api/m-editor/clients/{tms_client_id}/quality-frameworks/
# ---------------------------------------------------------------------------


class MEditorQualityFrameworksView(APIView):
    """List quality frameworks scoped to an M-Editor client (by tms_client_id)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="mqm_editor_quality_frameworks",
        operation_summary="List quality frameworks for an M-Editor client",
        operation_description=(
            "Resolves the internal Client row by `tms_client_id` and returns "
            "its quality frameworks. `clientId` in each response item echoes "
            "the input `tms_client_id` for a clean round-trip. Returns 404 "
            "if the `tms_client_id` is unknown. No authentication required."
        ),
        manual_parameters=[
            openapi.Parameter(
                "tms_client_id",
                openapi.IN_PATH,
                description="External M-Editor client identifier.",
                type=openapi.TYPE_STRING,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="List of quality frameworks",
                examples={
                    "application/json": [
                        {
                            "id": 2,
                            "clientId": "client_2",
                            "name": "Acme MQM v3",
                            "is_default": True,
                            "createdAt": "2026-05-15T10:00:00Z",
                        }
                    ]
                },
            ),
            404: "UNKNOWN_TMS_CLIENT_ID",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request, tms_client_id: str):
        try:
            client = Client.objects.get(
                tms_client_id=tms_client_id, is_deleted=False
            )
        except Client.DoesNotExist:
            return error_response(
                "UNKNOWN_TMS_CLIENT_ID",
                f"No client found for tms_client_id={tms_client_id!r}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        frameworks = QualityFramework.objects.filter(client=client).order_by("id")
        items = [
            {
                "id": qf.id,
                "clientId": tms_client_id,
                "name": qf.name,
                "is_default": qf.is_default,
                "createdAt": qf.created_at,
            }
            for qf in frameworks
        ]
        return Response(
            QualityFrameworkSerializer(items, many=True).data,
            status=http_status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# 3b) GET /api/m-editor/clients/{tms_client_id}/term-bases/
# ---------------------------------------------------------------------------


class MEditorTermBasesView(APIView):
    """List term bases scoped to an M-Editor client (by tms_client_id)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="mqm_editor_term_bases",
        operation_summary="List term bases for an M-Editor client",
        operation_description=(
            "Resolves the internal Client row by `tms_client_id` and returns "
            "its term-base configurations. `clientId` in each response item "
            "echoes the input `tms_client_id` for a clean round-trip. "
            "`source_language` / `target_language` are BCP-47 codes (e.g. "
            "'en-US') or null when the config is not language-pair scoped. "
            "Returns 404 if `tms_client_id` is unknown. No authentication "
            "required."
        ),
        manual_parameters=[
            openapi.Parameter(
                "tms_client_id",
                openapi.IN_PATH,
                description="External M-Editor client identifier.",
                type=openapi.TYPE_STRING,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="List of term bases",
                examples={
                    "application/json": [
                        {
                            "id": 5,
                            "clientId": "client_2",
                            "name": "Acme EN→FR Glossary",
                            "is_default": True,
                            "is_processed": True,
                            "source_language": "en-US",
                            "target_language": "fr-FR",
                            "createdAt": "2026-05-15T10:00:00Z",
                        }
                    ]
                },
            ),
            404: "UNKNOWN_TMS_CLIENT_ID",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request, tms_client_id: str):
        try:
            client = Client.objects.get(
                tms_client_id=tms_client_id, is_deleted=False
            )
        except Client.DoesNotExist:
            return error_response(
                "UNKNOWN_TMS_CLIENT_ID",
                f"No client found for tms_client_id={tms_client_id!r}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        qs = (
            TermBaseConfig.objects.filter(client=client)
            .select_related("source_language", "target_language")
            .order_by("-is_default", "id")
        )
        items = [
            {
                "id": tb.id,
                "clientId": tms_client_id,
                "name": tb.name,
                "is_default": tb.is_default,
                "is_processed": tb.is_processed,
                "source_language": tb.source_language.code if tb.source_language else None,
                "target_language": tb.target_language.code if tb.target_language else None,
                "createdAt": tb.created_at,
            }
            for tb in qs
        ]
        return Response(
            TermBaseConfigSerializer(items, many=True).data,
            status=http_status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# 3c) GET /api/m-editor/clients/{tms_client_id}/style-guides/
# ---------------------------------------------------------------------------


class MEditorStyleGuidesView(APIView):
    """List style guides scoped to an M-Editor client (by tms_client_id)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="mqm_editor_style_guides",
        operation_summary="List style guides for an M-Editor client",
        operation_description=(
            "Resolves the internal Client row by `tms_client_id` and returns "
            "its style-guide configurations. `clientId` in each response item "
            "echoes the input `tms_client_id` for a clean round-trip. "
            "`source_language` / `target_language` are BCP-47 codes (e.g. "
            "'en-US') or null when the config is not language-pair scoped. "
            "Returns 404 if `tms_client_id` is unknown. No authentication "
            "required."
        ),
        manual_parameters=[
            openapi.Parameter(
                "tms_client_id",
                openapi.IN_PATH,
                description="External M-Editor client identifier.",
                type=openapi.TYPE_STRING,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="List of style guides",
                examples={
                    "application/json": [
                        {
                            "id": 7,
                            "clientId": "client_2",
                            "name": "Acme Brand Voice",
                            "is_default": True,
                            "is_processed": True,
                            "source_language": "en-US",
                            "target_language": "fr-FR",
                            "createdAt": "2026-05-15T10:00:00Z",
                        }
                    ]
                },
            ),
            404: "UNKNOWN_TMS_CLIENT_ID",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request, tms_client_id: str):
        try:
            client = Client.objects.get(
                tms_client_id=tms_client_id, is_deleted=False
            )
        except Client.DoesNotExist:
            return error_response(
                "UNKNOWN_TMS_CLIENT_ID",
                f"No client found for tms_client_id={tms_client_id!r}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        qs = (
            StyleGuideConfig.objects.filter(client=client)
            .select_related("source_language", "target_language")
            .order_by("-is_default", "id")
        )
        items = [
            {
                "id": sg.id,
                "clientId": tms_client_id,
                "name": sg.name,
                "is_default": sg.is_default,
                "is_processed": sg.is_processed,
                "source_language": sg.source_language.code if sg.source_language else None,
                "target_language": sg.target_language.code if sg.target_language else None,
                "createdAt": sg.created_at,
            }
            for sg in qs
        ]
        return Response(
            StyleGuideConfigSerializer(items, many=True).data,
            status=http_status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# 4) POST /api/m-editor/jobs/
# ---------------------------------------------------------------------------


class MEditorJobCreateView(APIView):
    """Create an M-Editor job (returns immediately, no AI processing)."""

    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    @swagger_auto_schema(
        operation_id="mqm_editor_create_job",
        operation_summary="Create an M-Editor LQA job",
        operation_description=(
            "Creates a Job row with the M-Editor markers. M-Editor jobs run "
            "a two-agent pipeline (no human review). Status lifecycle:\n\n"
            "    created -> ai_1_processing -> ai_2_processing -> completed\n\n"
            "Agent boundary is inferred from `Job.current_step` (the AI "
            "pipeline writes progress strings like 'Agent-1 processing ...' "
            "and 'Agent-2 reviewing ...').\n\n"
            "Returns 201 immediately — no AI processing is started in this "
            "phase, so `status` stays `created` and the result file is empty "
            "(`OutputBatchResultFile` with `results: []`) until a future "
            "phase wires fan-out. `ai_batch_size` is optional; the platform "
            "default (700) is used when omitted. No authentication required."
        ),
        request_body=JobCreateRequestSerializer,
        responses={
            201: openapi.Response(
                description="Job created",
                examples={
                    "application/json": {
                        "jobId": "Kx7aB2nQ",
                        "clientId": "client_2",
                        "projectId": "proj_1",
                        "status": "created",
                        "ai_provider_model_1": "gpt-5.4",
                        "ai_provider_model_2": "claude-sonnet-4-6",
                        "createdAt": "2026-05-18T10:00:00Z",
                        "response_file_id": "Kx7aB2nQ",
                    }
                },
            ),
            400: "INVALID_REQUEST_BODY",
            404: (
                "UNKNOWN_TMS_CLIENT_ID, UNKNOWN_TMS_PROJECT_ID, "
                "UNKNOWN_BATCH_FILE_ID, or UNKNOWN_OR_WRONG_QUALITY_FRAMEWORK"
            ),
            409: "PROJECT_CLIENT_MISMATCH",
            500: "INTERNAL_ERROR",
        },
        tags=[SWAGGER_TAG],
    )
    def post(self, request):
        req_ser = JobCreateRequestSerializer(data=request.data)
        if not req_ser.is_valid():
            return error_response(
                "INVALID_REQUEST_BODY",
                "Request body failed validation.",
                http_status.HTTP_400_BAD_REQUEST,
                request=request,
                details=req_ser.errors,
            )
        body = req_ser.validated_data

        # 1. Client by tms_client_id
        try:
            client = Client.objects.get(
                tms_client_id=body["clientId"], is_deleted=False
            )
        except Client.DoesNotExist:
            return error_response(
                "UNKNOWN_TMS_CLIENT_ID",
                f"No client found for tms_client_id={body['clientId']!r}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        # 2. Project by tms_project_id
        try:
            project = Project.objects.get(
                tms_project_id=body["projectId"], is_deleted=False
            )
        except Project.DoesNotExist:
            return error_response(
                "UNKNOWN_TMS_PROJECT_ID",
                f"No project found for tms_project_id={body['projectId']!r}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        # 3. Project↔Client consistency (Project.client is FK to ClientProfile)
        project_client_id = (
            project.client.client_id
            if project.client and getattr(project.client, "client_id", None)
            else None
        )
        if project_client_id != client.id:
            return error_response(
                "PROJECT_CLIENT_MISMATCH",
                (
                    "Project's owning client does not match the supplied "
                    "clientId. The project must be linked (via "
                    "ClientProfile) to the Client identified by "
                    "tms_client_id."
                ),
                http_status.HTTP_409_CONFLICT,
                request=request,
                details={
                    "tms_client_id": body["clientId"],
                    "tms_project_id": body["projectId"],
                    "expected_client_id": client.id,
                    "actual_client_id": project_client_id,
                },
            )

        # 4. FileUpload by id
        try:
            file_upload = FileUpload.objects.get(
                id=body["batch_file_id"], archived_at__isnull=True
            )
        except FileUpload.DoesNotExist:
            return error_response(
                "UNKNOWN_BATCH_FILE_ID",
                f"No active FileUpload with id={body['batch_file_id']}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        # 5. QualityFramework by id, scoped to client
        try:
            qf = QualityFramework.objects.get(
                id=body["quality_framework"], client=client
            )
        except QualityFramework.DoesNotExist:
            return error_response(
                "UNKNOWN_OR_WRONG_QUALITY_FRAMEWORK",
                (
                    f"QualityFramework id={body['quality_framework']} not "
                    "found or does not belong to the resolved client."
                ),
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        # 6. Optional language lookups — log only, do not reject
        source_lang = _resolve_language(body.get("source_language"))
        target_lang = _resolve_language(body.get("target_language"))

        # 6b. Resolve AIProvider FKs from the model strings. Required for
        # JobStartService.start_job() to enqueue the AI pipeline — its
        # kickoff gate is `ai1_provider AND ai2_provider AND ai1_model_name
        # AND ai2_model_name`. Missing providers => job is created but no
        # AI runs; we surface that in the response as `status="created"`.
        ai1_provider = _resolve_ai_provider(body.get("ai_provider_model_1"))
        ai2_provider = _resolve_ai_provider(body.get("ai_provider_model_2"))

        # 7. Persist the Job
        try:
            system_user = _system_user()
        except User.DoesNotExist:
            logger.error("M-Editor system user missing — has migration 0001 run?")
            return error_response(
                "INTERNAL_ERROR",
                "System user not provisioned. Run migrations.",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )

        job_kwargs = {
            "user": system_user,
            "project": project,
            "name": f"meditor-{body['projectId']}-{_uuid.uuid4().hex[:8]}",
            "file_upload": file_upload,
            "quality_framework": qf,
            "is_draft": False,
            "skip_term_base": True,
            "translation_memory": None,
            # M-Editor lifecycle (see serializers module docstring):
            # created -> ai_1_processing -> ai_2_processing -> completed.
            # No R1/Translator/R2/
            # Arbitrator stages — all human-review stages are pinned to
            # 'skipped'.
            "status": M_EDITOR_STATUS_CREATED,
            "reviewer_1_status": "skipped",
            "translator_status": "skipped",
            "reviewer_2_status": "skipped",
            "arbitrator_status": "skipped",
            "ai1_model_name": body.get("ai_provider_model_1") or "",
            "ai2_model_name": body.get("ai_provider_model_2") or "",
            # M-Editor's JSON parser emits canonical `Source` / `Target`
            # columns (see _parse_json in v2 generic_parser). Set these
            # explicitly so `QueueService.add_jobs_to_queue` passes its
            # source-/target-column validation — M-Editor doesn't go
            # through the column-picker UI used by internal LQA jobs.
            "source_column": "Source",
            "target_column": "Target",
            # `result_file_uuid` is a fresh, independent 8-char nanoid
            # surfaced as `response_file_id` once the job completes. By
            # being deliberately UNRELATED to `Job.uuid` (which becomes
            # `jobId` in the response), it stops generated clients from
            # mistaking the two for the same identifier. Assigned at
            # create time so the value is stable across all subsequent
            # polls; emitted only when status == completed.
            "result_file_uuid": generate_uuid(),
        }
        if ai1_provider is not None:
            job_kwargs["ai1_provider"] = ai1_provider
        if ai2_provider is not None:
            job_kwargs["ai2_provider"] = ai2_provider
        # ai_batch_size is optional in this surface (Job.ai_batch_size has
        # a default of 700). Only override the default when Argos sends one.
        if body.get("ai_batch_size") is not None:
            job_kwargs["ai_batch_size"] = body["ai_batch_size"]
        if source_lang is not None:
            job_kwargs["source_language"] = source_lang
        if target_lang is not None:
            job_kwargs["target_language"] = target_lang

        try:
            with transaction.atomic():
                job = Job.objects.create(**job_kwargs)
        except Exception:
            logger.exception("M-Editor: Job.objects.create failed")
            return error_response(
                "INTERNAL_ERROR",
                "Failed to persist job.",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )

        # Kick off the AI pipeline. The internal flow is a TWO-step dance
        # — same one the LQA UI does:
        #
        #   1. ``JobStartService.start_job(job.id)`` — loads the file,
        #      writes segment_order, flips Job.status to "running".
        #      (NB: this also TRIES to enqueue but its internal call to
        #      ``QueueService.add_job_to_queue`` references a non-existent
        #      method and fails silently — pre-existing bug across both
        #      internal and M-Editor flows.)
        #
        #   2. ``QueueService.add_jobs_to_queue([{"job_id": job.id}])`` —
        #      the actual queue-add + Celery dispatch via
        #      ``ai_processing_task.apply_async``.
        #
        # Failures here are intentionally non-fatal: the Job row is already
        # persisted, the M-Editor caller already has a jobId, and Argos can
        # poll for status / retry. Errors are logged for ops visibility.
        #
        # GATE: only kick off when BOTH AI providers resolved (step 6b). If a
        # model string is missing OR bogus (e.g. the Swagger placeholder
        # "string", which isn't in ai_models.yml), `_resolve_ai_provider`
        # returns None and there's no provider to run against. Enqueuing
        # anyway is the trap that produced the bug: `add_jobs_to_queue` only
        # checks the model NAME is non-empty (not that it resolves), so a
        # bogus-model job would flip `ai_processing_status` to "queued" and
        # report `ai_1_processing` while AI could never actually run. Skipping
        # kickoff leaves it at the "pending" default => status="created",
        # exactly as the step-6b contract above promises.
        if ai1_provider is not None and ai2_provider is not None:
            try:
                from apps.jobs.services.job_start_service import JobStartService
                from apps.lqa.services.queue_service import QueueService

                start_result = JobStartService.start_job(job.id)
                if not start_result.get("success"):
                    logger.warning(
                        "M-Editor: JobStartService.start_job failed for job %s: %s",
                        job.id, start_result.get("error"),
                    )
                else:
                    queue_result = QueueService.add_jobs_to_queue([{"job_id": job.id}])
                    if not queue_result.get("success"):
                        logger.warning(
                            "M-Editor: QueueService.add_jobs_to_queue failed for job %s: %s",
                            job.id, queue_result.get("error"),
                        )
            except Exception:
                logger.exception(
                    "M-Editor: AI kickoff raised for job %s", job.id,
                )
        else:
            logger.info(
                "M-Editor: job %s created without resolvable AI providers "
                "(ai_provider_model_1=%r, ai_provider_model_2=%r) — skipping "
                "AI kickoff; status stays 'created'.",
                job.id,
                body.get("ai_provider_model_1"),
                body.get("ai_provider_model_2"),
            )

        # Re-read the job so the response reflects any status flip the start
        # path performed (e.g. "running" / "ai1_processing").
        job.refresh_from_db()

        return Response(
            JobResponseSerializer(_serialize_job(job, body)).data,
            status=http_status.HTTP_201_CREATED,
        )


def _resolve_language(code: Optional[str]):
    """Best-effort case-insensitive Language lookup. Returns None if missing.

    Lazy import: many tests don't exercise this path, and the languages
    app uses a soft-delete manager we don't need to load eagerly.
    """
    if not code:
        return None
    try:
        from apps.languages.models import Language

        return Language.objects.filter(code__iexact=code).first()
    except Exception:
        logger.warning("Language lookup failed for code=%r", code, exc_info=True)
        return None


def _resolve_ai_provider(model_name: Optional[str]):
    """Resolve a model-name string to its AIProvider DB row.

    Reads `ai_models.yml` to find which provider owns the model (openai /
    anthropic / google / ...), then looks up the matching AIProvider row.
    Returns None if either lookup fails — callers should treat None as
    "no AI processing for this slot" and not raise.
    """
    if not model_name:
        return None
    try:
        from apps.ai_providers.models import AIProvider
        from apps.common.ai_model_config import get_all_models

        target = model_name.strip()
        if not target:
            return None
        all_models = get_all_models() or {}
        for provider_name, models_list in all_models.items():
            if target in (models_list or []):
                return AIProvider.objects.filter(provider=provider_name).first()
        logger.info(
            "M-Editor: model %r not found in ai_models.yml registry; "
            "AI processing will not start for this slot.",
            model_name,
        )
        return None
    except Exception:
        logger.warning("AIProvider lookup failed for model=%r", model_name, exc_info=True)
        return None


def _serialize_job(job, request_body: Optional[dict] = None) -> dict:
    """Build the spec JobResponse shape from a Job row.

    `clientId` and `projectId` are taken from the model fields when
    available (GET path) and fall back to the request body for the
    immediate POST response — both paths produce the same shape.

    `status` is the raw `Job.status` value translated to the M-Editor
    enum via `_translate_status_to_meditor` (created / ai_1_processing /
    ai_2_processing / completed). Read-time translation — the shared
    AI pipeline writes legacy state and we map it on the way out.
    """
    project = job.project
    client_obj = (
        project.client.client
        if project and project.client and getattr(project.client, "client", None)
        else None
    )

    if request_body:
        client_id_str = request_body.get("clientId", "") or ""
        project_id_str = request_body.get("projectId", "") or ""
        ai1 = request_body.get("ai_provider_model_1")
        ai2 = request_body.get("ai_provider_model_2")
    else:
        client_id_str = client_obj.tms_client_id if client_obj else ""
        project_id_str = project.tms_project_id if project else ""
        ai1 = job.ai1_model_name or None
        ai2 = job.ai2_model_name or None

    # `response_file_id` is only emitted once the job is `completed`.
    # Until then it stays `null` — this stops Argos from polling the
    # download endpoint with a half-baked file id while AI is still
    # running. Format: ``Job.result_file_uuid`` (an 8-char nanoid that's
    # independent from ``Job.uuid`` / ``jobId``), so callers can never
    # mistake the two for the same identifier. Falls back to the legacy
    # ``result_<jobUuid>`` compound form for older jobs in the DB that
    # were created before the ``result_file_uuid`` column existed.
    meditor_status = _translate_status_to_meditor(job)
    if meditor_status == M_EDITOR_STATUS_COMPLETED:
        if job.result_file_uuid:
            response_file_id = job.result_file_uuid
        elif job.uuid:
            response_file_id = f"result_{job.uuid}"
        else:
            response_file_id = None
    else:
        response_file_id = None

    return {
        "jobId": job.uuid or str(job.id),
        "clientId": client_id_str,
        "projectId": project_id_str,
        "status": meditor_status,
        "ai_provider_model_1": ai1 or None,
        "ai_provider_model_2": ai2 or None,
        "createdAt": job.created_at,
        "response_file_id": response_file_id,
    }


def _translate_status_to_meditor(job) -> str:
    """Map a Job's internal state to the M-Editor enum.

    M-Editor's four-value contract:
      ``created`` -> ``ai_1_processing`` -> ``ai_2_processing`` -> ``completed``

    ``Job.ai_processing_status`` is the primary signal — it tells us
    whether the job is not-started / queued / live / completed / failed.
    The "not started yet" states (the ``"pending"`` default and the
    empty / None case) map to ``created`` — critically, a job created
    without resolvable AI models is stuck at ``"pending"`` forever (the
    kickoff gates never dispatch it), so it must read as ``created``, not
    ``ai_1_processing``. The pipeline does NOT mark the Agent 1 → Agent 2
    boundary on that column, so when the job is live we read the agent
    boundary off ``Job.current_step`` which the AI pipeline updates with
    strings like ``"Agent-1 processing N/M segments"`` and ``"Agent-2
    reviewing N/M error segments"``.

    The B1 bug (``current_step`` ALSO flips to ``"completed"`` when
    the job-creation wizard finishes, long before AI runs) does NOT
    apply here — we only look at ``current_step`` AFTER confirming
    ``ai_processing_status`` is a live processing value. The wizard
    sets ``current_step="completed"`` before AI ever starts, when
    ``ai_processing_status`` is still empty / ``"queued"``, so that
    state is handled by the explicit ``"completed"`` branch above
    being gated on ``ai_processing_status`` (not ``current_step``).
    """
    ai_proc = (getattr(job, "ai_processing_status", "") or "").lower()

    if ai_proc == "completed":
        return M_EDITOR_STATUS_COMPLETED

    # "pending" is the model-level default for ``Job.ai_processing_status``
    # (apps/jobs/models.py) and means the AI stage has NOT started. A job
    # created WITHOUT resolvable AI models never leaves this state — both
    # kickoff gates refuse to dispatch it: JobStartService.start_job only
    # enqueues when ``ai1_provider AND ai2_provider AND ai1_model_name AND
    # ai2_model_name``, and QueueService.add_jobs_to_queue rejects jobs
    # with a missing model name. Reporting "pending" as ``ai_1_processing``
    # was wrong — nothing is running and (without a model) nothing ever
    # will. Map it (and the empty / None case) to ``created``, which also
    # matches MEditorJobCreateView's own documented contract: "missing
    # providers => job is created but no AI runs; status=created".
    if ai_proc in ("", "pending"):
        return M_EDITOR_STATUS_CREATED

    # Any genuinely in-flight or about-to-run state -> ai_1 / ai_2
    # depending on current_step. ``queued`` / ``getting_ready`` only ever
    # occur AFTER the model + provider checks pass (a model-less job can't
    # be queued), so they legitimately mean "on the way to running".
    # Default to ai_1 when the boundary signal is unavailable (Agent 1
    # always runs first, so it's the safe default).
    if ai_proc in (
        "in-progress",
        "processing",
        "running",
        "queued",
        "getting_ready",
        "paused",
    ):
        current_step = (getattr(job, "current_step", "") or "").lower()
        # "Agent-2 reviewing ..." or "Starting Agent-2 review" => AI 2 phase.
        # Pipeline writes both forms (see ai_processing_service.py).
        if "agent-2" in current_step or "agent 2" in current_step:
            return M_EDITOR_STATUS_AI_2_PROCESSING
        return M_EDITOR_STATUS_AI_1_PROCESSING

    # Terminal failure states surface as `created` for now (Phase 1
    # doesn't carve out a separate `failed` state in the M-Editor enum).
    # Default for missing / unknown values is also `created`.
    return M_EDITOR_STATUS_CREATED


# ---------------------------------------------------------------------------
# 5) GET /api/m-editor/jobs/{jobId}/
# ---------------------------------------------------------------------------


class MEditorJobDetailView(APIView):
    """Return the JobResponse for an M-Editor job by its uuid."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="mqm_editor_get_job",
        operation_summary="Get M-Editor job status",
        operation_description=(
            "Returns the JobResponse for a job created via "
            "POST /api/m-editor/jobs/. `jobId` is the value returned in "
            "that response (matches Job.uuid). Only jobs owned by the "
            "M-Editor system user are visible through this endpoint — "
            "internal-flow jobs return 404 even if their uuid is guessed.\n\n"
            "`status` is one of: created, ai_1_processing, "
            "ai_2_processing, completed. "
            "No authentication required."
        ),
        manual_parameters=[
            openapi.Parameter(
                "jobId",
                openapi.IN_PATH,
                description="Job uuid as returned by POST /jobs/.",
                type=openapi.TYPE_STRING,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Job status",
                examples={
                    "application/json": {
                        "jobId": "Kx7aB2nQ",
                        "clientId": "client_2",
                        "projectId": "proj_1",
                        "status": "created",
                        "ai_provider_model_1": "gpt-5.4",
                        "ai_provider_model_2": "claude-sonnet-4-6",
                        "createdAt": "2026-05-18T10:00:00Z",
                        "response_file_id": "Kx7aB2nQ",
                    }
                },
            ),
            404: "UNKNOWN_JOB_ID",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request, jobId: str):
        try:
            job = Job.objects.get(
                uuid=jobId, user__email=SYSTEM_USER_EMAIL
            )
        except Job.DoesNotExist:
            return error_response(
                "UNKNOWN_JOB_ID",
                f"No M-Editor job with jobId={jobId!r}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        return Response(
            JobResponseSerializer(_serialize_job(job)).data,
            status=http_status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# 6) GET /api/m-editor/file-download/{fileId}/
# ---------------------------------------------------------------------------


class MEditorFileDownloadView(APIView):
    """Stream a FileUpload back as octet-stream. Result files are 404 in this cut."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="mqm_editor_file_download",
        operation_summary="Download a file by id",
        operation_description=(
            "Three id shapes are accepted:\n\n"
            "  * **integer** (e.g. `2515`) — streams the raw FileUpload "
            "row's binary content (`application/octet-stream`). By-id "
            "download works for archived rows too, until the cleanup "
            "cron deletes the bytes (per CLAUDE.md rule #12).\n\n"
            "  * **result_file_uuid** (an 8-char base62 nanoid, e.g. "
            "`Qw9pZx2L`) — **canonical** result-file id. Returns the "
            "spec `OutputBatchResultFile` JSON. This is the exact "
            "string emitted as `response_file_id` on a completed "
            "JobResponse. Deliberately UNRELATED to `jobId` so callers "
            "can't conflate the two.\n\n"
            "  * **legacy** — `result_<jobUuid>` or bare `<jobUuid>` "
            "are also accepted for backward compatibility with clients "
            "generated against earlier spec revisions (v1.0.6 / "
            "v1.0.7–v1.0.8). Resolution falls back to `Job.uuid` when "
            "the id doesn't match a `result_file_uuid`.\n\n"
            "No authentication required."
        ),
        manual_parameters=[
            openapi.Parameter(
                "fileId",
                openapi.IN_PATH,
                description="File id (integer for raw uploads).",
                type=openapi.TYPE_STRING,
                required=True,
            ),
        ],
        responses={
            200: "Binary stream (application/octet-stream)",
            404: "FILE_NOT_FOUND or RESULT_NOT_AVAILABLE",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request, fileId: str):
        # Dispatch by shape: an integer maps to a raw FileUpload row; a
        # non-integer string maps to a job uuid (OutputBatchResultFile
        # download). The job uuid is the value emitted as
        # ``response_file_id`` on every JobResponse.
        try:
            file_id_int = int(fileId)
        except (TypeError, ValueError):
            return self._download_result_file(request, fileId)

        # By-id lookup — must NOT apply archived_at filter, per
        # CLAUDE.md rule #12: direct downloads of archived ids keep
        # working until the cleanup cron deletes the bytes.
        try:
            file_upload = FileUpload.objects.get(id=file_id_int)
        except FileUpload.DoesNotExist:
            return error_response(
                "FILE_NOT_FOUND",
                f"No FileUpload with id={file_id_int}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        if not file_upload.file_source:
            return error_response(
                "FILE_NOT_FOUND",
                "FileUpload row exists but its file has been reclaimed.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        try:
            file_handle = file_upload.file_source.open("rb")
        except (FileNotFoundError, IOError, Http404):
            return error_response(
                "FILE_NOT_FOUND",
                "FileUpload bytes not on disk.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        response = FileResponse(
            file_handle,
            as_attachment=True,
            filename=file_upload.file_name,
            content_type="application/octet-stream",
        )
        return response

    # ------------------------------------------------------------------
    # OutputBatchResultFile branch (spec Api List.yml §OutputBatchResultFile)
    # ------------------------------------------------------------------

    def _download_result_file(self, request, fileId: str):
        """Return the spec OutputBatchResultFile JSON for an M-Editor job.

        Canonical id: ``Job.result_file_uuid`` (an 8-char nanoid that's
        independent from ``Job.uuid`` / ``jobId``). This is the value
        emitted as ``response_file_id`` on a completed JobResponse.

        Two legacy id shapes are still accepted (so already-deployed
        clients keep working):

          * ``result_<jobUuid>`` — the v1.0.6 contract; strip the prefix,
            look the row up by ``Job.uuid``.
          * Bare ``<jobUuid>`` — the briefly-used v1.0.7-v1.0.8 form;
            look the row up by ``Job.uuid`` directly.

        Resolution order: ``result_file_uuid`` (the new canonical path)
        is tried first, then we fall back to ``Job.uuid``. Both columns
        have unique indexes, so there's no collision risk. The response
        body always echoes the **canonical** ``result_file_uuid`` when
        the job has one; legacy jobs (no ``result_file_uuid``) keep
        echoing the ``result_<jobUuid>`` form so their callers don't
        see a shape change mid-flight.
        """
        if not fileId:
            return error_response(
                "FILE_NOT_FOUND",
                "fileId must be either an integer (raw FileUpload id) "
                "or a result_file_uuid.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        # Strip the legacy `result_` prefix if present so both
        # `result_<jobUuid>` and bare `<jobUuid>` collapse onto the
        # same lookup key.
        if fileId.startswith("result_"):
            candidate = fileId[len("result_"):]
        else:
            candidate = fileId

        if not candidate:
            return error_response(
                "FILE_NOT_FOUND",
                "fileId resolved to an empty value after prefix strip.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        # 1) Canonical: lookup by Job.result_file_uuid.
        # 2) Legacy fallback: lookup by Job.uuid (handles both bare-uuid
        #    requests and the post-strip `result_<jobUuid>` shape).
        job = (
            Job.objects.filter(
                result_file_uuid=candidate,
                user__email=SYSTEM_USER_EMAIL,
            ).first()
            or Job.objects.filter(
                uuid=candidate,
                user__email=SYSTEM_USER_EMAIL,
            ).first()
        )
        if job is None:
            return error_response(
                "FILE_NOT_FOUND",
                f"No M-Editor result file for id={candidate!r}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        # Body id mirrors what _serialize_job emits as response_file_id:
        # canonical result_file_uuid if the job has one, else the legacy
        # `result_<jobUuid>` form so old jobs' callers still see a
        # consistent shape.
        body_id = job.result_file_uuid or f"result_{job.uuid}"

        body = {
            "id": body_id,
            "batch_id": _batch_id_for_job(job),
            "results": _build_result_items(job),
        }
        return Response(
            OutputBatchResultFileSerializer(body).data,
            status=http_status.HTTP_200_OK,
            content_type="application/json",
        )


_SEVERITY_TO_SPEC = {
    "critical": "critical",
    "major": "major",
    "minor": "minor",
    "neutral": "neutral",
}


def _batch_id_for_job(job) -> str:
    """Return the input batch's id (the M-Editor InputBatchFile top-level
    ``id``), echoed in the result file so M-Editor can correlate the
    result to the batch it sent.

    Sourced from ``FileUpload.headers["batch_id"]`` (captured at upload by
    the v2 JSON parser, see ``generic_parser._headers_json``). Falls back
    to re-reading the input JSON's top-level ``id`` for uploads that
    predate that header key. Returns "" when unavailable.
    """
    fu = getattr(job, "file_upload", None)
    if fu is None:
        return ""
    headers = fu.headers or {}
    batch_id = headers.get("batch_id")
    if isinstance(batch_id, str) and batch_id:
        return batch_id
    # Fallback: re-read the input file's top-level id (older uploads whose
    # stored headers predate the batch_id key).
    if fu.file_source and (fu.file_name or "").lower().endswith(".json"):
        try:
            with fu.file_source.open("rb") as fh:
                data = json.loads(fh.read().decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("id"), str):
                return data["id"]
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            pass
    return ""


def _build_result_items(job) -> list:
    """Map a Job's per-segment data into OutputBatchResultItem dicts.

    Iterates the INPUT batch file's segments (in order) and joins each to
    its ``AIProcessingResult`` row by 1-indexed ``segment_order``:

      * Row present → ``status='updated'`` when AI suggested an edit or
        surfaced issues, else ``'no_error'``. ``suggestion`` is the
        agent's ``edited_target``; ``issues`` map from the per-slot
        error fields.
      * Row absent → a ``'no_error'`` placeholder (empty suggestion /
        issues). A segment can lack a row because AI found it clean, OR
        because the pipeline never wrote one (e.g. a checkpoint/resume
        failure). Either way the segment MUST still appear in the output.

    Driving the loop from the INPUT segments — not from the rows that
    happen to exist — guarantees every input segment round-trips to
    exactly one output item (with its ``segmentSig`` / ``targetId``),
    so a missing row can never silently drop a segment from Argos's file.
    This also subsumes the Phase-1 "no AI rows yet" case: with zero rows,
    every segment falls through to the placeholder branch.

    `error_N_is_tm_suppressed=True` slots are excluded from `issues[]`
    (canonical TM-suppression filter — see CLAUDE.md rule #15).
    """
    file_upload = getattr(job, "file_upload", None)
    if not file_upload or not file_upload.file_source:
        return []
    if not (file_upload.file_name or "").lower().endswith(".json"):
        return []

    # Re-read the input batch file so we can resolve segmentSig / targetId
    # for each segment_order. The input is small (M-Editor batches are
    # typically <500 segments); re-reading on download is acceptable.
    try:
        with file_upload.file_source.open("rb") as fh:
            data = json.loads(fh.read().decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        logger.exception("M-Editor: could not re-read input JSON for job %s", job.uuid)
        return []
    if not isinstance(data, dict):
        return []
    input_segments = data.get("segments") or []
    if not isinstance(input_segments, list):
        return []

    # Lazy import — keeps the views module loadable without the LQA app
    # fully initialised (e.g. during management-command bootstrap).
    from apps.lqa.models import AIProcessingResult
    from apps.lqa.processors.v2.file_helpers import extract_target_id

    # Index every persisted result by its 1-indexed ``segment_order`` so each
    # INPUT segment can be joined to its row (if one exists). We iterate the
    # INPUT segments — never the rows — so the output always contains one item
    # per input segment, in input order. A segment with no row (AI found it
    # clean, OR the pipeline never wrote a row for it — e.g. a checkpoint/
    # resume failure) becomes a ``no_error`` placeholder instead of being
    # silently dropped. This is the contract-boundary safety net that makes a
    # missing row impossible to mistake for a missing segment.
    ai_by_order = {
        ai.segment_order: ai
        for ai in AIProcessingResult.objects.filter(job=job)
        if ai.segment_order is not None
    }

    items: list = []
    for idx, seg in enumerate(input_segments):
        if not isinstance(seg, dict):
            continue
        seg_sig = seg.get("segmentSig")
        if not isinstance(seg_sig, str) or not seg_sig.strip():
            continue
        target_block = seg.get("target") if isinstance(seg.get("target"), dict) else {}
        # Spec key is `targetId`; Argos's live files use `id`. Accept both.
        target_id = extract_target_id(target_block)

        ai = ai_by_order.get(idx + 1)  # segment_order is 1-indexed
        if ai is None:
            # No row for this segment — emit a clean placeholder so the
            # segment is never dropped from Argos's downloaded file.
            items.append({
                "segmentSig": seg_sig,
                "targetId": target_id,
                "status": OUTPUT_STATUS_NO_ERROR,
                "suggestion": "",
                "issues": [],
            })
            continue

        issues = _build_issues_for_result(ai)
        # "updated" when AI produced an edit or surfaced issues;
        # otherwise "no_error" — the AI ran but found nothing to flag.
        status = (
            OUTPUT_STATUS_UPDATED
            if (ai.edited_target or issues)
            else OUTPUT_STATUS_NO_ERROR
        )

        items.append({
            "segmentSig": seg_sig,
            "targetId": target_id,
            "status": status,
            "suggestion": ai.edited_target or "",
            "issues": issues,
        })
    return items


def _build_issues_for_result(ai) -> list:
    """Map AIProcessingResult error_N_* slots to OutputBatchIssue dicts.

    Drops TM-suppressed slots per CLAUDE.md rule #15. Severity is
    lowercased to match the spec enum (`major` / `minor` / `neutral` /
    `critical`).
    """
    issues = []
    for n in (1, 2, 3):
        if getattr(ai, f"error_{n}_is_tm_suppressed", False):
            continue
        category = (getattr(ai, f"error_{n}_category", "") or "").strip()
        severity_raw = (getattr(ai, f"error_{n}_severity", "") or "").strip().lower()
        rationale = (getattr(ai, f"rationale_{n}", "") or "").strip()
        if not category and not severity_raw and not rationale:
            continue
        severity = _SEVERITY_TO_SPEC.get(severity_raw, severity_raw or "minor")
        issues.append({
            "category": category,
            "severity": severity,
            "comment": rationale,
        })
    return issues


# ---------------------------------------------------------------------------
# 7) GET /api/m-editor/_demo/run-full-flow/   (demo / smoke-from-outside)
# ---------------------------------------------------------------------------


DEMO_TMS_CLIENT_ID = "demo_client"
DEMO_TMS_PROJECT_ID = "demo_project"
DEMO_CLIENT_NAME = "M-Editor Demo Client"
DEMO_PROJECT_NAME = "M-Editor Demo Project"


class MEditorDemoFullFlowView(APIView):
    """One-shot demo endpoint — hit this URL once to see every M-Editor
    endpoint exercised end-to-end with full request/response trace.

    Audience: external developers (e.g. Argos's M-Editor team) who want
    to verify the API surface without writing code or pre-provisioning
    test data. Each step in the response includes a ready-to-paste curl
    command so they can replay any step independently.

    Side effects per call: creates one FileUpload row + one Job row owned
    by the M-Editor system user. The demo tenant (Client / Project /
    QualityFramework / TermBaseConfig / StyleGuideConfig) is created on
    the first call and reused thereafter (idempotent via get_or_create).
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="mqm_editor_demo_full_flow",
        operation_summary="Run the full M-Editor flow as a self-test demo",
        operation_description=(
            "**One-stop integration test.** Hits every M-Editor endpoint "
            "in the same order an external client would: list providers / "
            "frameworks / term-bases / style-guides → upload file → "
            "create job → poll status → download file. Each step in the "
            "response carries the HTTP method, URL, request body, status "
            "code, response body, and a curl command an external dev can "
            "copy-paste to replay.\n\n"
            "The demo tenant (tms_client_id='demo_client', "
            "tms_project_id='demo_project') is created on first call and "
            "reused thereafter. Each call creates ONE new FileUpload + "
            "Job row — over time these accumulate; use the smoke-test "
            "script's --cleanup flag (or admin) to prune them.\n\n"
            "No authentication required."
        ),
        responses={
            200: openapi.Response(
                description="Full trace of all 9 steps",
                examples={
                    "application/json": {
                        "status": "ok",
                        "summary": {"total_steps": 9, "passed": 9, "failed": 0},
                        "tenant": {
                            "tms_client_id": "demo_client",
                            "tms_project_id": "demo_project",
                        },
                        "steps": [
                            {
                                "step": 1,
                                "name": "Pre-provision demo tenant",
                                "ok": True,
                                "note": "Admin runbook step — done automatically by this demo.",
                            }
                        ],
                    }
                },
            ),
            500: "INTERNAL_ERROR",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request):
        trace = []
        base_url = request.build_absolute_uri("/").rstrip("/")
        test_client = DjangoTestClient()

        # ---------- Step 1: provision demo tenant ----------
        try:
            tenant = _provision_demo_tenant()
        except User.DoesNotExist:
            logger.error("Demo: system user missing — run migrations")
            return error_response(
                "INTERNAL_ERROR",
                (
                    "M-Editor system user not provisioned. Run "
                    "`python manage.py migrate`."
                ),
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )
        except Exception as exc:
            logger.exception("Demo: tenant provisioning failed")
            return error_response(
                "INTERNAL_ERROR",
                f"Failed to provision demo tenant: {exc}",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )

        trace.append(
            {
                "step": 1,
                "name": "Pre-provision demo tenant (admin runbook step)",
                "ok": True,
                "note": (
                    "An admin would normally do this manually via Django "
                    "shell — see DESIGN doc §9. The demo endpoint does it "
                    "for you. Re-running is idempotent."
                ),
                "details": tenant,
            }
        )

        # ---------- Step 2-5: list endpoints (read-only) ----------
        _exec_get(
            trace,
            test_client,
            base_url,
            "List AI providers",
            "/api/m-editor/ai-providers/",
            expected=200,
        )
        _exec_get(
            trace,
            test_client,
            base_url,
            "List quality frameworks for demo client",
            f"/api/m-editor/clients/{DEMO_TMS_CLIENT_ID}/quality-frameworks/",
            expected=200,
        )
        _exec_get(
            trace,
            test_client,
            base_url,
            "List term bases for demo client",
            f"/api/m-editor/clients/{DEMO_TMS_CLIENT_ID}/term-bases/",
            expected=200,
        )
        _exec_get(
            trace,
            test_client,
            base_url,
            "List style guides for demo client",
            f"/api/m-editor/clients/{DEMO_TMS_CLIENT_ID}/style-guides/",
            expected=200,
        )

        # ---------- Step 6: upload a sample CSV ----------
        from django.core.files.uploadedfile import SimpleUploadedFile

        sample_csv = (
            b"Source,Target\n"
            b"Hello,Bonjour\n"
            b"Goodbye,Au revoir\n"
            b"Thank you,Merci\n"
        )
        upload_file = SimpleUploadedFile(
            "demo_batch.csv", sample_csv, content_type="text/csv"
        )

        upload_step = _exec_post_multipart(
            trace,
            test_client,
            base_url,
            "Upload a sample CSV batch file",
            "/api/m-editor/file-upload/",
            files={"file": upload_file},
            expected=201,
            curl_body_preview="@demo_batch.csv (3-row CSV)",
        )

        file_id = None
        if upload_step.get("ok"):
            file_id = (upload_step.get("response_body") or {}).get("id")

        # ---------- Step 7: create job ----------
        job_id = None
        if file_id is not None:
            job_body = {
                "projectId": DEMO_TMS_PROJECT_ID,
                "clientId": DEMO_TMS_CLIENT_ID,
                "batch_file_id": file_id,
                "quality_framework": tenant["quality_framework_id"],
                "ai_provider_model_1": "gpt-5.4",
                "ai_provider_model_2": "claude-sonnet-4-6",
                "source_language": "en-US",
                "target_language": "fr-FR",
            }
            job_step = _exec_post_json(
                trace,
                test_client,
                base_url,
                "Create LQA job for the uploaded file",
                "/api/m-editor/jobs/",
                json_body=job_body,
                expected=201,
            )
            if job_step.get("ok"):
                job_id = (job_step.get("response_body") or {}).get("jobId")
        else:
            trace.append(
                {
                    "step": len(trace) + 1,
                    "name": "Create LQA job",
                    "ok": False,
                    "skipped": True,
                    "reason": "Upload step did not return a file id.",
                }
            )

        # ---------- Step 8: poll job status ----------
        if job_id:
            _exec_get(
                trace,
                test_client,
                base_url,
                "Poll job status (round-trip)",
                f"/api/m-editor/jobs/{job_id}/",
                expected=200,
            )
        else:
            trace.append(
                {
                    "step": len(trace) + 1,
                    "name": "Poll job status",
                    "ok": False,
                    "skipped": True,
                    "reason": "Create-job step did not return a jobId.",
                }
            )

        # ---------- Step 9: download the uploaded file ----------
        if file_id is not None:
            _exec_get(
                trace,
                test_client,
                base_url,
                "Download the uploaded source file by id",
                f"/api/m-editor/file-download/{file_id}/",
                expected=200,
                binary_response=True,
            )
        else:
            trace.append(
                {
                    "step": len(trace) + 1,
                    "name": "Download file",
                    "ok": False,
                    "skipped": True,
                    "reason": "Upload step did not return a file id.",
                }
            )

        # ---------- Step 10: DEMO SIMULATION — create a mock result file ----------
        # In Phase 1 there is no AI processing, so jobs created above sit
        # at status="created" forever. To let the external dev see what a
        # *completed* result file looks like (OutputBatchResultFile shape),
        # we build a plausible mock JSON, persist it as a FileUpload row,
        # and download it via the real /file-download/ endpoint below.
        #
        # We do NOT mutate the Job row's status or attach response_file_id
        # to it — keeping the polled job state honest. The trace clearly
        # labels this as a simulation.
        result_file_id = None
        if job_id:
            try:
                result_file_id = _create_mock_result_file(job_id, file_id)
                trace.append(
                    {
                        "step": len(trace) + 1,
                        "name": "DEMO ONLY — generate a mock result file",
                        "ok": True,
                        "note": (
                            "Phase 1 has no AI fan-out, so the job above "
                            "stays in status='created' and "
                            "response_file_id=null. To let you see the "
                            "OutputBatchResultFile shape, this demo step "
                            "writes a hand-crafted JSON to a FileUpload "
                            "row. The next step downloads it through the "
                            "real /file-download/ endpoint. "
                            "In real production, AI processing will "
                            "populate this automatically and the job's "
                            "response_file_id will point to it."
                        ),
                        "details": {
                            "result_file_id": result_file_id,
                            "would_be_returned_as": (
                                "Job.response_file_id once AI processing "
                                "is wired (Phase 2)."
                            ),
                        },
                    }
                )
            except Exception as exc:
                logger.exception("Demo: result-file creation failed")
                trace.append(
                    {
                        "step": len(trace) + 1,
                        "name": "DEMO ONLY — generate a mock result file",
                        "ok": False,
                        "error": str(exc),
                    }
                )

        # ---------- Step 11: download the mock result file (with JSON visible) ----------
        if result_file_id is not None:
            step = _exec_get(
                trace,
                test_client,
                base_url,
                "Download the simulated result file (OutputBatchResultFile JSON)",
                f"/api/m-editor/file-download/{result_file_id}/",
                expected=200,
                binary_response=False,  # parse the JSON body inline
            )
            step["note"] = (
                "The body above is a hand-crafted example of the "
                "OutputBatchResultFile shape — what M-Editor will receive "
                "in Phase 2 once AI processing runs."
            )

        # ---------- Summary ----------
        passed = sum(1 for s in trace if s.get("ok"))
        failed = sum(1 for s in trace if not s.get("ok"))
        return Response(
            {
                "status": "ok" if failed == 0 else "failed",
                "summary": {
                    "total_steps": len(trace),
                    "passed": passed,
                    "failed": failed,
                },
                "tenant": {
                    "tms_client_id": DEMO_TMS_CLIENT_ID,
                    "tms_project_id": DEMO_TMS_PROJECT_ID,
                },
                "phase_1_notes": [
                    "All endpoints are public — no Authorization header needed.",
                    "POST /jobs/ returns status='created' immediately; no AI processing runs in this phase.",
                    "response_file_id stays null until orchestration lands in Phase 2.",
                    "Outbound calls to Argos's TMS / TermHub / AI Engine are NOT yet wired (Phase 2).",
                ],
                "steps": trace,
            },
            status=http_status.HTTP_200_OK,
        )


def _provision_demo_tenant() -> dict:
    """Idempotently provision the demo tenant. Returns the ids dict."""
    from apps.clients.models import ClientProfile

    sys_user = User.objects.get(email=SYSTEM_USER_EMAIL)
    client, _ = Client.objects.get_or_create(
        tms_client_id=DEMO_TMS_CLIENT_ID,
        defaults={"name": DEMO_CLIENT_NAME},
    )
    profile, _ = ClientProfile.objects.get_or_create(
        user=sys_user, client=client, defaults={"is_primary": True}
    )
    project, _ = Project.objects.get_or_create(
        tms_project_id=DEMO_TMS_PROJECT_ID,
        defaults={
            "project_name": DEMO_PROJECT_NAME,
            "client": profile,
            "user": sys_user,
        },
    )
    qf, _ = QualityFramework.objects.get_or_create(
        client=client,
        name="Demo Quality Framework",
        defaults={
            "is_default": True,
            "scoring_model": "PERCENTAGE",
            "pass_threshold": 80.0,
        },
    )
    tb, _ = TermBaseConfig.objects.get_or_create(
        client=client,
        name="Demo Term Base",
        defaults={"is_default": True, "is_processed": True},
    )
    sg, _ = StyleGuideConfig.objects.get_or_create(
        client=client,
        name="Demo Style Guide",
        defaults={"is_default": True, "is_processed": True},
    )
    return {
        "client_id": client.id,
        "project_id": project.id,
        "quality_framework_id": qf.id,
        "term_base_id": tb.id,
        "style_guide_id": sg.id,
    }


# --- Demo-trace helpers ---


def _record_trace_step(
    trace: list,
    *,
    name: str,
    method: str,
    path: str,
    base_url: str,
    expected: int,
    actual: int,
    response_body,
    request_body=None,
    curl_body_preview: Optional[str] = None,
) -> dict:
    """Build a step dict and append to the trace. Returns the step."""
    full_url = f"{base_url}{path}"

    if method == "GET":
        curl_cmd = f"curl -sS {shlex.quote(full_url)}"
    elif method == "POST" and curl_body_preview:
        # multipart preview — show the @file syntax that mirrors what the
        # external dev would actually type into their shell.
        curl_cmd = (
            f"curl -sS -X POST -F {shlex.quote('file=' + curl_body_preview)} "
            f"{shlex.quote(full_url)}"
        )
    elif method == "POST":
        body_str = json.dumps(request_body or {})
        curl_cmd = (
            f"curl -sS -X POST -H 'Content-Type: application/json' "
            f"-d {shlex.quote(body_str)} {shlex.quote(full_url)}"
        )
    else:
        curl_cmd = f"# {method} {full_url}"

    step = {
        "step": len(trace) + 1,
        "name": name,
        "method": method,
        "url": full_url,
        "path": path,
        "expected_status": expected,
        "actual_status": actual,
        "ok": actual == expected,
        "response_body": response_body,
        "curl_example": curl_cmd,
    }
    if request_body is not None:
        step["request_body"] = request_body
    trace.append(step)
    return step


def _read_response_bytes(resp) -> bytes:
    """Read the response payload safely, handling both regular and streaming
    (FileResponse) responses. Django raises if you touch ``.content`` on a
    streaming response — use ``.streaming_content`` (a generator) instead.
    """
    if getattr(resp, "streaming", False):
        return b"".join(resp.streaming_content)
    return resp.content


def _decode_response_body(resp):
    """Best-effort JSON decode; fall back to a binary marker."""
    payload = _read_response_bytes(resp)
    try:
        return json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return (
            f"<binary: {len(payload)} bytes, "
            f"content-type={resp.get('Content-Type', '?')}>"
        )


def _exec_get(trace, test_client, base_url, name, path, *, expected, binary_response=False):
    resp = test_client.get(path)
    if binary_response:
        payload = _read_response_bytes(resp)
        body = (
            f"<binary: {len(payload)} bytes, "
            f"content-type={resp.get('Content-Type', '?')}>"
        )
    else:
        body = _decode_response_body(resp)
    return _record_trace_step(
        trace,
        name=name,
        method="GET",
        path=path,
        base_url=base_url,
        expected=expected,
        actual=resp.status_code,
        response_body=body,
    )


def _exec_post_json(trace, test_client, base_url, name, path, *, json_body, expected):
    resp = test_client.post(
        path, data=json.dumps(json_body), content_type="application/json"
    )
    return _record_trace_step(
        trace,
        name=name,
        method="POST",
        path=path,
        base_url=base_url,
        expected=expected,
        actual=resp.status_code,
        response_body=_decode_response_body(resp),
        request_body=json_body,
    )


def _exec_post_multipart(
    trace, test_client, base_url, name, path, *, files, expected, curl_body_preview
):
    resp = test_client.post(path, data=files)
    return _record_trace_step(
        trace,
        name=name,
        method="POST",
        path=path,
        base_url=base_url,
        expected=expected,
        actual=resp.status_code,
        response_body=_decode_response_body(resp),
        curl_body_preview=curl_body_preview,
    )


def _create_mock_result_file(job_uuid: str, source_file_id: Optional[int]) -> int:
    """Build a plausible OutputBatchResultFile JSON and persist it as a
    FileUpload row owned by the system user. Returns the new file id.

    The shape matches the spec exactly so external devs can rely on the
    example as a real implementation reference. Three segments cover
    OutputBatchResultItem.status values: ``updated`` (AI suggested an
    edit / flagged issues), ``no_error`` (AI ran, nothing to flag).
    ``failed`` is intentionally not surfaced in the demo payload.
    """
    from django.core.files.base import ContentFile

    mock_payload = {
        "id": f"demo_batch_{job_uuid}",
        "results": [
            {
                "segmentSig": "seg_demo_001",
                "targetId": "550e8400-e29b-41d4-a716-446655440001",
                "status": "updated",
                "suggestion": "Bonjour !",
                "issues": [
                    {
                        "category": "Fluency",
                        "severity": "minor",
                        "comment": (
                            "French typography: insert a non-breaking "
                            "space (U+202F) before the exclamation mark."
                        ),
                    }
                ],
            },
            {
                "segmentSig": "seg_demo_002",
                "targetId": "550e8400-e29b-41d4-a716-446655440002",
                "status": "no_error",
                "suggestion": "Au revoir",
                "issues": [],
            },
            {
                "segmentSig": "seg_demo_003",
                "targetId": "550e8400-e29b-41d4-a716-446655440003",
                "status": "updated",
                "suggestion": "Merci beaucoup",
                "issues": [
                    {
                        "category": "Style",
                        "severity": "neutral",
                        "comment": (
                            "Optional warmth-tuning suggestion: "
                            "'Merci beaucoup' is more polite than "
                            "'Merci' for customer-facing copy."
                        ),
                    }
                ],
            },
        ],
    }
    payload_bytes = json.dumps(
        mock_payload, indent=2, ensure_ascii=False
    ).encode("utf-8")

    file_name = f"demo_result_{job_uuid}.json"
    result_file = FileUpload.objects.create(
        file_name=file_name,
        file_source=ContentFile(payload_bytes, name=file_name),
        parse_status="parsed",
        headers={
            "format": "json",
            "is_meditor_demo_result": True,
            "source_file_id": source_file_id,
        },
        created_by=_system_user(),
    )
    return result_file.id


# ---------------------------------------------------------------------------
# Test utility: POST /api/m-editor/_test/tag-tenant/
# ---------------------------------------------------------------------------


_TAG_TENANT_CLIENT_PREFIX = "meditor-c-"
_TAG_TENANT_PROJECT_PREFIX = "meditor-p-"


class MEditorTestTagTenantView(APIView):
    """Auto-assign tms_client_id / tms_project_id to an existing tenant.

    Test-only convenience that mirrors the `provision_meditor_tenant`
    shell command but operates on already-existing rows by their integer
    PKs. Idempotent: if a row already has a tms_*_id, that value is
    returned unchanged; only missing values are generated.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    @swagger_auto_schema(
        operation_id="mqm_editor_test_tag_tenant",
        operation_summary="[Test] Auto-tag a Client + Project with tms_*_id",
        operation_description=(
            "Test utility. Given an internal Client.id and Project.id, "
            "ensures both rows carry a `tms_client_id` / `tms_project_id` "
            "string. Generates fresh values (`meditor-c-<nanoid>` / "
            "`meditor-p-<nanoid>`) for any side that's currently null; "
            "returns existing values unchanged when already set. "
            "Idempotent. Not part of the Argos contract — under the "
            "`_test/` prefix by convention. No authentication required."
        ),
        request_body=TagTenantRequestSerializer,
        responses={
            200: openapi.Response(
                description="Tenant tagged. Returns the resolved tms_*_id values.",
                examples={
                    "application/json": {
                        "client": {
                            "id": 2,
                            "name": "Acme",
                            "tms_client_id": "meditor-c-a1B2c3D4",
                            "was_generated": True,
                        },
                        "project": {
                            "id": 27,
                            "project_name": "Acme Localization",
                            "tms_project_id": "meditor-p-X9y8Z7w6",
                            "was_generated": False,
                        },
                    }
                },
            ),
            400: "INVALID_REQUEST_BODY",
            404: "UNKNOWN_CLIENT_ID or UNKNOWN_PROJECT_ID",
            409: "PROJECT_CLIENT_MISMATCH",
            500: "INTERNAL_ERROR",
        },
        tags=[SWAGGER_TAG],
    )
    def post(self, request):
        request_ser = TagTenantRequestSerializer(data=request.data)
        if not request_ser.is_valid():
            return error_response(
                "INVALID_REQUEST_BODY",
                "client_id and project_id are required integers.",
                http_status.HTTP_400_BAD_REQUEST,
                request=request,
                details=request_ser.errors,
            )

        client_id = request_ser.validated_data["client_id"]
        project_id = request_ser.validated_data["project_id"]

        try:
            client = Client.objects.get(id=client_id, is_deleted=False)
        except Client.DoesNotExist:
            return error_response(
                "UNKNOWN_CLIENT_ID",
                f"No client found for id={client_id}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        try:
            project = Project.objects.select_related("client").get(
                id=project_id, is_deleted=False
            )
        except Project.DoesNotExist:
            return error_response(
                "UNKNOWN_PROJECT_ID",
                f"No project found for id={project_id}.",
                http_status.HTTP_404_NOT_FOUND,
                request=request,
            )

        project_client_id = (
            project.client.client_id
            if project.client and getattr(project.client, "client_id", None)
            else None
        )
        if project_client_id != client.id:
            return error_response(
                "PROJECT_CLIENT_MISMATCH",
                (
                    "Project's owning client does not match the supplied "
                    "client_id. The project must be linked (via "
                    "ClientProfile) to the Client identified by client_id."
                ),
                http_status.HTTP_409_CONFLICT,
                request=request,
                details={
                    "client_id": client_id,
                    "project_id": project_id,
                    "expected_client_id": client.id,
                    "actual_client_id": project_client_id,
                },
            )

        try:
            client_value, client_generated = _ensure_tms_id(
                client, "tms_client_id", _TAG_TENANT_CLIENT_PREFIX
            )
            project_value, project_generated = _ensure_tms_id(
                project, "tms_project_id", _TAG_TENANT_PROJECT_PREFIX
            )
        except Exception:
            logger.exception(
                "M-Editor tag-tenant: failed to assign tms_*_id values"
            )
            return error_response(
                "INTERNAL_ERROR",
                "Failed to assign tms_*_id values.",
                http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                request=request,
            )

        return Response(
            {
                "client": {
                    "id": client.id,
                    "name": client.name,
                    "tms_client_id": client_value,
                    "was_generated": client_generated,
                },
                "project": {
                    "id": project.id,
                    "project_name": project.project_name,
                    "tms_project_id": project_value,
                    "was_generated": project_generated,
                },
            },
            status=http_status.HTTP_200_OK,
        )


def _ensure_tms_id(instance, field_name: str, prefix: str) -> tuple[str, bool]:
    """Return ``(value, was_generated)``. Generates + persists if missing.

    `tms_client_id` / `tms_project_id` have partial unique indexes; on the
    rare collision we retry once with a fresh nanoid. Two consecutive
    collisions across an 8-char base62 space are vanishingly unlikely —
    if it happens, we let the IntegrityError propagate to the caller.
    """
    existing = getattr(instance, field_name)
    if existing:
        return existing, False

    from django.db import IntegrityError, transaction

    for _ in range(2):
        candidate = f"{prefix}{generate_uuid()}"
        try:
            with transaction.atomic():
                setattr(instance, field_name, candidate)
                instance.save(update_fields=[field_name])
            return candidate, True
        except IntegrityError:
            setattr(instance, field_name, existing)
            continue
    raise IntegrityError(
        f"Could not generate unique {field_name} after 2 attempts."
    )
