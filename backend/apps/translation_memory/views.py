"""Translation Memory ("References") API views.

Endpoint surface mirrors TermBase:

* ``POST /api/translation-memory/upload/`` — phase 1: file + scope, returns extracted headers.
* ``POST /api/translation-memory/<id>/column-selection/`` — phase 2: pick source / edited_target columns.
* ``GET  /api/translation-memory/list/`` — list TMs for a client (optionally filter by language pair).
* ``GET  /api/translation-memory/<id>/`` — detail with sample entries.
* ``POST /api/translation-memory/<id>/delete/`` — soft delete.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.languages.models import Language
from apps.translation_memory.models import TranslationMemoryConfig
from apps.translation_memory.serializers import (
    TranslationMemoryColumnSelectionSerializer,
    TranslationMemoryDetailSerializer,
    TranslationMemoryListSerializer,
    TranslationMemoryReplaceFileSerializer,
    TranslationMemoryUpdateSerializer,
    TranslationMemoryUploadSerializer,
)
from apps.translation_memory.services import TranslationMemoryFileService

logger = logging.getLogger(__name__)


_STORAGE_PREFIX = "translation_memories"


class _PatchValidationError(Exception):
    """Raised inside the PATCH transaction to roll back on validation failure.

    Caught by the outer handler and converted to HTTP 400. Internal use only.
    """


class TranslationMemoryUploadAPIView(APIView):
    """Phase 1 of upload — receive the file, persist it, return extracted headers."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @swagger_auto_schema(
        tags=["Translation Memory"],
        operation_summary="Upload Translation Memory file (Phase 1)",
        operation_description=(
            "Phase 1 of the two-phase Translation Memory upload.\n\n"
            "Receives an XLSX file plus scope metadata (client + language pair), "
            "persists the file under `media/translation_memories/`, scans all "
            "sheets + first 8 rows to detect the header row, and returns the "
            "extracted column headers so the client can render a column-picker.\n\n"
            "After this call, the user picks which column is `source` and which "
            "is `edited_target`, then calls Phase 2 (`column-selection/`) to "
            "bulk-create entries.\n\n"
            "**Supported file types:** `.xlsx` only in v1.\n\n"
            "**Multi-sheet / title-row handling:** scorecard-style files where the "
            "data isn't on sheet 1, row 1 are supported — the detector picks the "
            "row with the most unique non-empty cells across all sheets."
        ),
        manual_parameters=[
            openapi.Parameter(
                "file", openapi.IN_FORM, type=openapi.TYPE_FILE, required=True,
                description="XLSX file to upload",
            ),
            openapi.Parameter(
                "name", openapi.IN_FORM, type=openapi.TYPE_STRING, required=True,
                description="Human-readable name for the TM (shown in dropdowns)",
            ),
            openapi.Parameter(
                "description", openapi.IN_FORM, type=openapi.TYPE_STRING, required=False,
                description="Optional free-text description",
            ),
            openapi.Parameter(
                "client_id", openapi.IN_FORM, type=openapi.TYPE_INTEGER, required=True,
                description="Owning client ID",
            ),
            openapi.Parameter(
                "source_language_id", openapi.IN_FORM, type=openapi.TYPE_INTEGER, required=True,
                description="Source language ID — pairs with target_language_id to scope the TM",
            ),
            openapi.Parameter(
                "target_language_id", openapi.IN_FORM, type=openapi.TYPE_INTEGER, required=True,
                description="Target language ID — pairs with source_language_id to scope the TM",
            ),
        ],
        responses={
            201: openapi.Response(
                description="File saved, headers extracted. Call Phase 2 next.",
                examples={
                    "application/json": {
                        "id": 12,
                        "name": "Acme EN→FR Glossary v2",
                        "file_name": "acme_tm.xlsx",
                        "extracted_headers": ["Source", "Edited Target", "Domain"],
                        "is_processed": False,
                    }
                },
            ),
            400: openapi.Response(
                description="Header extraction failed (e.g. corrupt file, unreadable XLSX).",
                examples={
                    "application/json": {
                        "id": 12,
                        "extracted_headers": [],
                        "error": "Could not detect a header row in any sheet",
                    }
                },
            ),
            404: openapi.Response(description="Client or language not found"),
        },
    )
    def post(self, request):
        serializer = TranslationMemoryUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        client = get_object_or_404(Client, id=data["client_id"])
        source_language = get_object_or_404(Language, id=data["source_language_id"])
        target_language = get_object_or_404(Language, id=data["target_language_id"])

        upload = data["file"]
        ext = Path(upload.name).suffix.lower()
        # Filename: <name slug>_<uuid>.xlsx style — but keep it simple, mirror TermBase
        safe_name = data["name"].strip().replace("/", "_").replace("\\", "_")
        relative_path = f"{_STORAGE_PREFIX}/{safe_name}{ext}"
        saved_relative = default_storage.save(relative_path, ContentFile(upload.read()))
        absolute_path = default_storage.path(saved_relative)

        config = TranslationMemoryConfig.objects.create(
            created_by=request.user,
            client=client,
            name=data["name"],
            description=data.get("description", ""),
            source_language=source_language,
            target_language=target_language,
            file_path=absolute_path,
            file_name=upload.name,
            is_processed=False,
        )

        try:
            headers = TranslationMemoryFileService.extract_headers(absolute_path)
        except Exception as exc:
            # Couldn't even read the file — keep the row so the client can
            # see the error / retry, but flag it.
            config.processing_error = str(exc)
            config.save(update_fields=["processing_error", "updated_at"])
            logger.warning("TM upload header extraction failed for %s: %s", absolute_path, exc)
            return Response(
                {
                    "id": config.id,
                    "extracted_headers": [],
                    "error": str(exc),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "id": config.id,
                "name": config.name,
                "file_name": config.file_name,
                "extracted_headers": headers,
                "is_processed": False,
            },
            status=status.HTTP_201_CREATED,
        )


