import io
import logging
from datetime import timedelta
from pathlib import Path

import pandas as pd
from celery import shared_task
from django.core.files.storage import default_storage
from django.utils import timezone

from apps.jobs.models import Job
from apps.projects.models import Project
from apps.jobs.services.term_base_matching_service import TermBaseMatchingService

logger = logging.getLogger(__name__)


@shared_task
def cleanup_old_deleted_records():

    try:
        one_month_ago = timezone.now() - timedelta(days=30)

        # Clean up old deleted jobs
        old_jobs = Job.all_objects.filter(is_deleted=True, deleted_at__lt=one_month_ago)
        deleted_jobs_count = old_jobs.count()
        old_jobs.delete()

        # Clean up old deleted projects
        old_projects = Project.all_objects.filter(
            is_deleted=True, deleted_at__lt=one_month_ago
        )
        deleted_projects_count = old_projects.count()
        old_projects.delete()

        logger.info(
            f"Cleanup completed: {deleted_jobs_count} jobs, {deleted_projects_count} projects removed"
        )

        return {
            "deleted_jobs": deleted_jobs_count,
            "deleted_projects": deleted_projects_count,
            "timestamp": timezone.now().isoformat(),
        }

    except Exception as e:
        logger.error(f"Error during cleanup: {str(e)}")
        raise e


def enqueue_term_base_matching(
    job_id: int, *, rematch: bool = False, ttl: int = 30
) -> bool:
    """Atomically dedup-then-enqueue ``run_term_base_matching``.

    Use this from signal/view paths instead of calling ``.delay()`` directly.
    Multiple dispatchers within ``ttl`` seconds — common during wizard
    finalization where several ``post_save`` signals fire on the same Job
    save — collapse to a single Celery task.

    Returns True if a task was enqueued, False if a duplicate was suppressed.
    """
    from django.core.cache import cache

    lock_key = f"tb_match:dispatch:{job_id}:{int(rematch)}"
    if not cache.add(lock_key, "1", timeout=ttl):
        logger.info(
            "TB matching dispatch suppressed for job %s (rematch=%s): "
            "another dispatch within %ds window",
            job_id,
            rematch,
            ttl,
        )
        return False
    run_term_base_matching.delay(job_id=job_id, rematch=rematch)
    return True


