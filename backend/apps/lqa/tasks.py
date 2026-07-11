"""
LQA Celery Tasks
Background tasks for LQA processing
"""

import logging
import re
import threading
import time

from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.db import close_old_connections, connections

from apps.jobs.models import Job
from apps.lqa.services.file_processing_service import FileProcessingService

logger = logging.getLogger(__name__)

User = get_user_model()


@shared_task
def send_job_assignment_email(job_id: int, role: str, assignee_id: int):
    """Send an assignment email with an accept link to the assigned user.

    Args:
        job_id: The job identifier
        role: One of reviewer_1, translator, reviewer_2, arbitrator
        assignee_id: The user id of the assignee
    """
    from apps.common.email_utils import send_branded_email

    try:
        job = Job.objects.filter(id=job_id, is_deleted=False).first()
        user = User.objects.filter(id=assignee_id).first()
        if not job or not user:
            logger.warning(
                f"send_job_assignment_email: job_id={job_id} or assignee_id={assignee_id} not found"
            )
            return

        vendor_url = settings.VENDOR_FRONTEND_URL.rstrip("/")
        accept_link = f"{vendor_url}/vendor/dashboard"
        set_password_link = f"{vendor_url}/vendor/setup-password"

        role_display = {
            "reviewer_1": "First Reviewer",
            "translator": "Translator",
            "reviewer_2": "Reviewer2",
            "arbitrator": "Arbitrator",
        }.get(role, role)

        user_name = getattr(user, "display_name", user.email)
        source_lang = getattr(job.source_language, "code", "")
        target_lang = getattr(job.target_language, "code", "")
        project_name = getattr(job.project, "project_name", "N/A")

        subject = f"Action Required: You have a new {role_display} assignment in MosAIQ LQA Editor"

        context = {
            "user_name": user_name,
            "intro_text": "You have been assigned a new task in MosAIQ LQA. Below are the details of your assignment.",
            "info_title": "Job Summary",
            "info_rows": [
                ("Role", role_display),
                ("Job Name", job.name),
                ("Project", project_name),
                ("Languages", f"{source_lang} \u2192 {target_lang}"),
            ],
            "cta_url": accept_link,
            "cta_text": "Open Assignment",
            "cta_subtext": "Click the button above to review and accept your assignment.",
            "note_text": "If you have not logged in to MosAIQ LQA before, you will be prompted to set up your password using this link.",
            "note_link_url": set_password_link,
            "note_link_text": "Set up your password",
        }

        logger.info(
            f"Sending assignment email to {user.email} for job {job_id}, role={role}"
        )
        send_branded_email(
            subject=subject,
            context=context,
            recipient_list=[user.email],
            fail_silently=True,
        )
        logger.info(
            f"Assignment email dispatched for {user.email}, job={job_id}, role={role}"
        )
    except Exception as e:
        logger.error(
            f"send_job_assignment_email failed for job_id={job_id}, role={role}, "
            f"assignee_id={assignee_id}: {e}",
            exc_info=True,
        )


@shared_task(bind=True)
def extract_file_headers_task(self, file_upload_id: int):
    """Background task to extract headers from uploaded file"""
    try:
        # Import inside function to avoid circular imports
        from django.apps import apps

        FileUpload = apps.get_model("lqa", "FileUpload")

        # Get file upload record
        file_upload = FileUpload.objects.get(id=file_upload_id)
        logger.info(f"Starting header extraction for file {file_upload.file_name}")

        # Update task ID
        file_upload.processing_task_id = self.request.id
        file_upload.save()

        # Get file path from storage
        storage_path = file_upload.file_source.name
        file_path = default_storage.path(storage_path)

        # Process file to extract headers (use the dedicated headers function)
        headers_data = FileProcessingService.extract_headers_only(
            file_path, file_upload.file_name
        )

        # Update file upload record with extracted headers
        file_upload.headers = headers_data
        file_upload.processing_task_id = self.request.id
        file_upload.save()

        logger.info(f"Completed header extraction for file {file_upload.file_name}")
        return {
            "success": True,
            "file_upload_id": file_upload_id,
            "headers": headers_data,
        }

    except Exception as e:
        logger.error(f"Error extracting headers for file upload {file_upload_id}: {e}")

        # Update file upload record with error
        try:
            from django.apps import apps

            FileUpload = apps.get_model("lqa", "FileUpload")
            file_upload = FileUpload.objects.get(id=file_upload_id)
            file_upload.headers = {"error": str(e)}
            file_upload.processing_task_id = self.request.id
            file_upload.save()
        except Exception as update_error:
            logger.error(f"Failed to update error status: {update_error}")

        return {"success": False, "file_upload_id": file_upload_id, "error": str(e)}


