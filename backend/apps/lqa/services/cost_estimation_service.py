"""
Cost Estimation Service
Parses uploaded files, counts words, and estimates AI processing costs
across all available models using the dual-agent LQA pipeline parameters.
"""

import logging
import tempfile
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile

from apps.ai_providers.models import ModelPricing
from apps.ai_providers.services.pricing_service import PricingService
from apps.common.ai_model_config import get_all_models, get_default_model
from apps.lqa.services.file_parser_service import FileParserService
from apps.lqa.services.file_processing_service import FileProcessingService

logger = logging.getLogger(__name__)

# Configurable limits
MAX_FILES_PER_REQUEST = getattr(settings, "COST_ESTIMATE_MAX_FILES", 10)
MAX_FILE_SIZE_MB = getattr(settings, "COST_ESTIMATE_MAX_FILE_SIZE_MB", 100)


class TokenRatioConfig:
    """Language-aware token-to-word ratios by script family."""

    LATIN = Decimal("1.3")
    CJK = Decimal("2.0")
    ARABIC_HEBREW = Decimal("1.5")
    CYRILLIC = Decimal("1.4")
    DEFAULT = Decimal("1.3")

    SCRIPT_MAP = {
        "en": LATIN, "fr": LATIN, "de": LATIN, "es": LATIN,
        "pt": LATIN, "it": LATIN, "nl": LATIN, "sv": LATIN,
        "da": LATIN, "no": LATIN, "fi": LATIN, "pl": LATIN,
        "cs": LATIN, "sk": LATIN, "ro": LATIN, "hu": LATIN,
        "tr": LATIN, "vi": LATIN, "id": LATIN, "ms": LATIN,
        "tl": LATIN, "sw": LATIN, "ca": LATIN, "eu": LATIN,
        "gl": LATIN, "hr": LATIN, "sl": LATIN, "et": LATIN,
        "lv": LATIN, "lt": LATIN,
        "zh": CJK, "ja": CJK, "ko": CJK,
        "ar": ARABIC_HEBREW, "he": ARABIC_HEBREW, "fa": ARABIC_HEBREW,
        "ur": ARABIC_HEBREW,
        "ru": CYRILLIC, "uk": CYRILLIC, "bg": CYRILLIC,
        "sr": CYRILLIC, "mk": CYRILLIC, "be": CYRILLIC,
    }

    @classmethod
    def get_ratio(cls, language_code: Optional[str] = None) -> Decimal:
        """Return the token/word ratio for a given language code."""
        if not language_code:
            return cls.DEFAULT
        base_code = language_code.strip().lower().split("-")[0].split("_")[0]
        return cls.SCRIPT_MAP.get(base_code, cls.DEFAULT)


class PipelineConfig:
    """Constants for the dual-agent LQA pipeline token estimation."""

    AGENTS_COUNT = 2
    AVG_OUTPUT_TOKENS_PER_SEGMENT_PER_AGENT = 400
    FALLBACK_SYSTEM_PROMPT_TOKENS = 1500

    @classmethod
    def get_system_prompt_tokens(cls) -> int:
        """
        Read actual system prompt token count from the Prompt model.
        Falls back to FALLBACK_SYSTEM_PROMPT_TOKENS if prompts are not configured.

        Estimates tokens as: len(content) / 4 (average chars per token).
        """
        try:
            from apps.lqa.models import Prompt

            prompts = Prompt.objects.filter(
                category="lqa",
                prompt_type="system",
                is_active=True,
            ).values_list("content", flat=True)

            if not prompts:
                return cls.FALLBACK_SYSTEM_PROMPT_TOKENS

            max_tokens = 0
            for content in prompts:
                estimated_tokens = len(content) // 4
                max_tokens = max(max_tokens, estimated_tokens)

            return max_tokens if max_tokens > 0 else cls.FALLBACK_SYSTEM_PROMPT_TOKENS

        except Exception:
            return cls.FALLBACK_SYSTEM_PROMPT_TOKENS


