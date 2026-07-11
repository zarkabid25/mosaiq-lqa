import json
import logging
from typing import Optional, Dict, Any
from django.core.cache import cache
from django.db import close_old_connections, connections
from django.utils import timezone
from apps.lqa.models import AIProcessingQueue
from apps.jobs.models import Job
from celery import chain
from apps.lqa.tasks import ai_processing_task
from apps.jobs.tasks import run_term_base_matching

logger = logging.getLogger(__name__)

# Redis cache key prefix for preloaded AI processing data
_AI_CACHE_PREFIX = "ai_preloaded_"
_AI_CACHE_TIMEOUT = 3600  # 1 hour — more than enough for queue processing

# Separate long-lived cache for TB matching segments (survives after AI processing clears the AI cache)
TB_SEGMENTS_CACHE_PREFIX = "tb_segments_"
TB_SEGMENTS_CACHE_TIMEOUT = 86400  # 24 hours


class QueueService:
    """
    Service for managing the AI processing queue
    """

    @classmethod
    def add_jobs_to_queue(cls, jobs_data: list) -> Dict[str, Any]:
        """
        Add multiple jobs to the AI processing queue with optional custom order

        Args:
            jobs_data: List of dicts with 'job_id' and optional 'order'
                      Example: [{'job_id': 123, 'order': 1}, {'job_id': 124}]

        Returns:
            dict: Result with success status and queue info
        """
        try:
            added_jobs = []
            failed_jobs = []

            for job_data in jobs_data:
                job_id = job_data.get("job_id")
                custom_order = job_data.get("order")

                if not job_id:
                    failed_jobs.append({"job_id": None, "error": "job_id is required"})
                    continue

                try:
                    # Get the job
                    job = Job.objects.get(id=job_id, is_deleted=False)

                    # Validation 1: Check AI processing status
                    #
                    # "getting_ready" is allowed because it now represents
                    # "TB matching is still running but is guaranteed to
                    # finish before AI starts" (see ``run_term_base_matching``
                    # which flips status → "pending" on completion). When
                    # the user starts a job in this state, ``_process_next_job``
                    # dispatches a Celery ``chain(tb, ai)`` so AI begins the
                    # instant TB matching writes its rows.
                    allowed_ai_statuses = [
                        "pending", "failed", "queued", "getting_ready", None,
                    ]
                    if job.ai_processing_status not in allowed_ai_statuses:
                        failed_jobs.append(
                            {
                                "job_id": job_id,
                                "error": f"Job cannot be queued. AI processing status: {job.ai_processing_status}. Must be one of: {allowed_ai_statuses}",
                            }
                        )
                        continue

                    # Validation 2: Check AI models are assigned
                    if not job.ai1_model_name or not job.ai2_model_name:
                        missing = []
                        if not job.ai1_model_name:
                            missing.append("AI1 model")
                        if not job.ai2_model_name:
                            missing.append("AI2 model")

                        failed_jobs.append(
                            {
                                "job_id": job_id,
                                "error": f'Missing required AI models: {", ".join(missing)}',
                            }
                        )
                        continue

                    # Validation 3: Check file upload exists
                    has_file = (
                        job.file_upload is not None
                        or job.lqa_translation_uploads.exists()
                    )
                    if not has_file:
                        failed_jobs.append(
                            {
                                "job_id": job_id,
                                "error": "No file upload found for this job",
                            }
                        )
                        continue

                    # Validation 3b: Verify file actually exists on disk
                    from django.core.files.storage import default_storage
                    from pathlib import Path as _Path

                    if job.file_upload and job.file_upload.file_source:
                        _disk_path = default_storage.path(
                            job.file_upload.file_source.name
                        )
                        _file_on_disk = _Path(_disk_path).exists()
                        logger.info(
                            f"Queue add: job {job_id} file_source={job.file_upload.file_source.name} "
                            f"disk_path={_disk_path} exists_on_disk={_file_on_disk}"
                        )
                        if not _file_on_disk:
                            failed_jobs.append(
                                {
                                    "job_id": job_id,
                                    "error": f"File not found on disk: {_disk_path}",
                                }
                            )
                            continue

                    # Validation 4: Check source and target columns configured
                    if not job.source_column or not job.target_column:
                        failed_jobs.append(
                            {
                                "job_id": job_id,
                                "error": "Source and target columns must be configured",
                            }
                        )
                        continue

                    # Check if job is already in queue
                    existing_entry = AIProcessingQueue.objects.filter(
                        job=job, status__in=["pending", "processing"]
                    ).first()

                    if existing_entry:
                        added_jobs.append(
                            {
                                "job_id": job_id,
                                "queue_entry_id": existing_entry.id,
                                "status": existing_entry.status,
                                "order": existing_entry.position,
                                "message": "Already in queue",
                            }
                        )
                        continue

                    # Calculate and update word count from source column before adding to queue
                    from apps.jobs.services.job_service import JobService

                    word_count = JobService.calculate_word_count_from_source_column(job)
                    if word_count is not None:
                        job.total_words_count = word_count
                        job.save(update_fields=["total_words_count"])
                        logger.info(
                            f"Updated word count for job {job.id}: {word_count} words from source column '{job.source_column}'"
                        )
                    else:
                        logger.warning(
                            f"Could not calculate word count for job {job.id}. Proceeding with queue addition."
                        )

                    # Add job to queue with custom order if provided
                    if custom_order:
                        queue_entry = AIProcessingQueue.add_job_to_queue_with_order(
                            job, custom_order
                        )
                    else:
                        queue_entry = AIProcessingQueue.add_job_to_queue(job)

                    try:
                        from apps.jobs.services.job_processing_logger import JobProcessingLogger
                        jpl = JobProcessingLogger(job_id=job_id)
                        jpl.log_job_queued(position=queue_entry.position, extra={
                            "ai1_model": job.ai1_model_name,
                            "ai2_model": job.ai2_model_name,
                        })
                    except Exception:
                        pass

                    added_jobs.append(
                        {
                            "job_id": job_id,
                            "queue_entry_id": queue_entry.id,
                            "status": queue_entry.status,
                            "order": queue_entry.position,
                            "message": "Added successfully",
                        }
                    )

                except Job.DoesNotExist:
                    failed_jobs.append(
                        {"job_id": job_id, "error": f"Job with ID {job_id} not found"}
                    )
                except Exception as e:
                    failed_jobs.append({"job_id": job_id, "error": str(e)})

            # Recalculate all positions to ensure sequential ordering
            if added_jobs:
                from apps.lqa.services.queue_priority_service import (
                    QueuePriorityService,
                )

                QueuePriorityService._recalculate_queue_positions()

            # ── Preload file data for ALL added jobs while files still exist ──
            # Production ephemeral storage may clean up /app/media during
            # processing of the first job, so we cache segments data in Redis
            # BEFORE any task starts.
            if added_jobs:
                from apps.jobs.services.job_start_service import JobStartService

                for aj in added_jobs:
                    jid = aj["job_id"]
                    try:
                        _job = Job.objects.select_related(
                            "file_upload", "source_language", "target_language",
                            "style_guide",
                        ).get(id=jid, is_deleted=False)
                        ai_data = JobStartService.prepare_ai_processing_context(
                            _job, None, 0
                        )
                        if ai_data.get("segments_data"):
                            cache_key = f"{_AI_CACHE_PREFIX}{jid}"
                            cache.set(cache_key, ai_data, _AI_CACHE_TIMEOUT)
                            # Also store a long-lived copy for TB matching
                            # (AI cache is deleted after processing; files may be gone by then)
                            cache.set(
                                f"{TB_SEGMENTS_CACHE_PREFIX}{jid}",
                                ai_data["segments_data"],
                                TB_SEGMENTS_CACHE_TIMEOUT,
                            )
                            logger.info(
                                f"Preloaded {len(ai_data['segments_data'])} segments "
                                f"for job {jid} into Redis cache"
                            )
                        else:
                            logger.warning(
                                f"Could not preload segments for job {jid} — "
                                f"empty segments_data"
                            )
                    except Exception as e:
                        logger.warning(
                            f"Failed to preload data for job {jid}: {e}"
                        )

            # Check if we should start processing immediately
            if cls._should_start_processing():
                cls._process_next_job()

            return {
                "success": len(failed_jobs) == 0,
                "message": f"Added {len(added_jobs)} job(s) to queue",
                "added_jobs": added_jobs,
                "failed_jobs": failed_jobs,
                "total_added": len(added_jobs),
                "total_failed": len(failed_jobs),
            }

        except Exception as e:
            logger.error(f"Error adding jobs to queue: {str(e)}")
            return {"success": False, "error": f"Failed to add jobs to queue: {str(e)}"}

    @classmethod
    def _should_start_processing(cls) -> bool:
        """
        Check if we should start processing the next job

        Returns:
            bool: True if no job is currently processing
        """
        processing_count = AIProcessingQueue.objects.filter(status="processing").count()

        return processing_count == 0

    @classmethod
    def _process_next_job(cls) -> Optional[Dict[str, Any]]:
        """
        Start processing the next job in the queue

        Returns:
            dict or None: Result of starting the next job
        """
        try:
            # Get the next job to process
            next_queue_entry = AIProcessingQueue.get_next_job()

            if not next_queue_entry:
                logger.info("No jobs in queue to process")
                return None

            job_id = next_queue_entry.job_id

            # ── Try Redis cache first (preloaded at queue-add time) ──
            cache_key = f"{_AI_CACHE_PREFIX}{job_id}"
            ai_data = cache.get(cache_key)

            if ai_data and ai_data.get("segments_data"):
                logger.info(
                    f"_process_next_job: job {job_id} — loaded "
                    f"{len(ai_data['segments_data'])} segments from Redis cache"
                )
                # Remove from cache now that we've consumed it
                cache.delete(cache_key)
            else:
                # ── Fallback: read from disk (works when files still exist) ──
                logger.info(
                    f"_process_next_job: job {job_id} — no cache hit, "
                    f"reading from disk"
                )
                # Refresh job from DB
                job = Job.objects.select_related("file_upload").get(id=job_id)

                # Log file existence BEFORE loading
                if job.file_upload and job.file_upload.file_source:
                    from django.core.files.storage import default_storage
                    from pathlib import Path as _Path

                    _disk_path = default_storage.path(
                        job.file_upload.file_source.name
                    )
                    _exists = _Path(_disk_path).exists()
                    logger.info(
                        f"_process_next_job: job {job.id} file={_disk_path} "
                        f"exists={_exists}"
                    )

                from apps.jobs.services.job_start_service import JobStartService

                ai_data = JobStartService.prepare_ai_processing_context(
                    job, None, 0
                )

            # Validate that context has segments
            if not ai_data.get("segments_data"):
                job = Job.objects.get(id=job_id)
                error_msg = (
                    f"Cannot start AI processing for job {job_id}: "
                    f"no segments loaded (file may be missing from disk)"
                )
                logger.error(error_msg)
                AIProcessingQueue.complete_processing(
                    next_queue_entry, success=False, error_message=error_msg
                )
                job.status = "ai_failed"
                job.ai_processing_status = "failed"
                job.save()
                # Try the next job in queue instead of stopping
                return cls._process_next_job()

            # Persist context to the long-lived Redis key BEFORE dispatch.
            # The task loads from this key — context_data is NOT passed in the
            # Celery message, avoiding serialising 100+ MB through the broker.
            cache.set(f"lqa:job:{job_id}:context", ai_data, timeout=86400)  # 24h TTL
            logger.info(f"Saved context_data to Redis for job {job_id} before dispatch")

            # Close stale connections before dispatching
            connections.close_all()
            close_old_connections()

            # ── Dispatch ─────────────────────────────────────────────────────
            # If the job is still in "getting_ready" (TB matching not yet
            # finished), chain TB → AI so AI starts the instant TB writes
            # its rows. This makes the TB → AI ordering structurally
            # guaranteed (no race) and removes the user-visible
            # "No matches found" gap on large files.
            #
            # Otherwise dispatch AI directly as before. We re-fetch the job
            # row here because the validation read in ``add_jobs_to_queue``
            # may have happened seconds ago and the TB task could have
            # completed in the meantime — using the fresh value prevents
            # an unnecessary chained re-run of an already-completed TB
            # matching task (which would be a no-op anyway thanks to the
            # `existing_matches_count` short-circuit, but it costs a
            # worker slot).
            try:
                fresh_status = (
                    Job.objects.filter(id=job_id)
                    .values_list("ai_processing_status", flat=True)
                    .first()
                )
            except Exception:
                fresh_status = None

            tb_id_for_chain = (
                Job.objects.filter(id=job_id)
                .values_list("term_base_id", flat=True)
                .first()
            )

            if fresh_status == "getting_ready" and tb_id_for_chain:
                logger.info(
                    f"Dispatching job {job_id} via chain(TB → AI) — "
                    f"TB matching not yet complete"
                )
                # ``immutable=True`` (.si) so each task gets only its own
                # args; the TB result is not piped into the AI task.
                async_result = chain(
                    run_term_base_matching.si(job_id),
                    ai_processing_task.si(job_id),
                ).apply_async(
                    queue="ai",
                    priority=9,
                )
                # ``async_result`` is the AsyncResult of the LAST task in
                # the chain (the AI task). We track that one in the queue
                # entry so cancellation/revocation hits the AI run.
                task_id = async_result.id
            else:
                # Standard fast-path: TB already done (or no TB) → AI only
                task = ai_processing_task.apply_async(
                    args=[job_id],
                    queue="ai",
                    priority=9,
                )
                task_id = task.id

            # Update queue entry with task ID (AI task id in both branches)
            AIProcessingQueue.start_processing(next_queue_entry, task_id)

            logger.info(f"Started processing job {job_id} from queue")

            return {
                "success": True,
                "job_id": job_id,
                "task_id": task_id,
                "queue_entry_id": next_queue_entry.id,
            }

        except Exception as e:
            logger.error(f"Error processing next job from queue: {str(e)}")
            return {"success": False, "error": f"Failed to start next job: {str(e)}"}

    @classmethod
    def complete_job_processing(
        cls, job_id: int, success: bool = True, error_message: str = None
    ) -> Dict[str, Any]:
        """
        Mark a job as completed and start the next one

        Args:
            job_id: ID of the completed job
            success: Whether processing was successful
            error_message: Error message if failed

        Returns:
            dict: Result of completing the job and starting the next one
        """
        try:
            # Find the queue entry
            queue_entry = AIProcessingQueue.objects.filter(
                job_id=job_id, status="processing"
            ).first()

            if not queue_entry:
                logger.warning(f"No processing queue entry found for job {job_id}")
                return {
                    "success": False,
                    "error": f"No processing queue entry found for job {job_id}",
                }

            # Mark as completed
            AIProcessingQueue.complete_processing(queue_entry, success, error_message)

            # Clean up any leftover cache for this job
            cache.delete(f"{_AI_CACHE_PREFIX}{job_id}")

            logger.info(f"Completed processing job {job_id}, success: {success}")

            # Close all DB connections before starting the next job.
            # In the solo pool the same process handles every task, so stale
            # connections from job 1 (especially those created inside
            # asyncio.run → sync_to_async threads) leak into job 2 and cause
            # "connection already closed" / InterfaceError failures.
            connections.close_all()
            close_old_connections()

            # Start the next job if available
            next_result = cls._process_next_job()

            return {
                "success": True,
                "completed_job_id": job_id,
                "next_job_started": next_result is not None,
                "next_job_result": next_result,
            }

        except Exception as e:
            logger.error(f"Error completing job {job_id}: {str(e)}")
            return {"success": False, "error": f"Failed to complete job: {str(e)}"}

    @classmethod
    def get_available_orders(cls) -> Dict[str, Any]:
        """
        Get available order positions and queue information
        Helps users understand what order numbers they can use

        Returns:
            dict: Available orders and queue info
        """
        try:
            # Get all pending jobs ordered by position
            pending_jobs = (
                AIProcessingQueue.objects.filter(status="pending")
                .order_by("position")
                .values("position", "job_id", "job__name")
            )

            # Get processing job
            processing_job = AIProcessingQueue.objects.filter(
                status="processing"
            ).first()

            # Calculate available orders
            used_orders = [job["position"] for job in pending_jobs]
            if processing_job:
                used_orders.insert(0, processing_job.position)

            # Get next available order
            next_available_order = max(used_orders) + 1 if used_orders else 1

            # Get all used orders (sorted)
            used_orders_sorted = sorted(set(used_orders))

            # Find gaps in order sequence
            gaps = []
            if used_orders_sorted:
                for i in range(1, max(used_orders_sorted)):
                    if i not in used_orders_sorted:
                        gaps.append(i)

            return {
                "success": True,
                "next_available_order": next_available_order,
                "used_orders": used_orders_sorted,
                "available_gaps": gaps,
                "total_jobs_in_queue": len(used_orders),
                "queue_info": {
                    "processing": (
                        {
                            "order": (
                                processing_job.position if processing_job else None
                            ),
                            "job_id": processing_job.job.id if processing_job else None,
                            "job_name": (
                                processing_job.job.name if processing_job else None
                            ),
                        }
                        if processing_job
                        else None
                    ),
                    "pending_orders": [
                        {
                            "order": job["position"],
                            "job_id": job["job_id"],
                            "job_name": job["job__name"],
                        }
                        for job in pending_jobs
                    ],
                },
                "suggestions": {
                    "add_to_end": f"Use order {next_available_order} to add to the end of queue",
                    "add_to_start": "Use order 1 to add to the start (will shift others)",
                    "fill_gaps": (
                        f"Available gaps: {gaps}"
                        if gaps
                        else "No gaps in queue sequence"
                    ),
                },
            }

        except Exception as e:
            logger.error(f"Error getting available orders: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to get available orders: {str(e)}",
            }

    @classmethod
    def get_queue_status(cls) -> Dict[str, Any]:
        """
        Get the current status of the queue

        Returns:
            dict: Queue status information
        """
        try:
            queue_status = AIProcessingQueue.get_queue_status()

            # Get pending jobs details
            pending_jobs = (
                AIProcessingQueue.objects.filter(status="pending")
                .order_by("priority", "position", "created_at")
                .select_related("job__project", "job__source_language", "job__target_language")
            )

            # Build pending jobs info using cached total_segments_count
            pending_jobs_info = []
            for entry in pending_jobs:
                # Use cached total_segments_count from queue entry (more efficient)
                # If not set, fall back to counting segments (for old entries)
                total_segments = entry.total_segments_count
                if total_segments == 0:
                    # Fallback for old queue entries without cached count
                    from apps.lqa.models import LQASegment

                    total_segments = LQASegment.objects.filter(job=entry.job).count()

                pending_jobs_info.append(
                    {
                        "job_id": entry.job.id,
                        "job_name": entry.job.name,
                        "project_name": (
                            entry.job.project.project_name
                            if entry.job.project
                            else None
                        ),
                        "language_pair": (
                            f"{entry.job.source_language.code} - {entry.job.target_language.code}"
                            if entry.job.source_language and entry.job.target_language
                            else None
                        ),
                        "priority": entry.priority,
                        "position": entry.position,
                        "created_at": entry.created_at,
                        "queue_entry_id": entry.id,
                        "total_segments": total_segments,
                        "agent1": {"model_name": entry.job.ai1_model_name},
                        "agent2": {"model_name": entry.job.ai2_model_name},
                    }
                )

            # Get paused / model_failed jobs
            from apps.jobs.models import Job
            paused_jobs_qs = (
                Job.objects.filter(
                    ai_processing_status__in=("paused", "model_failed"),
                    is_deleted=False,
                )
                .select_related("project", "source_language", "target_language")
                .order_by("-id")
            )
            paused_jobs_info = []
            for j in paused_jobs_qs:
                a1_done = len(cache.get(f"lqa:job:{j.id}:a1_done") or [])
                a2_done = len(cache.get(f"lqa:job:{j.id}:a2_done") or [])

                # Get total segments from queue entry (saved at processing start)
                queue_entry = AIProcessingQueue.objects.filter(
                    job_id=j.id
                ).order_by("-id").first()
                total_segments = queue_entry.total_segments_count if queue_entry else 0

                # Fall back to DB checkpoint if Redis expired
                if a1_done == 0 and a2_done == 0 and queue_entry:
                    a1_done = queue_entry.a1_checkpoint or 0
                    a2_done = queue_entry.a2_checkpoint or 0

                a2_total_count = queue_entry.a2_total if queue_entry else 0

                # completed_segments = Agent-1 checkpoint (what was actually processed)
                processed = a1_done
                pending = max(total_segments - processed, 0)
                percentage = round((processed / total_segments) * 100, 1) if total_segments > 0 else 0

                paused_jobs_info.append({
                    "job_id": j.id,
                    "job_name": j.name,
                    "project_name": j.project.project_name if j.project else None,
                    "language_pair": (
                        f"{j.source_language.code} - {j.target_language.code}"
                        if j.source_language and j.target_language
                        else None
                    ),
                    "position": queue_entry.position if queue_entry else None,
                    "total_segments": total_segments,
                    "completed_segments": processed,
                    "pending_segments": pending,
                    "percentage": percentage,
                    "eta_minutes": None,
                    "agent1": {
                        "completed": a1_done,
                        "total": total_segments,
                        "model_name": j.ai1_model_name,
                    },
                    "agent2": {
                        "completed": a2_done,
                        "total": a2_total_count,
                        "model_name": j.ai2_model_name,
                    },
                    "ai_processing_status": j.ai_processing_status,
                    "ai_failure_reason": getattr(j, "ai_failure_reason", None),
                    "ai_failure_model": getattr(j, "ai_failure_model", None),
                })

            # If the "current_processing" job is actually paused/model_failed,
            # it will already appear in paused_jobs — remove it from
            # current_processing to avoid the frontend showing it twice.
            cp = queue_status.get("current_processing")
            if cp and cp.get("ai_processing_status") in ("paused", "model_failed"):
                queue_status["current_processing"] = None
                # Adjust the counter so the frontend doesn't think a job is running
                queue_status["total_processing"] = max(
                    (queue_status.get("total_processing") or 1) - 1, 0
                )

            return {
                "success": True,
                "queue_status": queue_status,
                "pending_jobs": pending_jobs_info,
                "paused_jobs": paused_jobs_info,
            }

        except Exception as e:
            logger.error(f"Error getting queue status: {str(e)}")
            return {"success": False, "error": f"Failed to get queue status: {str(e)}"}

    @classmethod
    def cancel_job_from_queue(cls, job_id: int) -> Dict[str, Any]:
        """
        Cancel a job from the queue

        Args:
            job_id: ID of the job to cancel

        Returns:
            dict: Result of canceling the job
        """
        try:
            # Find the queue entry
            queue_entry = AIProcessingQueue.objects.filter(
                job_id=job_id, status__in=["pending", "processing"]
            ).first()

            if not queue_entry:
                # Handle paused/model_failed jobs that are no longer in the active queue
                from apps.jobs.models import Job
                try:
                    job = Job.objects.get(id=job_id, is_deleted=False)
                except Job.DoesNotExist:
                    return {"success": False, "error": f"Job {job_id} not found"}

                if job.ai_processing_status in ("paused", "model_failed"):
                    job.ai_processing_status = "cancelled"
                    job.status = "ready"
                    job.save(update_fields=["ai_processing_status", "status"])

                    # Clean up Redis keys
                    cache.delete(f"lqa:job:{job_id}:a1_done")
                    cache.delete(f"lqa:job:{job_id}:a2_done")
                    cache.delete(f"lqa:job:{job_id}:context")
                    cache.delete(f"lqa:job:{job_id}:stop")
                    cache.delete(f"lqa:job:{job_id}:cancel")

                    # Also cancel any stale queue entries
                    AIProcessingQueue.objects.filter(
                        job_id=job_id, status__in=["pending", "processing", "paused"]
                    ).update(status="cancelled", completed_at=timezone.now())

                    return {"success": True, "message": f"Paused job {job_id} cancelled"}

                return {"success": False, "error": f"Job {job_id} not found in queue"}

            was_processing = queue_entry.status == "processing"

            # If actively running: send Redis stop signal + revoke Celery task
            if was_processing:
                cache.set(f"lqa:job:{job_id}:stop", "1", timeout=3600)
                cache.set(f"lqa:job:{job_id}:cancel", "1", timeout=3600)
                if queue_entry.celery_task_id:
                    try:
                        from config.celery import app as celery_app
                        celery_app.control.revoke(queue_entry.celery_task_id)
                        logger.info("Revoked Celery task %s for job %d", queue_entry.celery_task_id, job_id)
                    except Exception as revoke_err:
                        logger.warning("Could not revoke Celery task %s: %s", queue_entry.celery_task_id, revoke_err)

            # Cancel the queue entry
            queue_entry.status = "cancelled"
            queue_entry.completed_at = timezone.now()
            queue_entry.save()

            # Update job status
            queue_entry.job.ai_processing_status = "cancelled"
            queue_entry.job.save(update_fields=["ai_processing_status"])

            # Clean up Redis keys
            cache.delete(f"lqa:job:{job_id}:a1_done")
            cache.delete(f"lqa:job:{job_id}:a2_done")
            cache.delete(f"lqa:job:{job_id}:context")

            # Start next queued job if this one was running
            if was_processing:
                cls._process_next_job()

            return {"success": True, "message": f"Job {job_id} cancelled from queue"}

        except Exception as e:
            logger.error(f"Error cancelling job {job_id} from queue: {str(e)}")
            return {"success": False, "error": f"Failed to cancel job: {str(e)}"}

    @classmethod
    def retry_failed_job(cls, job_id: int) -> Dict[str, Any]:
        """
        Retry a failed job

        Args:
            job_id: ID of the job to retry

        Returns:
            dict: Result of retrying the job
        """
        try:
            # Find the failed queue entry
            queue_entry = AIProcessingQueue.objects.filter(
                job_id=job_id, status="failed"
            ).first()

            if not queue_entry:
                return {
                    "success": False,
                    "error": f"No failed queue entry found for job {job_id}",
                }

            # Check retry limit
            if queue_entry.retry_count >= queue_entry.max_retries:
                return {
                    "success": False,
                    "error": f"Job {job_id} has exceeded maximum retry limit ({queue_entry.max_retries})",
                }

            # Reset for retry
            queue_entry.status = "pending"
            queue_entry.retry_count += 1
            queue_entry.error_message = None
            queue_entry.completed_at = None
            queue_entry.save()

            # Update job status
            queue_entry.job.ai_processing_status = "queued"
            queue_entry.job.save()

            # Try to start processing if no other job is running
            if cls._should_start_processing():
                cls._process_next_job()

            return {
                "success": True,
                "message": f"Job {job_id} queued for retry (attempt {queue_entry.retry_count})",
            }

        except Exception as e:
            logger.error(f"Error retrying job {job_id}: {str(e)}")
            return {"success": False, "error": f"Failed to retry job: {str(e)}"}

    @classmethod
    def start_pending_jobs(cls) -> Dict[str, Any]:
        """
        Start all pending jobs if no job is currently processing

        Returns:
            dict: Result of starting pending jobs
        """
        try:
            # Check if any job is currently processing
            if not cls._should_start_processing():
                return {
                    "success": False,
                    "message": "A job is already processing",
                    "started_jobs": 0,
                }

            started_jobs = 0
            results = []

            # Start jobs until we have one processing or no more pending jobs
            while cls._should_start_processing():
                result = cls._process_next_job()

                if result and result["success"]:
                    started_jobs += 1
                    results.append(result)
                    logger.info(f"Started job {result['job_id']} from queue")
                else:
                    # No more jobs to start or error occurred
                    break

            return {
                "success": True,
                "message": f"Started {started_jobs} job(s) from queue",
                "started_jobs": started_jobs,
                "results": results,
            }

        except Exception as e:
            logger.error(f"Error starting pending jobs: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to start pending jobs: {str(e)}",
                "started_jobs": 0,
            }