@shared_task(queue="ai")
def run_term_base_matching(job_id: int, rematch: bool = False) -> dict:
    """
    Match a job's source segments against its attached term base.

    Runs on the high-priority "ai" queue (same queue AI processing uses)
    so it isn't starved behind unrelated default-queue tasks. The task
    flips ``Job.ai_processing_status`` to:
      - "pending"  on successful completion (user can now start AI)
      - "failed"   on hard error (UI can offer a retry)

    When rematch=True, existing TermBaseMatch rows for the job are soft-
    deleted before matching runs again. Use this path when the user has
    re-uploaded a glossary, edited the TB, or simply wants to retry after
    an earlier skip.
    """
    def _flip_status(status: str, reason: str = None):
        """
        Idempotent status flip. Only flips from 'getting_ready' so we
        don't clobber a status the user has already advanced past.
        """
        try:
            updates = {"ai_processing_status": status}
            if reason:
                updates["ai_failure_reason"] = reason
            Job.objects.filter(
                id=job_id, ai_processing_status="getting_ready"
            ).update(**updates)
        except Exception as flip_err:
            logger.warning(
                "TB matching: could not flip status for job %s → %s: %s",
                job_id, status, flip_err,
            )

    try:
        job = Job.objects.get(id=job_id, is_deleted=False)

        if rematch:
            from apps.term_base.models import TermBaseMatch
            cleared = TermBaseMatch.objects.filter(
                job_id=job_id, is_deleted=False
            ).update(is_deleted=True)
            logger.info(
                "TB rematch requested for job %s: cleared %d existing matches",
                job_id,
                cleared,
            )

        # Quick preflight checks
        if not job.term_base_id:
            logger.warning(
                "TB match skipped for job %s: no term base attached to job",
                job_id,
            )
            # No TB to match → unblock AI immediately
            _flip_status("pending")
            return {"success": True, "skipped": True, "reason": "no_term_base"}

        if not job.file_upload or not job.source_column:
            logger.warning(
                "TB match skipped for job %s: missing file_upload=%s or source_column=%r",
                job_id,
                bool(job.file_upload),
                job.source_column,
            )
            # Mark failed so the UI can show a retry path; user will need
            # to fix the missing file/source-column before AI can run.
            _flip_status(
                "failed",
                reason="TB matching skipped: missing file_upload or source_column",
            )
            return {
                "success": True,
                "skipped": True,
                "reason": "missing_file_or_source_column",
            }

        # ── Source 1: Redis cache (survives ephemeral storage wipe) ──
        from django.core.cache import cache
        from apps.lqa.services.queue_service import TB_SEGMENTS_CACHE_PREFIX
        segments_data = cache.get(f"{TB_SEGMENTS_CACHE_PREFIX}{job_id}")
        if segments_data:
            logger.info(
                f"TB matching: loaded {len(segments_data)} segments from Redis cache for job {job_id}"
            )
        else:
            # ── Source 2: Read from storage (local dev or persistent volumes) ──
            file_loaded = False
            if job.file_upload and job.file_upload.file_source:
                file_name = job.file_upload.file_source.name
                if default_storage.exists(file_name):
                    file_suffix = Path(job.file_upload.file_name).suffix.lower()
                    with default_storage.open(file_name, "rb") as fh:
                        file_bytes = io.BytesIO(fh.read())

                    if file_suffix in [".xlsx", ".xls"]:
                        df_raw = pd.read_excel(file_bytes, dtype=str)
                    elif file_suffix in [".csv", ".tsv"]:
                        delimiter = "\t" if file_suffix == ".tsv" else ","
                        df_raw = pd.read_csv(file_bytes, delimiter=delimiter, dtype=str)
                    elif file_suffix in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                        from apps.lqa.services.file_parser_service import FileParserService
                        _xliff_type_map = {
                            ".xliff": "xliff", ".xlf": "xliff",
                            ".mqxliff": "mqxliff", ".sdlxliff": "sdlxliff",
                            ".mxliff": "mxliff", ".xtmxliff": "xtmxliff",
                        }
                        _ft = _xliff_type_map.get(file_suffix)
                        if _ft:
                            _parse_file, _, _ = FileParserService.get_file_processor(_ft)
                            file_bytes.seek(0)
                            import tempfile, os
                            with tempfile.NamedTemporaryFile(suffix=file_suffix, delete=False) as tmp:
                                tmp.write(file_bytes.read())
                                tmp_path = tmp.name
                            try:
                                df_raw = _parse_file(tmp_path)
                            finally:
                                os.unlink(tmp_path)
                        else:
                            df_raw = None
                    else:
                        df_raw = None
                        logger.info(f"TB match: unsupported file type {file_suffix}, trying DB fallback")

                    if df_raw is not None:
                        col_map = {c.strip(): c for c in df_raw.columns}
                        if job.source_column.strip() in col_map:
                            src_col = col_map[job.source_column.strip()]
                            segments_data = [
                                {"segment_order": idx, job.source_column: "" if pd.isna(val) else str(val)}
                                for idx, val in enumerate(df_raw[src_col].tolist(), start=1)
                            ]
                            file_loaded = True
                            logger.info(f"TB matching: loaded {len(segments_data)} segments from disk for job {job_id}")
                        else:
                            logger.info(
                                f"TB match: source column '{job.source_column}' not found in file, trying DB fallback"
                            )

            # ── Source 3: Read from AIProcessingResult (after AI processing completes) ──
            if not file_loaded:
                from apps.lqa.models import AIProcessingResult
                ai_results = (
                    AIProcessingResult.objects
                    .filter(job_id=job_id, is_deleted=False)
                    .exclude(original_source__isnull=True)
                    .exclude(original_source="")
                    .values_list("segment_order", "original_source")
                    .order_by("segment_order")
                )
                if ai_results:
                    segments_data = [
                        {"segment_order": seg_order, job.source_column: src_text}
                        for seg_order, src_text in ai_results
                    ]
                    logger.info(
                        f"TB matching: loaded {len(segments_data)} segments from AIProcessingResult for job {job_id}"
                    )
                else:
                    logger.warning(
                        f"TB match skipped for job {job_id}: no Redis cache, no file on disk, "
                        f"no AI processing results in DB"
                    )
                    return {"success": True, "skipped": True, "reason": "no_segment_source_available"}

        if not segments_data:
            logger.info("TB match skipped: no segments available")
            _flip_status("pending")  # nothing to match; let AI proceed
            return {"success": True, "skipped": True, "reason": "no_segments"}

        # ── Apply the same row-range / percentage / word-count filter that
        # AI processing uses, so TB matching only scans the subset the user
        # actually selected. Without this, a 1k-of-15k slice still scanned
        # all 15k rows.
        segments_data = _apply_segment_filter(segments_data, job)
        logger.info(
            f"TB matching: scanning {len(segments_data)} segments after filter "
            f"(initial_row={job.initial_row_number}, final_row={job.final_row_number}, "
            f"percentage={getattr(job, 'percentage', 0)}, "
            f"number_of_words={getattr(job, 'number_of_words', 0)})"
        )

        result = TermBaseMatchingService.match_job_segments(
            job_id=job.id, segments_data=segments_data
        )
        logger.info(f"TB matching finished for job {job.id}: {result}")

        # Reclaim Redis memory now that the long-lived TB segments cache
        # has served its purpose. The 24 h TTL would do this eventually,
        # but proactively clearing it avoids ~6 MB/job of dead state.
        try:
            cache.delete(f"{TB_SEGMENTS_CACHE_PREFIX}{job_id}")
        except Exception:
            pass

        # On success, unblock AI processing. Only flips when the job is
        # still in 'getting_ready' (idempotent — won't clobber a status
        # the user has already advanced past).
        if result.get("success"):
            _flip_status("pending")
        else:
            _flip_status(
                "failed",
                reason=f"TB matching error: {result.get('error') or result.get('reason') or 'unknown'}",
            )

        return result

    except Job.DoesNotExist:
        return {"success": False, "error": "job_not_found"}
    except Exception as exc:
        logger.exception("TB matching task failed")
        # Hard error → mark failed so UI can surface the issue
        _flip_status("failed", reason=f"TB matching crashed: {exc}")
        return {"success": False, "error": str(exc)}


