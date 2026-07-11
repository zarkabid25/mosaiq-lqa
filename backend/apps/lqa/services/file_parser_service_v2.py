"""
V2 file-upload orchestration service.

Thin views delegate to this service; it handles the N-file bulk upload flow:
- Validate + extract headers via GenericFileParser BEFORE committing to the DB.
- On corruption: delete the temp file from disk and DO NOT create a FileUpload
  row. The per-file entry still appears in the response with error details.
- On success: create the FileUpload row (file persisted, parse_status='validated').
- Group all rows under a FileUploadGroup so the caller can track them together.

No raw parser exceptions leak out — the service always returns structured
per-file result dicts. The group never 500s if one file is bad; it marks that
file as 'failed' and continues.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from apps.lqa.models import FileUpload, FileUploadGroup
from apps.lqa.processors.v2 import (
    FileParseError,
    GenericFileParser,
    UnsupportedFormatError,
    ValidationError,
)
from apps.lqa.processors.v2.file_helpers import detect_format

logger = logging.getLogger(__name__)


class FileParserServiceV2:
    """Bulk-upload orchestration for the v2 endpoint."""

    MAX_FILES_PER_GROUP = 100  # hard cap to prevent abuse

    @classmethod
    def process_bulk_upload(
        cls,
        files: List[UploadedFile],
        *,
        user,
        include_hidden_rows: bool = False,
        include_repetition: bool = False,
    ) -> Dict:
        """Create a FileUploadGroup and ingest each file.

        Returns a dict with ``group_id`` and per-file ``files`` list. Corrupt
        files are never persisted — they appear in the response with
        ``parse_status='failed'`` and full error detail, but leave no FileUpload
        row and no bytes on disk.
        """
        if not files:
            raise ValidationError("No files provided", details={"files": []})
        if len(files) > cls.MAX_FILES_PER_GROUP:
            raise ValidationError(
                f"Too many files (max {cls.MAX_FILES_PER_GROUP})",
                details={"count": len(files), "max": cls.MAX_FILES_PER_GROUP},
            )

        with transaction.atomic():
            group = FileUploadGroup.objects.create(
                created_by=user,
                total_files=len(files),
            )

        file_results = [
            cls._ingest_single(
                file_obj,
                group=group,
                user=user,
                include_hidden_rows=include_hidden_rows,
                include_repetition=include_repetition,
            )
            for file_obj in files
        ]

        # Roll up group parse_status from per-file outcomes.
        statuses = {r["parse_status"] for r in file_results}
        if statuses == {"failed"}:
            group.parse_status = "failed"
        elif "failed" in statuses:
            group.parse_status = "partial"
        else:
            group.parse_status = "completed"
        group.save(update_fields=["parse_status"])

        logger.info(
            "v2 bulk upload done: group=%s status=%s total=%d failed=%d",
            group.id,
            group.parse_status,
            group.total_files,
            sum(1 for r in file_results if r["parse_status"] == "failed"),
        )

        return {
            "group_id": str(group.id),
            "total_files": group.total_files,
            "parse_status": group.parse_status,
            "files": file_results,
        }

    # ------------------------------------------------------------------ #
    # Single-file pipeline                                               #
    # ------------------------------------------------------------------ #

    @classmethod
    def _ingest_single(
        cls,
        file_obj: UploadedFile,
        *,
        group: FileUploadGroup,
        user,
        include_hidden_rows: bool,
        include_repetition: bool,
    ) -> Dict:
        """Validate-then-commit: corrupt files never reach the DB or final disk location.

        Pipeline:
            1. Stream the upload to a temp file (so GenericFileParser can read a path)
            2. Run validate() + extract_headers() on the temp path
            3a. Success -> create FileUpload row (re-streams file to media/), delete temp
            3b. Failure -> delete temp, do NOT create a FileUpload row, log + return error
        """
        tmp_path = cls._stream_to_tempfile(file_obj)

        # Capture before any reads — UploadedFile.size is the raw byte count
        # of the upload, set by Django when it parsed the multipart request.
        file_size_bytes = int(getattr(file_obj, "size", 0) or 0)

        try:
            headers = cls.validate_and_extract_headers(
                tmp_path, file_name=file_obj.name
            )
        except FileParseError as exc:
            cls._safe_delete(tmp_path)
            logger.warning(
                "v2 upload REJECTED (not persisted): file=%s code=%s detail=%s",
                file_obj.name,
                exc.error_code,
                exc.message or str(exc),
            )
            return cls._failure_payload(file_obj.name, exc, file_size_bytes)
        except Exception as exc:  # pragma: no cover — safety net
            cls._safe_delete(tmp_path)
            logger.exception(
                "v2 upload REJECTED (unexpected error): file=%s", file_obj.name
            )
            return cls._failure_payload(
                file_obj.name, FileParseError(str(exc)), file_size_bytes
            )

        # Validated — now commit to the DB + media/ storage.
        try:
            file_obj.seek(0)  # rewind for Django storage re-read
            upload = FileUpload.objects.create(
                file_name=file_obj.name,
                file_source=file_obj,
                include_hidden_rows=include_hidden_rows,
                include_repetition=include_repetition,
                created_by=user,
                upload_group=group,
                headers=headers,
                parse_status="validated",
            )
            logger.info(
                "v2 upload accepted: file=%s id=%s format=%s",
                upload.file_name,
                upload.id,
                headers.get("format", ""),
            )
            return cls._success_payload(upload, headers, file_size_bytes)
        finally:
            cls._safe_delete(tmp_path)

    # ------------------------------------------------------------------ #
    # Shared validate-and-extract step                                   #
    # ------------------------------------------------------------------ #

    @classmethod
    def validate_and_extract_headers(
        cls,
        path: Path,
        *,
        file_name: str,
    ) -> Dict[str, Any]:
        """Run GenericFileParser.validate() + extract_headers() against a
        file on disk and enrich with the word-count fields downstream
        callers rely on. Returns the final headers dict.

        Used by:
          - this service's bulk-upload loop (after streaming the upload
            to a tempfile)
          - apps.s3_ingest worker (after downloading the S3 object to a
            local path)

        Raises ``FileParseError`` on corruption. Callers are responsible
        for translating that into their own failure UX — this method does
        not write to the DB.
        """
        parser = GenericFileParser(path)
        parser.validate()
        headers = parser.extract_headers()

        # Persist source + target + segment counts so downstream callers
        # (cost estimation, number_of_words validation) can answer "how
        # big is this file?" without re-parsing. Cost-estimate's full-file
        # fast path reads these directly and skips the file-parse round
        # trip entirely.
        word_counts = cls._compute_word_counts(path, file_name)
        headers["total_words"] = word_counts["source_words"]  # legacy key (source-side)
        headers["total_source_words"] = word_counts["source_words"]
        headers["total_target_words"] = word_counts["target_words"]
        headers["total_segments"] = word_counts["segments"]
        headers["counted_source_column"] = word_counts.get("source_column", "")
        headers["counted_target_column"] = word_counts.get("target_column", "")
        return headers

    # ------------------------------------------------------------------ #
    # Helpers                                                            #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _stream_to_tempfile(file_obj: UploadedFile) -> Path:
        """Write the uploaded file to a NamedTemporaryFile and return its Path.

        We preserve the original extension so GenericFileParser's extension-based
        format detection works on the temp file.
        """
        suffix = Path(file_obj.name).suffix or ""
        tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        try:
            file_obj.seek(0)
            for chunk in file_obj.chunks():
                tmp.write(chunk)
        finally:
            tmp.close()
        return Path(tmp.name)

    @staticmethod
    def _safe_delete(path: Path) -> None:
        """Best-effort delete; log and continue on failure."""
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        except OSError as exc:
            logger.warning("v2 temp-file cleanup failed: path=%s err=%s", path, exc)

    # ------------------------------------------------------------------ #
    # Response payload builders                                          #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _format_size(num_bytes: int) -> str:
        """Render a byte count as ``"X.XX MB"``."""
        if num_bytes <= 0:
            return "0.00 MB"
        return f"{num_bytes / (1024 * 1024):.2f} MB"

    @staticmethod
    def _compute_word_counts(tmp_path: Path, file_name: str) -> Dict[str, Any]:
        """Source + target word counts and segment count, computed at upload time.

        Heuristically detects the source/target columns from common candidates
        (Source / Target / source / target / source_text / target_text). Returns
        zeros when columns cannot be identified or the file cannot be read —
        never raises, since a word-count miss must not fail an otherwise valid
        upload.

        Vectorized: uses ``.str.split().str.len().sum()`` instead of an apply
        lambda. Roughly 10× faster on large files.
        """
        import pandas as pd

        empty = {
            "source_words": 0,
            "target_words": 0,
            "segments": 0,
            "source_column": "",
            "target_column": "",
        }
        try:
            file_ext = Path(file_name).suffix.lower()
            df = None

            if file_ext in [".csv", ".tsv"]:
                delimiter = "\t" if file_ext == ".tsv" else ","
                df = pd.read_csv(tmp_path, delimiter=delimiter, dtype=str)
            elif file_ext in [".xlsx", ".xls"]:
                df = pd.read_excel(tmp_path, dtype=str)
            elif file_ext == ".json":
                # M-Editor InputBatchFile — re-use the v2 JSON parser so
                # ``Source`` / ``Target`` columns get populated the same
                # way every other consumer sees them. Without this branch
                # the function falls through, returns zeros, and the
                # v2 ingestion overwrites the (correct) ``total_words``
                # computed by ``_headers_json`` with 0.
                from apps.lqa.processors.v2.generic_parser import GenericFileParser

                df = GenericFileParser(tmp_path).parse()
            elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                from apps.lqa.services.file_parser_service import FileParserService

                file_type_map = {
                    ".xliff": "xliff",
                    ".xlf": "xliff",
                    ".mqxliff": "mqxliff",
                    ".sdlxliff": "sdlxliff",
                    ".mxliff": "xliff",
                    ".xtmxliff": "xtmxliff",
                }
                xliff_type = file_type_map.get(file_ext)
                if xliff_type:
                    parse_file, _, _ = FileParserService.get_file_processor(xliff_type)
                    df = parse_file(str(tmp_path))

            if df is None or df.empty:
                return empty

            source_candidates = ["Source", "source", "source_text", "Source Text"]
            target_candidates = ["Target", "target", "target_text", "Target Text"]
            source_column = next((c for c in source_candidates if c in df.columns), None)
            target_column = next((c for c in target_candidates if c in df.columns), None)

            def _count(col: Optional[str]) -> int:
                if not col:
                    return 0
                return int(
                    df[col].fillna("").astype(str).str.split().str.len().sum()
                )

            return {
                "source_words": _count(source_column),
                "target_words": _count(target_column),
                "segments": int(len(df)),
                "source_column": source_column or "",
                "target_column": target_column or "",
            }
        except Exception as exc:
            logger.warning(
                "v2 upload: word-count computation failed for %s: %s",
                file_name,
                exc,
            )
            return empty

    @classmethod
    def _success_payload(
        cls, upload: FileUpload, headers: Dict, file_size_bytes: int
    ) -> Dict:
        return {
            "id": upload.id,
            "uuid": upload.uuid,
            "slug": upload.slug,
            "file_name": upload.file_name,
            "parse_status": upload.parse_status,
            "format": headers.get("format", ""),
            "headers": headers,
            "file_size": cls._format_size(file_size_bytes),
            "total_words": int(headers.get("total_words", 0) or 0),
            "error": None,
        }

    @staticmethod
    def _resolve_format_from_name(file_name: str) -> str:
        """Best-effort format key for a failed upload.

        The file itself may be corrupt, but its extension is still mappable
        to a canonical format (e.g. '.xlf' -> 'xliff'). Returns '' only when
        the extension is genuinely unsupported.
        """
        try:
            return detect_format(file_name)
        except UnsupportedFormatError:
            return ""

    @classmethod
    def _failure_payload(
        cls, file_name: str, exc: FileParseError, file_size_bytes: int
    ) -> Dict:
        return {
            "id": None,  # not persisted — corrupt files leave no DB row
            "uuid": None,
            "slug": None,
            "file_name": file_name,
            "parse_status": "failed",
            "format": cls._resolve_format_from_name(file_name),
            "headers": {},
            "file_size": cls._format_size(file_size_bytes),
            "total_words": 0,
            "error": {
                "error_code": getattr(exc, "error_code", "PARSE_ERROR"),
                "message": getattr(exc, "message", "") or str(exc),
                "details": getattr(exc, "details", {}) or {},
            },
        }