@shared_task(bind=True, queue="ai")
def ai_processing_task(self, job_id: int, resume: bool = False):
    """
    Background task for AI processing with progress tracking.

    context_data is NOT passed as a task argument — it is loaded directly
    from Redis (key: lqa:job:{job_id}:context, saved by queue_service before
    dispatch). This avoids serialising potentially 100+ MB of segments through
    the Celery broker on every start and resume.

    Args:
        job_id:  Job ID to process
        resume:  If True, load Redis checkpoint and skip already-done segments
    """
    import asyncio
    import traceback

    from celery.exceptions import SoftTimeLimitExceeded
    from django.core.cache import cache

    from apps.jobs.models import Job
    from apps.jobs.services.job_processing_logger import JobProcessingLogger
    from apps.lqa.services.ai_processing_service import AIProcessingService
    from apps.lqa.services.queue_service import QueueService
    from apps.lqa.utils.db_utils import _is_db_connection_error

    jpl = JobProcessingLogger(job_id=job_id)
    action = "Resuming" if resume else "Starting"
    logger.info(f"{action} AI processing task for job {job_id}")

    try:
        close_old_connections()

        context_data = cache.get(f"lqa:job:{job_id}:context")
        if not context_data:
            context_data = cache.get(f"ai_preloaded_{job_id}")
        if not context_data:
            error_msg = (
                f"No context data found in Redis for job {job_id}. "
                "The cache may have expired. Please re-queue the job."
            )
            jpl.log_job_failed(error=error_msg)
            raise RuntimeError(error_msg)

        job = Job.objects.get(id=job_id, is_deleted=False)
        job.ai_processing_task_id = self.request.id
        job.ai_processing_status = "in-progress"
        job.save()
        close_old_connections()

        # Tell MQM Audible the job started AI processing. No-ops unless
        # the integration is enabled AND the parent project is mqm_books.
        # Wrapped because partner outages must never block the local job.
        try:
            from apps.mqm_audible_apis.tasks import notify_job_status_updated
            # countdown lets notify_job_created (fired from JobCreateAPIView)
            # land on the partner first; otherwise the PATCH races ahead and
            # 404s because the partner hasn't committed the job-create yet.
            notify_job_status_updated.apply_async(
                args=(job_id, "in-progress"),
                kwargs={"current_stage": "ai_processing"},
                countdown=5,
            )
        except Exception:  # noqa: BLE001
            logger.exception(
                "mqm_audible enqueue failed for job=%s (started)", job_id,
            )

        total_segments = len(context_data.get("segments_data", []))
        jpl.log_job_started(total_segments=total_segments, resume=resume, extra={
            "task_id": self.request.id,
            "ai1_model": job.ai1_model_name,
            "ai2_model": job.ai2_model_name,
        })

        self.update_state(
            state="PROGRESS",
            meta={
                "percentage": 5,
                "current_step": "Starting AI processing" if not resume else "Resuming from checkpoint",
                "segments": {"total": 0, "processed": 0, "remaining": 0, "successful": 0, "failed": 0},
            },
        )

        logger.info(f"Job {job_id}: context keys={list(context_data.keys())}, resume={resume}")

        max_retries = 3
        retry_delay = 2
        result = None
        current_resume = resume

        # State held across callback invocations:
        #   - `_last_persisted_step` deduplicates the DB write (skips
        #     the .update() when the step string hasn't changed since
        #     the last write, which is most of the time mid-batch).
        _persist_state = {"last_phase_key": None}

        def _phase_key(step: str) -> str:
            """Collapse a volatile step string to a stable phase key.

            The per-segment callbacks emit strings like
            ``"Agent-1 processing 837/1322 segments"`` — the counter
            changes every tick, so deduping on the raw string is useless
            and we'd spawn a DB-writing daemon thread per segment (the
            connection-exhaustion bug on 1000+ segment jobs). Stripping
            the digits collapses every Agent-1 tick to one key and every
            Agent-2 tick to another, so we persist ~2 writes per job
            instead of ~2× the segment count. The M-Editor status
            translator only substring-matches ``"agent-2"`` to tell the
            phase apart, so a counter-free string is all it needs.
            """
            return re.sub(r"\d+", "", step)

        # `Job.current_step` is CharField(max_length=200) — widened in
        # migration 0018_widen_job_current_step. Defensive truncation
        # here so that an even-longer future phase string can't trigger
        # `psycopg2.errors.StringDataRightTruncation` again. We always
        # preserve the "Agent-2" / "Agent 2" marker when present so the
        # M-Editor status translator's substring match keeps working.
        _CURRENT_STEP_MAX_LEN = 200

        def _fit_step_for_column(s: str) -> str:
            if len(s) <= _CURRENT_STEP_MAX_LEN:
                return s
            s_lower = s.lower()
            marker = "agent-2" if "agent-2" in s_lower else ("agent 2" if "agent 2" in s_lower else None)
            if marker is None:
                return s[:_CURRENT_STEP_MAX_LEN]
            # Pin the marker into the truncated string so the translator
            # can still detect Agent-2 phase even on monster strings.
            tail = f"...{marker}"
            head_budget = _CURRENT_STEP_MAX_LEN - len(tail)
            return s[:head_budget] + tail

        def _persist_current_step_in_thread(step: str) -> None:
            """Run the .update() OUTSIDE the asyncio event loop.

            The callback is invoked from inside ``asyncio.run(...)``
            (see _process_job_async_with_context_and_progress). Django's
            ORM detects a running event loop and raises
            ``SynchronousOnlyOperation`` for any sync DB call —
            exactly what Django's error message recommends fixing
            with "use a thread or sync_to_async". A daemon thread has
            no event loop of its own, so the sync ORM works there.
            ``daemon=True`` so worker shutdown isn't blocked on the
            tail of ticks.
            """
            try:
                Job.objects.filter(id=job_id).update(
                    current_step=_fit_step_for_column(step)
                )
            except Exception:  # noqa: BLE001
                # DB hiccup during a status tick must never fail the
                # AI run. Celery state in Redis is the source of truth
                # for retry/resume; current_step is informational.
                logger.warning(
                    "Failed to persist current_step for job %s; M-Editor "
                    "status API may stick on the previous phase for "
                    "this tick", job_id, exc_info=True,
                )
            finally:
                # CRITICAL: this runs in a manually-spawned daemon thread,
                # which Django's task_prerun/task_postrun connection-cleanup
                # signals never touch. With CONN_MAX_AGE=0 the thread-local
                # connection opened by the .update() above would otherwise
                # leak until GC — and on 1000+ segment jobs these threads
                # spawn fast enough to exhaust Postgres max_connections
                # ("FATAL: sorry, too many clients already"). Close it here.
                connections.close_all()

        def _progress_callback(progress_data):
            """Mirror progress data to Celery task state AND persist the
            human-readable step string to ``Job.current_step``.

            Why the DB persistence: ``Job.current_step`` is the only
            signal ``apps/mqm_editor/views._translate_status_to_meditor``
            uses to tell whether the AI pipeline is in Agent-1 vs
            Agent-2 phase (substring match for ``"agent-2"``). The
            pipeline writes the phase string via this callback, but
            historically the callback only stored it in Celery task
            meta (Redis) — never the DB — so the M-Editor status API
            stayed stuck on ``ai_1_processing`` for the entire run.
            Persisting it here closes that loop.

            ``.update()`` (not ``.save()``) is used to skip pre/post-
            save signals: this callback fires ~100× per job and we
            don't want signal storms. ``Job.current_step`` has no
            other business-logic consumers (audit at review time:
            only the wizard state machine writes it; read sites just
            relay/display) so overwriting it with the live AI phase
            is safe.

            The actual DB call is dispatched to a daemon thread to
            escape the asyncio event-loop context — see
            ``_persist_current_step_in_thread`` above for why.
            """
            self.update_state(state="PROGRESS", meta=progress_data)
            step = progress_data.get("current_step")
            if not step:
                return
            # Dedup on the PHASE, not the raw string: the per-segment
            # callbacks bump a counter inside `step` every tick, which
            # would otherwise spawn one DB-writing daemon thread per
            # segment and exhaust Postgres connections on big jobs.
            phase_key = _phase_key(step)
            if phase_key == _persist_state["last_phase_key"]:
                return
            _persist_state["last_phase_key"] = phase_key
            threading.Thread(
                target=_persist_current_step_in_thread,
                args=(step,),
                daemon=True,
            ).start()

        for attempt in range(max_retries):
            try:
                connections.close_all()
                close_old_connections()

                result = asyncio.run(
                    AIProcessingService._process_job_async_with_context_and_progress(
                        job_id,
                        context_data,
                        progress_callback=_progress_callback,
                        resume=current_resume,
                    )
                )
                break

            except SoftTimeLimitExceeded:
                raise

            except Exception as processing_error:
                if _is_db_connection_error(processing_error) and attempt < max_retries - 1:
                    logger.warning(
                        "DB connection error (attempt %d/%d) for job %d, retrying in %ds: %s",
                        attempt + 1, max_retries, job_id, retry_delay, processing_error,
                    )
                    jpl.log_step(
                        "error_recovery", f"DB connection error (attempt {attempt + 1}/{max_retries}), retrying",
                        level="WARNING", details={"error": str(processing_error)},
                    )
                    connections.close_all()
                    close_old_connections()
                    time.sleep(retry_delay)
                    retry_delay *= 2
                    current_resume = True
                else:
                    raise

        connections.close_all()
        close_old_connections()

        result_status = (result or {}).get("status", "ok")

        if result_status == "cancelled":
            logger.info("Job %d cancelled by user. Starting next job.", job_id)
            jpl.log_job_cancelled()
            QueueService._process_next_job()
            return {"success": True, "job_id": job_id, "task_id": self.request.id, "status": "cancelled"}

        if result_status == "paused":
            logger.info("Job %d paused at checkpoint. Not starting next job.", job_id)
            jpl.log_job_paused(reason="user_stop_or_time_limit", extra={
                "percentage": result.get("pct", 50),
            })
            _sync_progress_to_db(job_id, cache)
            self.update_state(
                state="PROGRESS",
                meta={"percentage": result.get("pct", 50), "current_step": "Processing paused (user stop or time limit)", "segments": {}},
            )
            return {"success": True, "job_id": job_id, "task_id": self.request.id, "status": "paused"}

        if result_status == "model_failed":
            agent_num = result.get("agent", "")
            agent_str = f"agent{agent_num}" if agent_num else ""
            error_msg = result.get("error", "Unknown model failure")
            logger.info("Job %d: model failure — %s", job_id, error_msg)
            jpl.log_agent_failed(
                agent=agent_str, model=result.get("model", ""), error=error_msg,
            )
            _sync_progress_to_db(job_id, cache)
            self.update_state(
                state="MODEL_FAILED",
                meta={"agent": result.get("agent"), "model": result.get("model"), "error": result.get("error")},
            )
            return {"success": False, "job_id": job_id, "task_id": self.request.id, "status": "model_failed"}

        # Normal completion
        summary = {
            "total_segments": result.get("total_segments_processed", 0),
            "segments_with_errors": result.get("segments_with_errors", 0),
            "results_saved": result.get("results_saved_to_db", 0),
            "ai2_accepted": result.get("ai2_accepted", 0),
            "ai2_rejected": result.get("ai2_rejected", 0),
            "ai2_edited": result.get("ai2_edited", 0),
            "untranslated_skipped": result.get("untranslated_skipped", 0),
        }
        jpl.log_job_completed(summary=summary)
        _auto_generate_report(job_id)

        self.update_state(
            state="PROGRESS",
            meta={"percentage": 100, "current_step": "AI processing completed", "segments": {}},
        )

        # Translation Memory suppression — soft-flag AI errors whose segment's
        # (source, target) exact-matches a TM (source, edited_target) row.
        # MUST run before complete_job_processing/complete_ai_processing_stage:
        # the error-count drives the "skip all stages" decision and we want
        # suppressed errors to be excluded from that count.
        try:
            job_for_tm = Job.objects.get(id=job_id, is_deleted=False)
            from apps.translation_memory.services import TMSuppressionService
            tm_stats = TMSuppressionService.apply_to_job(job_for_tm)
            logger.info(
                "TM suppression for job %d: suppressed=%d rows_touched=%d",
                job_id,
                tm_stats.get("suppressed_count", 0),
                tm_stats.get("rows_touched", 0),
            )
        except Exception as tm_exc:
            # Non-fatal: TM is a quality-of-life filter, not load-bearing.
            logger.warning(
                "TM suppression failed for job %d (non-fatal): %s", job_id, tm_exc
            )

        QueueService.complete_job_processing(job_id, success=True)

        # Tell MQM Audible the job finished AI processing. Mirrors the
        # started notification; partner uses this to flip their UI state.
        try:
            from apps.mqm_audible_apis.tasks import notify_job_status_updated
            notify_job_status_updated.delay(
                job_id, "completed", current_stage="ai_completed",
            )
        except Exception:  # noqa: BLE001
            logger.exception(
                "mqm_audible enqueue failed for job=%s (completed)", job_id,
            )

        # Push the AI errors to MQM Audible. Runs AFTER TM suppression so
        # the partner only sees errors that survived the rescue pass
        # (build_job_errors_from_ai_results skips error_N_is_tm_suppressed).
        # We compute sections+issues here and ship them as task args so the
        # task body stays a pure HTTP call — keeps retry semantics clean.
        try:
            from apps.mqm_audible_apis.serializers import (
                build_job_errors_from_ai_results,
            )
            from apps.mqm_audible_apis.tasks import notify_job_errors_submitted

            job_for_errors = Job.objects.get(id=job_id, is_deleted=False)
            sections, quality_issues = build_job_errors_from_ai_results(
                job_for_errors,
            )
            notify_job_errors_submitted.delay(
                job_id,
                sections,
                quality_issues,
                target_word_count=int(
                    getattr(job_for_errors, "total_words_count", 0) or 0
                ),
            )
        except Exception:  # noqa: BLE001
            logger.exception(
                "mqm_audible enqueue failed for job=%s (errors_submitted)", job_id,
            )

        # Re-trigger TB matching now that AIProcessingResult rows exist.
        # The initial TB match (fired from the term_base_id signal during
        # wizard) frequently skips on containerised deployments because the
        # uploaded file isn't yet visible on the Celery worker's filesystem.
        # Running it here is reliable: segments are guaranteed to be in the
        # DB via AIProcessingResult (the task's own fallback source), so
        # matching will produce the TB hits the scorecard needs.
        try:
            job_post = Job.objects.get(id=job_id, is_deleted=False)
            if job_post.term_base_id:
                from apps.term_base.models import TermBaseMatch
                existing_matches = TermBaseMatch.objects.filter(
                    job_id=job_id, is_deleted=False
                ).count()
                if existing_matches == 0:
                    from apps.jobs.tasks import enqueue_term_base_matching
                    if enqueue_term_base_matching(job_id, rematch=True):
                        logger.info(
                            "Re-queued TB matching for job %d post-AI "
                            "(term_base_id=%d, existing matches=0)",
                            job_id, job_post.term_base_id,
                        )
        except Exception as tb_retrigger_err:
            # Non-fatal: AI processing already succeeded. Log and move on.
            logger.warning(
                "Post-AI TB match re-trigger failed for job %d: %s",
                job_id, tb_retrigger_err,
            )

        logger.info("AI processing task completed for job %d: %s", job_id, result)
        return {"success": True, "job_id": job_id, "task_id": self.request.id, "result": result}

    except SoftTimeLimitExceeded:
        logger.warning("Soft time limit exceeded for job %d — marking as paused", job_id)
        connections.close_all()
        close_old_connections()
        jpl.log_job_paused(reason="soft_time_limit_exceeded")
        try:
            job = Job.objects.get(id=job_id)
            job.ai_processing_status = "paused"
            job.save(update_fields=["ai_processing_status"])
            _sync_progress_to_db(job_id, cache)
        except Exception as upd_err:
            logger.error("Failed to mark job %d paused after soft limit: %s", job_id, upd_err)
        return {"success": True, "job_id": job_id, "task_id": self.request.id, "status": "paused"}

    except Job.DoesNotExist:
        logger.error(f"Job {job_id} not found for AI processing task")
        jpl.log_job_failed(error="Job not found in database")
        return {"success": False, "job_id": job_id, "task_id": self.request.id, "error": "Job not found"}

    except Exception as e:
        full_traceback = traceback.format_exc()
        logger.error("Error in AI processing task for job %d: %s\n%s", job_id, e, full_traceback)
        error_message = f"{e}\n\nTraceback:\n{full_traceback}"
        short_error = str(e)[:500]

        connections.close_all()
        close_old_connections()

        jpl.log_job_failed(error=short_error, extra={"traceback": full_traceback[:2000]})
        _sync_progress_to_db(job_id, cache)

        QueueService.complete_job_processing(job_id, success=False, error_message=error_message)

        try:
            job = Job.objects.get(id=job_id)
            job.status = "ai_failed"
            job.ai_processing_status = "failed"
            job.ai_failure_reason = short_error
            job.save(update_fields=["status", "ai_processing_status", "ai_failure_reason"])
        except Exception as update_error:
            logger.error("Failed to update job %d status: %s", job_id, update_error)

        # Tell MQM Audible the job failed. Pass the short error so the
        # partner can surface it in their UI. Wrapped so a notify failure
        # never masks the original processing failure in logs.
        try:
            from apps.mqm_audible_apis.tasks import notify_job_status_updated
            notify_job_status_updated.delay(
                job_id, "failed",
                current_stage="ai_failed",
                failure_reason=short_error,
            )
        except Exception:  # noqa: BLE001
            logger.exception(
                "mqm_audible enqueue failed for job=%s (failed)", job_id,
            )

        _auto_generate_report(job_id)
        raise