class TranslationMemoryColumnSelectionAPIView(APIView):
    """Phase 2 of upload — bulk-load entries using user-selected columns."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["Translation Memory"],
        operation_summary="Select source/edited_target columns (Phase 2)",
        operation_description=(
            "Phase 2 of the two-phase Translation Memory upload.\n\n"
            "Given the TM `id` returned by Phase 1 and the user's column choices, "
            "re-reads the persisted XLSX, normalizes each row "
            "(`(value or '').strip()`), and bulk-creates "
            "`TranslationMemoryEntry` rows. Sets `is_processed=True` on the "
            "`TranslationMemoryConfig` when finished.\n\n"
            "**Match semantics** (used later at AI time): trim whitespace, "
            "case-sensitive. Raw values are preserved on `source_raw` / "
            "`edited_target_raw` for audit; normalized values are stored on "
            "`source_normalized` / `edited_target_normalized` and indexed for "
            "fast `IN (...)` lookups during prompt-context building and "
            "post-AI suppression."
        ),
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["src_header", "trg_header"],
            properties={
                "src_header": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Column header to use as the source phrase",
                ),
                "trg_header": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Column header to use as the team-approved target (edited_target)",
                ),
            },
            example={"src_header": "Source", "trg_header": "Edited Target"},
        ),
        responses={
            200: openapi.Response(
                description="Entries created, TM is ready for use.",
                examples={
                    "application/json": {
                        "id": 12,
                        "name": "Acme EN→FR Glossary v2",
                        "is_processed": True,
                        "entries_count": 248,
                        "src_header": "Source",
                        "trg_header": "Edited Target",
                    }
                },
            ),
            400: openapi.Response(
                description="Headers not found in file, or file read failed.",
                examples={"application/json": {"error": "Column 'Source' not found in file"}},
            ),
            404: openapi.Response(description="Translation memory not found or already deleted"),
            500: openapi.Response(description="Unexpected error while loading entries"),
        },
    )
    def post(self, request, tm_id: int):
        config = get_object_or_404(TranslationMemoryConfig, id=tm_id, is_deleted=False)
        serializer = TranslationMemoryColumnSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            count = TranslationMemoryFileService.load_entries(
                config,
                src_header=data["src_header"],
                trg_header=data["trg_header"],
            )
        except ValueError as exc:
            config.processing_error = str(exc)
            config.is_processed = False
            config.save(update_fields=["processing_error", "is_processed", "updated_at"])
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:
            logger.exception("TM column selection failed for tm=%s", tm_id)
            config.processing_error = str(exc)
            config.is_processed = False
            config.save(update_fields=["processing_error", "is_processed", "updated_at"])
            return Response(
                {"error": "Failed to load TM entries", "detail": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "id": config.id,
                "name": config.name,
                "is_processed": True,
                "entries_count": count,
                "src_header": config.src_header,
                "trg_header": config.trg_header,
            },
            status=status.HTTP_200_OK,
        )


class TranslationMemoryListAPIView(APIView):
    """List TMs for a client, optionally filtered by language pair."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["Translation Memory"],
        operation_summary="List Translation Memories",
        operation_description=(
            "List Translation Memories. Soft-deleted rows are excluded.\n\n"
            "Use the `source_language_id` + `target_language_id` filters when "
            "populating the job-creation dropdown so only TMs matching the "
            "job's language pair are shown (the job-create serializer rejects "
            "language-pair mismatches with `LANGUAGE_MISMATCH`).\n\n"
            "Pass `is_default=true` to fetch only the default TM for the "
            "current scope — the wizard uses this to pre-select a default."
        ),
        manual_parameters=[
            openapi.Parameter(
                "client_id", openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=False,
                description="Filter by owning client ID",
            ),
            openapi.Parameter(
                "source_language_id", openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=False,
                description="Filter by source language ID (use with target_language_id for pair scoping)",
            ),
            openapi.Parameter(
                "target_language_id", openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=False,
                description="Filter by target language ID (use with source_language_id for pair scoping)",
            ),
            openapi.Parameter(
                "is_default", openapi.IN_QUERY, type=openapi.TYPE_BOOLEAN, required=False,
                description=(
                    "If `true`, returns only TMs flagged as default. Combine with "
                    "`client_id` + `source_language_id` + `target_language_id` to "
                    "fetch the single default for a specific scope."
                ),
            ),
        ],
        responses={
            200: openapi.Response(
                description="Array of TM summaries",
                examples={
                    "application/json": [
                        {
                            "id": 12,
                            "name": "Acme EN→FR Glossary v2",
                            "description": "",
                            "source_language": "en",
                            "target_language": "fr",
                            "entries_count": 248,
                            "is_processed": True,
                            "created_by_name": "Jane Doe",
                            "created_at": "2026-05-10T14:32:00Z",
                        }
                    ]
                },
            ),
        },
    )
    def get(self, request):
        client_id = request.query_params.get("client_id")
        source_lang = request.query_params.get("source_language_id")
        target_lang = request.query_params.get("target_language_id")
        is_default_raw = request.query_params.get("is_default")

        qs = TranslationMemoryConfig.objects.filter(is_deleted=False)
        if client_id:
            qs = qs.filter(client_id=client_id)
        if source_lang:
            qs = qs.filter(source_language_id=source_lang)
        if target_lang:
            qs = qs.filter(target_language_id=target_lang)
        if is_default_raw is not None and is_default_raw.lower() in ("true", "1", "yes"):
            qs = qs.filter(is_default=True)

        return Response(
            TranslationMemoryListSerializer(qs, many=True).data,
            status=status.HTTP_200_OK,
        )