def _apply_segment_filter(segments_data: list, job) -> list:
    """
    Apply the job's row-range / percentage / word-count filter to a list of
    segment dicts so TB matching only processes what AI will process.

    Mirrors ``JobStartService._prepare_row_range`` priority order:
      1. Row range (initial_row_number / final_row_number)
      2. Percentage (1-100)
      3. Word count (number_of_words)
    Returns the input unchanged when no filter is set, all_segment is True,
    or filter values are out of range.
    """
    if not segments_data:
        return segments_data

    # When all_segment is explicitly True, no filtering applies.
    if getattr(job, "all_segment", False):
        return segments_data

    initial_row = getattr(job, "initial_row_number", 0) or 0
    final_row = getattr(job, "final_row_number", 0) or 0
    percentage = getattr(job, "percentage", 0) or 0
    number_of_words = getattr(job, "number_of_words", 0) or 0

    n = len(segments_data)

    # Priority 1: Row range
    if initial_row > 0 or final_row > 0:
        if initial_row > 0 and final_row > 0 and final_row < initial_row:
            logger.warning(
                "TB filter: invalid row range %s-%s, skipping filter", initial_row, final_row
            )
            return segments_data
        start_idx = max(0, (initial_row - 1) if initial_row > 0 else 0)
        end_idx = final_row if final_row > 0 else n
        end_idx = min(end_idx, n)
        return segments_data[start_idx:end_idx]

    # Priority 2: Percentage
    if percentage > 0:
        if percentage > 100:
            percentage = 100
        cutoff = max(1, int(round(n * percentage / 100)))
        return segments_data[:cutoff]

    # Priority 3: Word count
    if number_of_words > 0:
        source_column = getattr(job, "source_column", None)
        if not source_column:
            return segments_data
        cumulative = 0
        cutoff = n
        for idx, seg in enumerate(segments_data):
            text = seg.get(source_column, "")
            cumulative += len(str(text).split()) if text else 0
            if cumulative >= number_of_words:
                cutoff = idx + 1
                break
        return segments_data[:cutoff]

    return segments_data