def _sync_progress_to_db(job_id: int, cache):
    """Persist Redis checkpoint data to the AIProcessingQueue DB row."""
    try:
        from apps.lqa.models import AIProcessingQueue
        a1_done = cache.get(f"lqa:job:{job_id}:a1_done") or []
        a2_done = cache.get(f"lqa:job:{job_id}:a2_done") or []
        qe = AIProcessingQueue.objects.filter(job_id=job_id).order_by("-id").first()
        if qe:
            qe.a1_checkpoint = len(a1_done)
            qe.a2_checkpoint = len(a2_done)
            qe.save(update_fields=["a1_checkpoint", "a2_checkpoint"])
            logger.info(
                "Synced progress to DB for job %d: a1=%d a2=%d",
                job_id, len(a1_done), len(a2_done),
            )
    except Exception as e:
        logger.error("Failed to sync progress to DB for job %d: %s", job_id, e)


def _auto_generate_report(job_id: int):
    """Generate log report in background — best effort, never fails the task."""
    try:
        from apps.jobs.services.job_processing_logger import JobProcessingLogger
        JobProcessingLogger.generate_report(job_id)
    except Exception as e:
        logger.error("Auto-report generation failed for job %d: %s", job_id, e)


@shared_task(bind=True)
def get_ai_processing_status_task(self, job_id: int):
    """
    Background task to get AI processing status

    Args:
        job_id: Job ID to check status for
    """
    try:
        from apps.lqa.services.ai_processing_service import AIProcessingService

        status_data = AIProcessingService.get_processing_status(job_id)

        return {
            "success": True,
            "job_id": job_id,
            "task_id": self.request.id,
            "status_data": status_data,
        }

    except Exception as e:
        logger.error(f"Error getting AI processing status for job {job_id}: {str(e)}")
        return {
            "success": False,
            "job_id": job_id,
            "task_id": self.request.id,
            "error": str(e),
        }