class TranslationMemoryDetailAPIView(APIView):
    """Return one TM with sample entries."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["Translation Memory"],
        operation_summary="Get Translation Memory detail",
        operation_description=(
            "Return one Translation Memory's metadata plus a small sample of "
            "its entries (for preview in resource cards / dropdowns). Use the "
            "list endpoint for paginated browsing; this endpoint is intentionally "
            "preview-only."
        ),
        responses={
            200: openapi.Response(
                description="TM detail + sample entries",
                examples={
                    "application/json": {
                        "id": 12,
                        "name": "Acme EN→FR Glossary v2",
                        "description": "",
                        "client_id": 4,
                        "source_language": "en",
                        "target_language": "fr",
                        "entries_count": 248,
                        "is_processed": True,
                        "sample_entries": [
                            {"source": "Click here", "edited_target": "Cliquez ici"},
                            {"source": "Settings", "edited_target": "Paramètres"},
                        ],
                        "created_at": "2026-05-10T14:32:00Z",
                    }
                },
            ),
            404: openapi.Response(description="Translation memory not found or already deleted"),
        },
    )
    def get(self, request, tm_id: int):
        config = get_object_or_404(TranslationMemoryConfig, id=tm_id, is_deleted=False)
        return Response(
            TranslationMemoryDetailSerializer(config).data,
            status=status.HTTP_200_OK,
        )

    @swagger_auto_schema(
        tags=["Translation Memory"],
        operation_summary="Update Translation Memory metadata, columns, or default flag",
        operation_description=(
            "Partial update — any combination of `name`, `description`, "
            "`src_header`, `trg_header`, `is_default` is accepted. **Language "
            "pair and owning client are immutable** (changing them would "
            "invalidate jobs already linked to this TM).\n\n"
            "When `src_header` / `trg_header` are provided (must be together), "
            "all existing `TranslationMemoryEntry` rows for this TM are "
            "dropped and rebuilt from the file. Old "
            "`AIProcessingResult.error_N_suppressed_by_tm` FKs that pointed "
            "at the old entries are set to NULL (on_delete=SET_NULL), but "
            "`error_N_is_tm_suppressed=True` and the timestamp survive on "
            "the result row — the audit trail is preserved at the config "
            "level.\n\n"
            "When `is_default=true` is sent, any other TM in the same "
            "(client, source_language, target_language) scope that currently "
            "has `is_default=True` is transparently set to `False` inside "
            "the same transaction. The wizard uses this flag to pre-select "
            "a TM for new jobs matching the scope.\n\n"
            "To replace the file itself, use `PUT /<id>/replace-file/`."
        ),
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "name": openapi.Schema(type=openapi.TYPE_STRING),
                "description": openapi.Schema(type=openapi.TYPE_STRING),
                "src_header": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="New source column (must travel with trg_header)",
                ),
                "trg_header": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="New edited_target column (must travel with src_header)",
                ),
                "is_default": openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    description=(
                        "Toggle the default-for-scope flag. Setting `true` "
                        "auto-clears the prior default in the same "
                        "(client, source_language, target_language) scope."
                    ),
                ),
            },
            example={"is_default": True},
        ),
        responses={
            200: openapi.Response(
                description=(
                    "TM updated. If columns were re-selected, "
                    "`entries_count` reflects the rebuilt entry table."
                ),
            ),
            400: openapi.Response(description="Validation error or column not found in file"),
            404: openapi.Response(description="TM not found or already deleted"),
            500: openapi.Response(description="Unexpected error while rebuilding entries"),
        },
    )
    def patch(self, request, tm_id: int):
        config = get_object_or_404(TranslationMemoryConfig, id=tm_id, is_deleted=False)
        serializer = TranslationMemoryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Re-column is the only step that can fail mid-way; wrap everything in
        # a transaction so a failed rebuild doesn't leave a half-applied state
        # (e.g. name changed but entries broken). Default-swap also needs to be
        # atomic so the unique constraint never sees two defaults in the same
        # scope.
        try:
            with transaction.atomic():
                update_fields: list[str] = []
                if "name" in data:
                    config.name = data["name"]
                    update_fields.append("name")
                if "description" in data:
                    config.description = data["description"]
                    update_fields.append("description")

                if "is_default" in data:
                    new_default = bool(data["is_default"])
                    if new_default:
                        # Clear any prior default in the same scope first so the
                        # partial unique index (tm_one_default_per_scope) is
                        # never violated. We do this inside the transaction;
                        # only non-deleted rows are touched.
                        TranslationMemoryConfig.objects.filter(
                            client=config.client,
                            source_language=config.source_language,
                            target_language=config.target_language,
                            is_default=True,
                            is_deleted=False,
                        ).exclude(pk=config.pk).update(is_default=False, updated_at=timezone.now())
                    config.is_default = new_default
                    update_fields.append("is_default")

                if "src_header" in data and "trg_header" in data:
                    try:
                        TranslationMemoryFileService.load_entries(
                            config,
                            src_header=data["src_header"],
                            trg_header=data["trg_header"],
                        )
                    except ValueError as exc:
                        # Capture the error on the row but raise to abort the txn.
                        config.processing_error = str(exc)
                        config.save(update_fields=["processing_error", "updated_at"])
                        raise _PatchValidationError(str(exc))

                if update_fields:
                    update_fields.append("updated_at")
                    config.save(update_fields=update_fields)
        except _PatchValidationError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:
            logger.exception("TM re-column failed for tm=%s", tm_id)
            config.processing_error = str(exc)
            config.save(update_fields=["processing_error", "updated_at"])
            return Response(
                {"error": "Failed to rebuild TM entries", "detail": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        config.refresh_from_db()
        return Response(
            TranslationMemoryDetailSerializer(config).data,
            status=status.HTTP_200_OK,
        )


class TranslationMemoryReplaceFileAPIView(APIView):
    """Replace the on-disk XLSX. Drops existing entries; caller must
    re-select columns afterwards.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @swagger_auto_schema(
        tags=["Translation Memory"],
        operation_summary="Replace the TM file (PUT new XLSX)",
        operation_description=(
            "Swap the XLSX backing this Translation Memory.\n\n"
            "The config row keeps its `id`, `name`, `description`, language "
            "pair, and owning client. All existing `TranslationMemoryEntry` "
            "rows are dropped (audit FKs on prior `AIProcessingResult` rows "
            "go NULL via `on_delete=SET_NULL`, but `is_tm_suppressed=True` "
            "and the timestamp survive — the audit trail is preserved at "
            "the config level).\n\n"
            "After this call, `is_processed` is `False` and `src_header` / "
            "`trg_header` are cleared. The response returns the freshly "
            "extracted headers; call `column-selection/` (or "
            "`PATCH /<id>/` with `src_header` + `trg_header`) to rebuild "
            "entries.\n\n"
            "**Supported file types:** `.xlsx` only."
        ),
        manual_parameters=[
            openapi.Parameter(
                "file", openapi.IN_FORM, type=openapi.TYPE_FILE, required=True,
                description="Replacement XLSX",
            ),
        ],
        responses={
            200: openapi.Response(
                description="File replaced; columns must be re-selected next.",
                examples={
                    "application/json": {
                        "id": 12,
                        "name": "Acme EN→FR Glossary",
                        "file_name": "acme_tm_v3.xlsx",
                        "extracted_headers": ["Source", "Edited Target", "Domain"],
                        "is_processed": False,
                    }
                },
            ),
            400: openapi.Response(description="Validation error or header extraction failed"),
            404: openapi.Response(description="TM not found or already deleted"),
        },
    )
    def put(self, request, tm_id: int):
        config = get_object_or_404(TranslationMemoryConfig, id=tm_id, is_deleted=False)
        serializer = TranslationMemoryReplaceFileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        upload = serializer.validated_data["file"]
        ext = Path(upload.name).suffix.lower()
        safe_name = config.name.strip().replace("/", "_").replace("\\", "_")
        relative_path = f"{_STORAGE_PREFIX}/{safe_name}{ext}"
        saved_relative = default_storage.save(relative_path, ContentFile(upload.read()))
        absolute_path = default_storage.path(saved_relative)

        # Drop old entries so a stale `is_processed=True` state can't be used.
        # AIProcessingResult.error_N_suppressed_by_tm has on_delete=SET_NULL so
        # audit FKs are cleared automatically — is_tm_suppressed=True survives.
        config.entries.all().delete()
        config.file_path = absolute_path
        config.file_name = upload.name
        config.src_header = ""
        config.trg_header = ""
        config.is_processed = False
        config.entries_count = 0
        config.processing_error = ""
        config.save(update_fields=[
            "file_path", "file_name", "src_header", "trg_header",
            "is_processed", "entries_count", "processing_error", "updated_at",
        ])
        logger.info("TM %s file replaced: %s (%d bytes)", tm_id, upload.name, upload.size)

        try:
            headers = TranslationMemoryFileService.extract_headers(absolute_path)
        except Exception as exc:
            config.processing_error = str(exc)
            config.save(update_fields=["processing_error", "updated_at"])
            logger.warning("TM file-replace header extraction failed for %s: %s", absolute_path, exc)
            return Response(
                {
                    "id": config.id,
                    "extracted_headers": [],
                    "error": str(exc),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "id": config.id,
                "name": config.name,
                "file_name": config.file_name,
                "extracted_headers": headers,
                "is_processed": False,
            },
            status=status.HTTP_200_OK,
        )


