"""
V2 file-merge orchestration service.

Combines N already-uploaded FileUpload rows of the same extension into a new
FileUpload row + on-disk file. Sources are soft-archived (not deleted) so the
operation is reversible until the cleanup cron reclaims the bytes.

Pipeline:
    1. Load + authorize the source FileUpload rows.
    2. Validate same-extension + supported format + acceptable parse_status.
    3. Resolve disk paths.
    4. Format-specific merge into a tempfile (file_merger.merge_files).
    5. Re-validate the tempfile through GenericFileParser.
    6. Compute word counts for the merged file.
    7. In a transaction: create the merged FileUpload row, archive sources
       with merged_into pointing at the new row.
    8. Cleanup tempfile.

Errors become FileMergeError(code=..., message=..., details=...). The view
maps that to a single 400 response shape.
"""

from __future__ import annotations

import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from django.core.files import File
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from apps.lqa.models import FileUpload
from apps.lqa.processors.v2 import (
    FileParseError,
    GenericFileParser,
    UnsupportedFormatError,
    ValidationError,
)
from apps.lqa.processors.v2.file_merger import (
    SUPPORTED_MERGE_FORMATS,
    merge_files,
)
from apps.lqa.services.file_parser_service_v2 import FileParserServiceV2

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------------- #
# Typed errors                                                                  #
# ----------------------------------------------------------------------------- #