@shared_task
def cleanup_archived_file_uploads(retention_days: int = 30) -> int:
    """Reclaim disk for FileUpload rows archived more than *retention_days* ago.

    The row stays in the DB so lineage queries (merged_into chain) keep working;
    only ``file_source`` bytes on disk are deleted and the FK is nulled.

    Schedule via Django admin -> Periodic Tasks (django_celery_beat); a daily
    run is fine since the user-facing flow doesn't depend on prompt cleanup.

    Returns the number of rows whose bytes were reclaimed (for logging).
    """
    from datetime import timedelta

    from django.utils import timezone

    from apps.lqa.models import FileUpload

    cutoff = timezone.now() - timedelta(days=retention_days)
    qs = (
        FileUpload.objects
        .filter(archived_at__lt=cutoff)
        .exclude(file_source="")
        .exclude(file_source__isnull=True)
    )

    deleted = 0
    for fu in qs.iterator(chunk_size=200):
        try:
            file_name = fu.file_source.name if fu.file_source else None
            if file_name and default_storage.exists(file_name):
                default_storage.delete(file_name)
            fu.file_source = None
            fu.save(update_fields=["file_source"])
            deleted += 1
        except Exception:
            logger.exception(
                "cleanup_archived_file_uploads: failed for FileUpload id=%s", fu.id
            )

    logger.info(
        "cleanup_archived_file_uploads: reclaimed %d files (retention=%d days)",
        deleted,
        retention_days,
    )
    return deleted