class TranslationMemoryDeleteAPIView(APIView):
    """Soft-delete a TM. The on-disk file stays for audit/reactivation."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["Translation Memory"],
        operation_summary="Soft-delete a Translation Memory",
        operation_description=(
            "Soft-delete a Translation Memory by setting `is_deleted=True`.\n\n"
            "Soft-deleted TMs are excluded from list endpoints and cannot be "
            "selected on new jobs, but the on-disk XLSX and `TranslationMemoryEntry` "
            "rows are preserved so existing jobs that reference this TM keep "
            "working (audit FKs on `AIProcessingResult.error_N_suppressed_by_tm` "
            "stay resolvable).\n\n"
            "There is no un-delete endpoint — flip `is_deleted` directly in the "
            "admin if you need to reactivate."
        ),
        responses={
            200: openapi.Response(
                description="Translation memory soft-deleted",
                examples={
                    "application/json": {
                        "success": True,
                        "id": 12,
                        "message": "Translation memory deleted",
                    }
                },
            ),
            404: openapi.Response(description="Translation memory not found or already deleted"),
        },
    )
    def post(self, request, tm_id: int):
        config = get_object_or_404(TranslationMemoryConfig, id=tm_id, is_deleted=False)
        config.is_deleted = True
        config.save(update_fields=["is_deleted", "updated_at"])
        return Response(
            {
                "success": True,
                "id": config.id,
                "message": "Translation memory deleted",
            },
            status=status.HTTP_200_OK,
        )