class FileMergeError(Exception):
    """Base for merge-flow errors with stable error codes for the API."""

    error_code = "MERGE_FAILED"

    def __init__(self, message: str = "", *, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class FileNotFoundForMerge(FileMergeError):
    error_code = "FILE_NOT_FOUND"


class MixedFormatsError(FileMergeError):
    error_code = "MIXED_FORMATS"


class UnsupportedFormatForMerge(FileMergeError):
    error_code = "UNSUPPORTED_FORMAT"


class InvalidParseStatusForMerge(FileMergeError):
    error_code = "INVALID_PARSE_STATUS"


class ColumnMismatchError(FileMergeError):
    error_code = "COLUMN_MISMATCH"


class LanguageMismatchError(FileMergeError):
    error_code = "LANGUAGE_MISMATCH"


# ----------------------------------------------------------------------------- #
# Service                                                                       #
# ----------------------------------------------------------------------------- #


# Maps the user's file extension -> canonical format key used by the merger.
_EXT_TO_FORMAT: Dict[str, str] = {
    ".csv": "csv",
    ".tsv": "csv",
    ".xlsx": "xlsx",
    ".xliff": "xliff",
    ".xlf": "xliff",
    ".mxliff": "xliff",
    ".mqxliff": "mqxliff",
    ".sdlxliff": "sdlxliff",
}


class FileMergerService:
    """Bulk-merge orchestration for already-uploaded files."""

    MIN_FILES = 2
    MAX_FILES = 100
    ACCEPTABLE_PARSE_STATUSES = {"validated", "parsed"}

    @classmethod
    def merge(
        cls,
        file_ids: List[int],
        *,
        user,
        output_name: Optional[str] = None,
    ) -> Dict:
        """Merge files identified by *file_ids*; return a v2-style success payload."""
        if len(file_ids) < cls.MIN_FILES:
            raise FileMergeError(
                f"Merge requires at least {cls.MIN_FILES} file_ids",
                details={"received": len(file_ids)},
            )
        if len(file_ids) > cls.MAX_FILES:
            raise FileMergeError(
                f"Merge supports at most {cls.MAX_FILES} files at once",
                details={"received": len(file_ids), "max": cls.MAX_FILES},
            )

        sources = cls._load_and_authorize(file_ids, user)
        ext = cls._validate_homogeneous(sources)
        file_format = _EXT_TO_FORMAT[ext]
        cls._validate_parse_status(sources)
        cls._validate_languages(sources, file_format)

        input_paths = [Path(default_storage.path(s.file_source.name)) for s in sources]

        tmp_path = cls._make_tempfile(ext)
        try:
            try:
                merge_stats = merge_files(input_paths, tmp_path, file_format=file_format)
            except ValidationError as exc:
                # ColumnMismatch is a ValidationError with a hint in details.
                hint = (exc.details or {}).get("error_code_hint")
                if hint == "COLUMN_MISMATCH":
                    raise ColumnMismatchError(exc.message, details=exc.details) from exc
                raise FileMergeError(exc.message, details=exc.details) from exc
            except UnsupportedFormatError as exc:
                raise UnsupportedFormatForMerge(exc.message, details=exc.details) from exc
            except FileParseError as exc:
                raise FileMergeError(exc.message, details=exc.details) from exc

            # Re-validate the merged output through the standard parser pipeline.
            parser = GenericFileParser(tmp_path)
            try:
                parser.validate()
                headers = parser.extract_headers()
            except FileParseError as exc:
                raise FileMergeError(
                    "Merged file failed re-validation",
                    details={"error_code": exc.error_code, "message": exc.message, **(exc.details or {})},
                ) from exc

            word_counts = FileParserServiceV2._compute_word_counts(tmp_path, "merged" + ext)
            headers["total_words"] = word_counts["source_words"]
            headers["total_source_words"] = word_counts["source_words"]
            headers["total_target_words"] = word_counts["target_words"]
            headers["total_segments"] = word_counts["segments"]
            headers["counted_source_column"] = word_counts.get("source_column", "")
            headers["counted_target_column"] = word_counts.get("target_column", "")
            headers["merged_from_ids"] = [s.id for s in sources]
            headers["merge_files_count"] = merge_stats["files_merged"]
            headers["merge_segments_written"] = merge_stats["segments_written"]

            final_name = cls._resolve_output_name(output_name, ext)
            file_size_bytes = tmp_path.stat().st_size

            with transaction.atomic(), tmp_path.open("rb") as fh:
                django_file = File(fh, name=final_name)
                merged = FileUpload.objects.create(
                    file_name=final_name,
                    file_source=django_file,
                    include_hidden_rows=False,
                    include_repetition=False,
                    created_by=user,
                    upload_group=None,
                    headers=headers,
                    parse_status="validated",
                )
                FileUpload.objects.filter(
                    id__in=[s.id for s in sources],
                    created_by=user,
                ).update(
                    archived_at=timezone.now(),
                    merged_into=merged,
                )

            logger.info(
                "merge done: merged_id=%s sources=%s format=%s segments=%d",
                merged.id,
                [s.id for s in sources],
                file_format,
                headers.get("total_segments", 0),
            )
            return cls._success_payload(merged, headers, file_size_bytes)
        finally:
            cls._safe_delete(tmp_path)

    # ------------------------------------------------------------------ #
    # Validation helpers                                                 #
    # ------------------------------------------------------------------ #

    @classmethod
    def _load_and_authorize(cls, file_ids: List[int], user) -> List[FileUpload]:
        """Fetch user-owned, non-archived rows in the order specified by *file_ids*."""
        rows = list(
            FileUpload.objects.filter(
                id__in=file_ids,
                created_by=user,
                archived_at__isnull=True,
            )
        )
        rows_by_id = {r.id: r for r in rows}
        missing = [fid for fid in file_ids if fid not in rows_by_id]
        if missing:
            raise FileNotFoundForMerge(
                "One or more file_ids not found, not owned by user, or already archived",
                details={"missing_ids": missing},
            )
        return [rows_by_id[fid] for fid in file_ids]

    @classmethod
    def _validate_homogeneous(cls, sources: List[FileUpload]) -> str:
        """All sources must share the same extension AND that extension must be supported."""
        suffixes = [Path(s.file_name).suffix.lower() for s in sources]
        unique = set(suffixes)
        if len(unique) > 1:
            raise MixedFormatsError(
                "All files must share the same extension",
                details={"extensions": sorted(unique)},
            )
        ext = suffixes[0]
        if ext not in _EXT_TO_FORMAT or _EXT_TO_FORMAT[ext] not in SUPPORTED_MERGE_FORMATS:
            raise UnsupportedFormatForMerge(
                f"Extension {ext!r} is not supported for merging",
                details={"extension": ext, "supported": sorted(_EXT_TO_FORMAT.keys())},
            )
        return ext

    # Language metadata only exists in XLIFF-family files; tabular formats
    # don't carry language at the FileUpload level, so cross-file language
    # consistency is the FE's responsibility there.
    _LANGUAGE_AWARE_FORMATS = {"xliff", "mqxliff"}

    @classmethod
    def _validate_languages(cls, sources: List[FileUpload], file_format: str) -> None:
        """Reject if XLIFF/MQXLIFF sources don't share source-language and target-language.

        Reads from ``FileUpload.headers["source_language"]`` and
        ``["target_language"]``, populated at upload time by
        ``GenericFileParser._headers_xliff``. Empty strings are normalized to
        ``""`` so a pair of files both missing the attribute don't false-positive.
        """
        if file_format not in cls._LANGUAGE_AWARE_FORMATS:
            return

        def _norm(val) -> str:
            return (val or "").strip().lower()

        source_langs = {s.id: _norm((s.headers or {}).get("source_language")) for s in sources}
        target_langs = {s.id: _norm((s.headers or {}).get("target_language")) for s in sources}

        unique_sources = set(source_langs.values())
        unique_targets = set(target_langs.values())

        if len(unique_sources) > 1:
            raise LanguageMismatchError(
                "All files must share the same source language",
                details={
                    "field": "source_language",
                    "values_by_file_id": source_langs,
                },
            )
        if len(unique_targets) > 1:
            raise LanguageMismatchError(
                "All files must share the same target language",
                details={
                    "field": "target_language",
                    "values_by_file_id": target_langs,
                },
            )

    @classmethod
    def _validate_parse_status(cls, sources: List[FileUpload]) -> None:
        bad = [
            {"id": s.id, "file_name": s.file_name, "parse_status": s.parse_status}
            for s in sources
            if s.parse_status not in cls.ACCEPTABLE_PARSE_STATUSES
        ]
        if bad:
            raise InvalidParseStatusForMerge(
                "All source files must have parse_status in "
                f"{sorted(cls.ACCEPTABLE_PARSE_STATUSES)}",
                details={"offenders": bad},
            )

    # ------------------------------------------------------------------ #
    # Tempfile + naming                                                  #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _make_tempfile(ext: str) -> Path:
        tmp = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
        tmp.close()
        return Path(tmp.name)

    @staticmethod
    def _safe_delete(path: Path) -> None:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        except OSError as exc:
            logger.warning("merger temp-file cleanup failed: path=%s err=%s", path, exc)

    @staticmethod
    def _resolve_output_name(output_name: Optional[str], ext: str) -> str:
        """Sanitize the user-supplied filename or generate a fallback."""
        if output_name:
            sanitized = Path(output_name).name  # strip any path components
            if Path(sanitized).suffix.lower() != ext:
                sanitized = f"{Path(sanitized).stem}{ext}"
            return sanitized
        return f"merged_{uuid.uuid4().hex[:8]}{ext}"

    # ------------------------------------------------------------------ #
    # Response builder                                                   #
    # ------------------------------------------------------------------ #

    @classmethod
    def _success_payload(
        cls,
        upload: FileUpload,
        headers: Dict,
        file_size_bytes: int,
    ) -> Dict:
        return {
            "id": upload.id,
            "uuid": upload.uuid,
            "slug": upload.slug,
            "file_name": upload.file_name,
            "parse_status": upload.parse_status,
            "format": headers.get("format", ""),
            "headers": headers,
            "file_size": FileParserServiceV2._format_size(file_size_bytes),
            "total_words": int(headers.get("total_words", 0) or 0),
            "merged_from_ids": headers.get("merged_from_ids", []),
            "error": None,
        }