class FileWordCounter:
    """Handles file parsing and word counting using existing LQA processors."""

    SUPPORTED_EXTENSIONS = FileProcessingService.ALLOWED_EXTENSIONS

    @classmethod
    def count_words_from_file(
        cls,
        uploaded_file: UploadedFile,
        source_column: str = "Source",
        target_column: str = "Target",
        segment_filter: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Parse an uploaded file and count words in source and target columns.

        ``segment_filter`` mirrors the Job model fields (``all_segment``,
        ``initial_row_number``, ``final_row_number``, ``percentage``,
        ``number_of_words``). When supplied with ``all_segment=False`` and any
        non-zero filter, the parsed DataFrame is sliced via
        ``JobService._filter_by_row_range`` so the returned counts reflect
        exactly the segments AI processing will run on.

        Returns:
            Dict with file_name, segments, source_words, target_words
        """
        file_name = uploaded_file.name
        file_ext = Path(file_name).suffix.lower()

        cls._validate_extension(file_ext)

        # Write to temp file and measure actual size
        tmp_path = tempfile.mktemp(suffix=file_ext)
        file_size_bytes = 0
        with open(tmp_path, "wb") as tmp:
            for chunk in uploaded_file.chunks():
                tmp.write(chunk)
                file_size_bytes += len(chunk)

        logger.info("File %s: wrote %d bytes to %s", file_name, file_size_bytes, tmp_path)

        cls._validate_size(file_name, file_size_bytes)

        try:
            df = cls._parse_file(tmp_path, file_ext, source_column, target_column)
            df = cls._apply_segment_filter(df, segment_filter, source_column)
            result = cls._count_from_dataframe(df, file_name, file_size_bytes)
            return cls._hardcode_word_count_totals(result, segment_filter)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    @classmethod
    def _hardcode_word_count_totals(
        cls,
        result: Dict[str, Any],
        segment_filter: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """When ``number_of_words`` is the *only* active filter, override the
        counted totals to exactly that number.

        The user typed "N words" — they expect the cost to reflect N words,
        not N source words plus whatever target text happened to live in the
        selected rows (target words come along for the ride during row
        slicing, but they're not what the user asked for).

        Word range, percentage, and "all segments" paths are left untouched
        because they have well-defined whole-segment semantics.

        Implementation note: we split N 50/50 between source and target and
        re-derive the segment count, mirroring ``estimate_from_word_count``.
        That keeps the downstream pipeline-token math consistent (it computes
        ``avg_text_tokens = (source + target) / segments``).
        """
        if not segment_filter or segment_filter.get("all_segment", True):
            return result

        nwords = int(segment_filter.get("number_of_words") or 0)
        initial_row = int(segment_filter.get("initial_row_number") or 0)
        final_row = int(segment_filter.get("final_row_number") or 0)
        pct = float(segment_filter.get("percentage") or 0)

        # Only hardcode when number_of_words is the active filter — row range
        # and percentage win on priority and have their own semantics.
        if nwords <= 0 or initial_row or final_row or pct > 0:
            return result

        half = nwords // 2
        result["source_words"] = half
        result["target_words"] = nwords - half
        result["total_words"] = nwords
        # Re-derive segments from the requested word count so the
        # avg-text-tokens-per-segment math stays self-consistent.
        result["segments"] = max(1, nwords // CostEstimationService.AVG_WORDS_PER_SEGMENT)
        return result

    @staticmethod
    def _apply_segment_filter(
        df: "pd.DataFrame",
        segment_filter: Optional[Dict[str, Any]],
        source_column: str,
    ) -> "pd.DataFrame":
        """Slice ``df`` per the user's segment selection.

        Reuses ``JobService._filter_by_row_range`` so the runtime AI-processing
        filter and the cost estimate stay byte-identical. Builds a lightweight
        stub with the same attribute surface the filter expects from a Job —
        we don't have a Job at pre-create time and don't want to manufacture
        one for a read-only computation.
        """
        if not segment_filter or segment_filter.get("all_segment", True):
            return df

        initial_row = int(segment_filter.get("initial_row_number") or 0)
        final_row = int(segment_filter.get("final_row_number") or 0)
        pct = float(segment_filter.get("percentage") or 0)
        words = int(segment_filter.get("number_of_words") or 0)
        if not (initial_row or final_row or pct or words):
            return df

        from types import SimpleNamespace
        from apps.jobs.services.job_service import JobService

        stub = SimpleNamespace(
            id=0,
            initial_row_number=initial_row,
            final_row_number=final_row,
            percentage=pct,
            number_of_words=words,
            source_column=source_column,
            all_segment=False,
        )
        return JobService._filter_by_row_range(df, stub)

    @classmethod
    def count_words_from_file_path(
        cls,
        file_path: str,
        file_name: str,
        source_column: str = "Source",
        target_column: str = "Target",
        job=None,
        segment_filter: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Parse an already-persisted file (e.g. a Job's stored upload) directly
        from disk — no temp copy, no cleanup. Used by the job-scoped cost
        estimate endpoint and the pre-job ``file_upload_id`` fast path.

        Two ways to scope the result to a subset of segments:
          * ``job`` — Job instance; filter fields read from its attributes.
          * ``segment_filter`` — dict with the same fields (mirrors the Job
            model). Used when no Job exists yet.
        """
        file_ext = Path(file_name).suffix.lower()
        cls._validate_extension(file_ext)

        file_size_bytes = Path(file_path).stat().st_size
        cls._validate_size(file_name, file_size_bytes)

        df = cls._parse_file(file_path, file_ext, source_column, target_column)

        # Job-bound filter (from the per-job estimate endpoint).
        if job is not None and not getattr(job, "all_segment", True):
            from apps.jobs.services.job_service import JobService
            df = JobService._filter_by_row_range(df, job)
        # Dict-bound filter (from the pre-job ``file_upload_id`` path).
        else:
            df = cls._apply_segment_filter(df, segment_filter, source_column)

        result = cls._count_from_dataframe(df, file_name, file_size_bytes)
        return cls._hardcode_word_count_totals(result, segment_filter)

    @classmethod
    def _validate_extension(cls, file_ext: str) -> None:
        """Validate file extension."""
        if file_ext not in cls.SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file format '{file_ext}'. "
                f"Supported: {', '.join(cls.SUPPORTED_EXTENSIONS)}"
            )

    @classmethod
    def _validate_size(cls, file_name: str, file_size_bytes: int) -> None:
        """Validate file size after writing to temp."""
        max_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
        if file_size_bytes > max_bytes:
            raise ValueError(
                f"File '{file_name}' is {file_size_bytes / 1024 / 1024:.1f}MB. "
                f"Maximum allowed: {MAX_FILE_SIZE_MB}MB."
            )

    @classmethod
    def _parse_file(
        cls,
        file_path: str,
        file_ext: str,
        source_column: str,
        target_column: str,
    ) -> pd.DataFrame:
        """
        Route to the correct parser using FileParserService.get_file_processor().
        Reuses the same parser routing as the main LQA pipeline.
        """
        file_type = FileProcessingService.FILE_TYPE_MAP.get(file_ext)
        if not file_type:
            raise ValueError(f"No parser available for extension: {file_ext}")

        parse_file_func, _, _ = FileParserService.get_file_processor(file_type)

        # Excel/CSV parsers accept column names; XLIFF parsers don't.
        # FILE_TYPE_MAP normalizes .tsv to "csv", so preserve the delimiter
        # from the original extension when using the CSV processor.
        if file_type in ("xlsx", "xls"):
            return parse_file_func(
                file_path,
                source_column=source_column,
                target_column=target_column,
            )
        elif file_type in ("csv", "tsv"):
            kwargs = {
                "source_column": source_column,
                "target_column": target_column,
            }
            if file_ext == ".tsv" or file_type == "tsv":
                kwargs["delimiter"] = "\t"
            return parse_file_func(file_path, **kwargs)
        else:
            return parse_file_func(file_path)

    @classmethod
    def _count_from_dataframe(
        cls, df: pd.DataFrame, file_name: str, file_size_bytes: int = 0
    ) -> Dict[str, Any]:
        """Count words from Source and Target columns of a parsed DataFrame.

        Vectorized — ``.str.split().str.len().sum()`` instead of an apply
        lambda. Roughly 10× faster on a 37k-row file.
        """
        segments = len(df)

        def _count(col: str) -> int:
            if col not in df.columns:
                return 0
            return int(df[col].fillna("").astype(str).str.split().str.len().sum())

        source_words = _count("Source")
        target_words = _count("Target")
        file_size_mb = round(file_size_bytes / (1024 * 1024), 2) if file_size_bytes else 0

        return {
            "file_name": file_name,
            "segments": segments,
            "source_words": source_words,
            "target_words": target_words,
            "total_words": source_words + target_words,
            "file_size_mb": file_size_mb,
        }


class CostEstimationService:
    """
    Orchestrates the full cost estimation pipeline:
    files -> word counts -> token estimates -> cost per model.
    """

    AVG_WORDS_PER_SEGMENT = 25

    @classmethod
    def estimate_from_files(
        cls,
        files: List[UploadedFile],
        source_column: str = "Source",
        target_column: str = "Target",
        source_language: Optional[str] = None,
        target_language: Optional[str] = None,
        segment_filter: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Full estimation from uploaded files.

        Raises:
            ValueError: If file count exceeds MAX_FILES_PER_REQUEST
        """
        if len(files) > MAX_FILES_PER_REQUEST:
            raise ValueError(
                f"Too many files ({len(files)}). Maximum allowed: {MAX_FILES_PER_REQUEST}."
            )

        file_results = []
        for uploaded_file in files:
            try:
                result = FileWordCounter.count_words_from_file(
                    uploaded_file,
                    source_column,
                    target_column,
                    segment_filter=segment_filter,
                )
                file_results.append(result)
            except Exception as e:
                logger.error("Error processing file %s: %s", uploaded_file.name, e)
                file_results.append({
                    "file_name": uploaded_file.name,
                    "segments": 0,
                    "source_words": 0,
                    "target_words": 0,
                    "error": str(e),
                })

        return cls._build_estimation(
            file_results, source_language, target_language
        )

    @classmethod
    def estimate_from_file_upload(
        cls,
        file_upload_id: int,
        source_column: str = "Source",
        target_column: str = "Target",
        source_language: Optional[str] = None,
        target_language: Optional[str] = None,
        segment_filter: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Estimate cost from an already-uploaded FileUpload row — no re-upload,
        no temp file write, optionally no parse.

        This is the **fast path** the frontend should prefer once a file has
        been uploaded via POST /api/lqa/file-upload/bulk/. Two cases:

        * Full-file estimate (no segment filter, or all_segment=True): we read
          the cached counts from ``FileUpload.headers`` (populated at upload
          time) and skip parsing entirely. **~50× faster** for big files.

        * Filtered estimate (row range / percentage / number_of_words): we
          parse the file from its already-on-disk location (skipping the
          re-upload + temp-write round trip). Still much faster than the
          ``files`` mode.
        """
        from apps.lqa.models import FileUpload
        from django.core.files.storage import default_storage

        try:
            file_upload = FileUpload.objects.get(id=file_upload_id)
        except FileUpload.DoesNotExist:
            raise ValueError(f"FileUpload with id={file_upload_id} not found.")

        if not file_upload.file_source:
            raise ValueError(
                f"FileUpload {file_upload_id} has no stored file (parse may have failed)."
            )

        file_path = default_storage.path(file_upload.file_source.name)
        file_name = file_upload.file_name

        # Fast path: full-file estimate served entirely from headers.
        # Only valid when the user-supplied columns match what _compute_word_counts
        # used at upload time — otherwise the cached zeros (or counts from the
        # wrong columns) would be served. Files with custom column names like
        # "en-US" / "de_DE" must fall through to a fresh parse.
        is_full_file = not segment_filter or segment_filter.get("all_segment", True)
        if is_full_file and cls._cache_matches_columns(
            file_upload, source_column, target_column
        ):
            cached = cls._build_file_result_from_headers(file_upload)
            if cached is not None:
                return cls._build_estimation([cached], source_language, target_language)

        # Standard path: parse from disk (no upload, no temp).
        try:
            file_size_bytes = Path(file_path).stat().st_size
        except OSError:
            file_size_bytes = 0

        try:
            file_result = FileWordCounter.count_words_from_file_path(
                file_path=file_path,
                file_name=file_name,
                source_column=source_column,
                target_column=target_column,
                segment_filter=segment_filter,
            )
        except Exception as e:
            logger.error("Error processing FileUpload %s: %s", file_upload_id, e)
            file_result = {
                "file_name": file_name,
                "segments": 0,
                "source_words": 0,
                "target_words": 0,
                "total_words": 0,
                "file_size_mb": round(file_size_bytes / (1024 * 1024), 2) if file_size_bytes else 0,
                "error": str(e),
            }

        return cls._build_estimation([file_result], source_language, target_language)

    # Column candidates that file_parser_service_v2._compute_word_counts uses
    # at upload time. The cache on FileUpload.headers is only valid for these
    # — unless the headers recorded the exact counted columns
    # (see counted_source_column / counted_target_column).
    _CACHE_SOURCE_CANDIDATES = {"source", "source_text", "source text"}
    _CACHE_TARGET_CANDIDATES = {"target", "target_text", "target text"}

    @classmethod
    def _cache_matches_columns(
        cls, file_upload, source_column: str, target_column: str
    ) -> bool:
        """True when the cached headers were computed for these column names.

        Two ways the cache is valid:
        1. The user picked default-named columns (Source/source/source_text and
           the Target equivalents) that the upload-time counter recognises.
        2. The FileUpload headers recorded ``counted_source_column`` /
           ``counted_target_column`` so we can verify an exact match here.
        Any other case (e.g. a fresh upload with ``en-US`` / ``de_DE`` columns
        that was never re-stamped) means the cache is stale relative to the
        user's mapping and we must re-parse.
        """
        src = (source_column or "").strip().lower()
        trg = (target_column or "").strip().lower()

        # Case 2: previous PUT recorded which columns the cache was built for.
        headers = file_upload.headers or {}
        cached_src_col = (headers.get("counted_source_column") or "").strip().lower()
        cached_trg_col = (headers.get("counted_target_column") or "").strip().lower()
        if cached_src_col and cached_trg_col:
            return src == cached_src_col and trg == cached_trg_col

        # Case 1: defaults that match the upload-time hardcoded candidate set.
        return (
            src in cls._CACHE_SOURCE_CANDIDATES
            and trg in cls._CACHE_TARGET_CANDIDATES
        )

    @staticmethod
    def _build_file_result_from_headers(file_upload) -> Optional[Dict[str, Any]]:
        """Read cached source/target/segment counts from a FileUpload's headers.

        Returns None when the cache isn't populated (older FileUpload rows
        uploaded before the cache existed); the caller falls back to parsing.
        """
        headers = file_upload.headers or {}
        cached_source = headers.get("total_source_words")
        cached_target = headers.get("total_target_words")
        cached_segments = headers.get("total_segments")
        if cached_source is None or cached_target is None or cached_segments is None:
            return None

        try:
            file_size_bytes = (
                file_upload.file_source.size if file_upload.file_source else 0
            )
        except (OSError, ValueError):
            file_size_bytes = 0

        source_words = int(cached_source)
        target_words = int(cached_target)
        return {
            "file_name": file_upload.file_name,
            "segments": int(cached_segments),
            "source_words": source_words,
            "target_words": target_words,
            "total_words": source_words + target_words,
            "file_size_mb": round(file_size_bytes / (1024 * 1024), 2) if file_size_bytes else 0,
        }

    @classmethod
    def estimate_from_word_count(
        cls,
        word_count: int,
        source_language: Optional[str] = None,
        target_language: Optional[str] = None,
        segment_filter: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Estimation from a total word count (no file upload needed).

        The word count is split 50/50 between source and target,
        and segments are estimated from average words per segment.

        When ``segment_filter`` is supplied with ``all_segment=False`` the
        word count is clamped to reflect the user's segment selection:
        ``percentage`` scales it, ``number_of_words`` caps it. Row range
        cannot apply at the raw-word-count level (no rows here) and is
        ignored — callers that need row-range filtering must send a file.
        """
        word_count = cls._clamp_word_count(word_count, segment_filter)
        half = word_count // 2
        estimated_segments = max(1, word_count // cls.AVG_WORDS_PER_SEGMENT)

        file_results = [
            {
                "file_name": "manual_input",
                "segments": estimated_segments,
                "source_words": half,
                "target_words": word_count - half,
            }
        ]
        return cls._build_estimation(
            file_results, source_language, target_language
        )

    @staticmethod
    def _clamp_word_count(
        word_count: int, segment_filter: Optional[Dict[str, Any]]
    ) -> int:
        """Apply percentage / number_of_words to a raw word count."""
        if not segment_filter or segment_filter.get("all_segment", True):
            return word_count

        pct = float(segment_filter.get("percentage") or 0)
        words = int(segment_filter.get("number_of_words") or 0)

        if pct > 0:
            word_count = int(word_count * pct / 100)
        if words > 0:
            word_count = min(word_count, words)
        return max(0, word_count)

    @classmethod
    def _build_estimation(
        cls,
        file_results: List[Dict[str, Any]],
        source_language: Optional[str],
        target_language: Optional[str],
    ) -> Dict[str, Any]:
        """Build the full estimation response from file results."""
        summary = cls._aggregate_file_results(file_results)

        source_ratio = TokenRatioConfig.get_ratio(source_language)
        target_ratio = TokenRatioConfig.get_ratio(target_language)

        estimated_source_tokens = int(summary["total_source_words"] * source_ratio)
        estimated_target_tokens = int(summary["total_target_words"] * target_ratio)

        system_prompt_tokens = PipelineConfig.get_system_prompt_tokens()

        pipeline = cls._calculate_pipeline_tokens(
            total_segments=summary["total_segments"],
            source_tokens=estimated_source_tokens,
            target_tokens=estimated_target_tokens,
            system_prompt_tokens=system_prompt_tokens,
        )

        cost_breakdown = cls._calculate_costs_for_all_models(pipeline)

        latest_update = cls._get_latest_pricing_timestamp()

        return {
            "summary": {
                "total_files": summary["total_files"],
                "total_segments": summary["total_segments"],
                "total_source_words": summary["total_source_words"],
                "total_target_words": summary["total_target_words"],
                "total_words": summary["total_words"],
                "estimated_source_tokens": estimated_source_tokens,
                "estimated_target_tokens": estimated_target_tokens,
                "source_token_ratio": float(source_ratio),
                "target_token_ratio": float(target_ratio),
            },
            "files": file_results,
            "pipeline_estimate": pipeline,
            "cost_by_model": cost_breakdown,
            "pricing_last_updated": latest_update,
        }

    @classmethod
    def _aggregate_file_results(
        cls, file_results: List[Dict[str, Any]]
    ) -> Dict[str, int]:
        """Sum up word counts across all files."""
        total_source = sum(f["source_words"] for f in file_results)
        total_target = sum(f["target_words"] for f in file_results)
        return {
            "total_files": len(file_results),
            "total_segments": sum(f["segments"] for f in file_results),
            "total_source_words": total_source,
            "total_target_words": total_target,
            "total_words": total_source + total_target,
        }

    @classmethod
    def _calculate_pipeline_tokens(
        cls,
        total_segments: int,
        source_tokens: int,
        target_tokens: int,
        system_prompt_tokens: int,
        agents_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Calculate total input/output tokens for the dual-agent pipeline.

        Separates tokens into:
        - cache_creation_tokens: system prompt written to cache once per agent
        - cache_read_tokens: system prompt read from cache for remaining segments
        - non_cached_input_tokens: segment text (source + target) — unique per segment
        - output_tokens: AI response tokens

        Pass agents_count=1 to get per-agent pipeline tokens (used when each
        agent runs a different model and must be priced independently).
        """
        agents = agents_count if agents_count is not None else PipelineConfig.AGENTS_COUNT
        output_per_agent = PipelineConfig.AVG_OUTPUT_TOKENS_PER_SEGMENT_PER_AGENT

        if total_segments == 0:
            return {
                "total_input_tokens": 0,
                "cache_creation_tokens": 0,
                "cache_read_tokens": 0,
                "non_cached_input_tokens": 0,
                "total_output_tokens": 0,
                "agents_count": agents,
                "system_prompt_tokens_per_agent": system_prompt_tokens,
                "avg_output_tokens_per_segment_per_agent": output_per_agent,
            }

        avg_text_tokens = (source_tokens + target_tokens) / total_segments

        cache_creation_tokens = int(system_prompt_tokens * agents)
        cache_read_tokens = int(system_prompt_tokens * agents * max(0, total_segments - 1))
        non_cached_input_tokens = int(avg_text_tokens * agents * total_segments)

        total_input = cache_creation_tokens + cache_read_tokens + non_cached_input_tokens
        total_output = int(output_per_agent * agents * total_segments)

        return {
            "total_input_tokens": total_input,
            "cache_creation_tokens": cache_creation_tokens,
            "cache_read_tokens": cache_read_tokens,
            "non_cached_input_tokens": non_cached_input_tokens,
            "total_output_tokens": total_output,
            "agents_count": agents,
            "system_prompt_tokens_per_agent": system_prompt_tokens,
            "avg_output_tokens_per_segment_per_agent": output_per_agent,
        }

    @classmethod
    def _calculate_costs_for_all_models(
        cls,
        pipeline: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Calculate cost for every model that has pricing data.
        Uses cache-aware pricing.
        """
        all_pricing = PricingService.get_all_pricing()
        active_models = get_all_models()
        default_models = {}

        for provider in active_models:
            try:
                default_models[provider] = get_default_model(provider)
            except (KeyError, Exception):
                pass

        cache_creation = pipeline["cache_creation_tokens"]
        cache_read = pipeline["cache_read_tokens"]
        non_cached = pipeline["non_cached_input_tokens"]
        output = pipeline["total_output_tokens"]

        results = []
        for pricing in all_pricing:
            cost_breakdown = cls._compute_cache_aware_cost(
                pricing, cache_creation, cache_read, non_cached, output
            )

            is_default = default_models.get(pricing.provider) == pricing.model_name

            results.append({
                "provider": pricing.provider,
                "model": pricing.model_name,
                "input_cost_per_million": float(pricing.input_cost_per_million),
                "output_cost_per_million": float(pricing.output_cost_per_million),
                "cache_read_cost_per_million": float(pricing.cache_read_cost_per_million) if pricing.cache_read_cost_per_million else None,
                "context_window": pricing.context_window,
                "max_output_tokens": pricing.max_output_tokens,
                "supports_caching": pricing.cache_read_cost_per_million is not None,
                "estimated_input_cost": float(cost_breakdown["input_cost"]),
                "estimated_output_cost": float(cost_breakdown["output_cost"]),
                "estimated_cache_savings": float(cost_breakdown["cache_savings"]),
                "estimated_total_cost": float(cost_breakdown["total_cost"]),
                "estimated_total_cost_without_cache": float(cost_breakdown["total_cost_without_cache"]),
                "is_default": is_default,
            })

        results.sort(key=lambda x: x["estimated_total_cost"], reverse=True)
        return results

    @classmethod
    def _compute_cache_aware_cost(
        cls,
        pricing: ModelPricing,
        cache_creation_tokens: int,
        cache_read_tokens: int,
        non_cached_input_tokens: int,
        output_tokens: int,
    ) -> Dict[str, Decimal]:
        """
        Calculate cost with cache-aware pricing.

        If the model supports caching:
          - cache_creation_tokens charged at cache_creation_cost (1.25x input)
          - cache_read_tokens charged at cache_read_cost (0.1x input)
          - non_cached_input_tokens charged at standard input_cost
        If no cache pricing available:
          - All input tokens charged at standard input_cost
        """
        # Widen Decimal precision locally so extreme token counts don't
        # overflow the default 28-digit context during quantize().
        with localcontext() as ctx:
            ctx.prec = 80

            million = Decimal("1000000")
            two_dp = Decimal("0.01")

            input_rate = pricing.input_cost_per_million
            output_rate = pricing.output_cost_per_million
            cache_create_rate = pricing.cache_creation_cost_per_million or input_rate
            cache_read_rate = pricing.cache_read_cost_per_million or input_rate

            cache_create_cost = (Decimal(str(cache_creation_tokens)) / million) * cache_create_rate
            cache_read_cost = (Decimal(str(cache_read_tokens)) / million) * cache_read_rate
            non_cached_cost = (Decimal(str(non_cached_input_tokens)) / million) * input_rate
            output_cost = (Decimal(str(output_tokens)) / million) * output_rate

            total_input_cost = (cache_create_cost + cache_read_cost + non_cached_cost).quantize(two_dp, rounding=ROUND_HALF_UP)
            total_output_cost = output_cost.quantize(two_dp, rounding=ROUND_HALF_UP)
            total_cost = total_input_cost + total_output_cost

            all_input_tokens = cache_creation_tokens + cache_read_tokens + non_cached_input_tokens
            no_cache_input_cost = ((Decimal(str(all_input_tokens)) / million) * input_rate).quantize(two_dp, rounding=ROUND_HALF_UP)
            total_without_cache = no_cache_input_cost + total_output_cost

            cache_savings = total_without_cache - total_cost

        return {
            "input_cost": total_input_cost,
            "output_cost": total_output_cost,
            "cache_savings": cache_savings,
            "total_cost": total_cost,
            "total_cost_without_cache": total_without_cache,
        }

    @classmethod
    def _get_latest_pricing_timestamp(cls) -> Optional[str]:
        """Get the most recent pricing update timestamp."""
        latest = (
            ModelPricing.objects.order_by("-last_updated_from_source")
            .values_list("last_updated_from_source", flat=True)
            .first()
        )
        return latest.isoformat() if latest else None

    @classmethod
    def estimate_for_job_agents(
        cls,
        job,
        agent1_provider: str,
        agent1_model: str,
        agent2_provider: str,
        agent2_model: str,
    ) -> Dict[str, Any]:
        """
        Estimate cost for a specific Job using its already-uploaded file,
        splitting the dual-agent pipeline across two (potentially different)
        models — one per agent.
        """
        if not job.file_upload_id:
            raise ValueError("Job has no uploaded file.")

        file_upload = job.file_upload
        file_path = file_upload.file_source.path
        file_name = file_upload.file_name or Path(file_path).name

        source_lang = (
            job.source_language.code if job.source_language_id else None
        )
        target_lang = (
            job.target_language.code if job.target_language_id else None
        )

        word_result = FileWordCounter.count_words_from_file_path(
            file_path=file_path,
            file_name=file_name,
            source_column=job.source_column or "Source",
            target_column=job.target_column or "Target",
            job=job,
        )

        source_ratio = TokenRatioConfig.get_ratio(source_lang)
        target_ratio = TokenRatioConfig.get_ratio(target_lang)
        source_tokens = int(word_result["source_words"] * source_ratio)
        target_tokens = int(word_result["target_words"] * target_ratio)
        system_tokens = PipelineConfig.get_system_prompt_tokens()

        per_agent_pipeline = cls._calculate_pipeline_tokens(
            total_segments=word_result["segments"],
            source_tokens=source_tokens,
            target_tokens=target_tokens,
            system_prompt_tokens=system_tokens,
            agents_count=1,
        )

        agent1 = cls._price_agent(agent1_provider, agent1_model, per_agent_pipeline)
        agent2 = cls._price_agent(agent2_provider, agent2_model, per_agent_pipeline)

        combined = float(
            (Decimal(str(agent1["estimated_cost"])) + Decimal(str(agent2["estimated_cost"])))
            .quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )

        return {
            "job_id": job.id,
            "file_name": file_name,
            "total_segments": word_result["segments"],
            "total_source_words": word_result["source_words"],
            "total_target_words": word_result["target_words"],
            "total_words": word_result["total_words"],
            "agent1": agent1,
            "agent2": agent2,
            "combined_total_cost": combined,
            "pricing_last_updated": cls._get_latest_pricing_timestamp(),
        }

    @classmethod
    def _price_agent(
        cls,
        provider: str,
        model_name: str,
        pipeline: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Price a single agent's pipeline tokens against the given model's rates."""
        try:
            pricing = ModelPricing.objects.get(provider=provider, model_name=model_name)
        except ModelPricing.DoesNotExist:
            raise ValueError(f"Pricing unavailable for {provider}/{model_name}.")

        cost_breakdown = cls._compute_cache_aware_cost(
            pricing,
            pipeline["cache_creation_tokens"],
            pipeline["cache_read_tokens"],
            pipeline["non_cached_input_tokens"],
            pipeline["total_output_tokens"],
        )

        return {
            "provider": provider,
            "model": model_name,
            "estimated_input_tokens": pipeline["total_input_tokens"],
            "estimated_output_tokens": pipeline["total_output_tokens"],
            "supports_caching": pricing.cache_read_cost_per_million is not None,
            "estimated_input_cost": float(cost_breakdown["input_cost"]),
            "estimated_output_cost": float(cost_breakdown["output_cost"]),
            "estimated_cache_savings": float(cost_breakdown["cache_savings"]),
            "estimated_cost": float(cost_breakdown["total_cost"]),
        }
