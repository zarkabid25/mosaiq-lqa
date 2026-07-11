"""
Build the post-AI-processing dashboard payload for jobs whose project is
of type ``mqm_books``.

Powers ``GET /api/jobs/<id>/mqm-audible-dashboard/``. The view is a thin
shell: it does auth, fetches the Job, gates on ``project.project_type``,
then calls :py:meth:`MQMAudibleDashboardService.build` for the payload.

All logic — error counts that respect TM suppression, the AI-stage
QualityResult lookup, the two-step workflow-progress math, the partner
connection state — lives here so it can be exercised without HTTP.
"""

from __future__ import annotations

from typing import Optional

from django.conf import settings
from django.db.models import Q

from apps.jobs.models import Job
from apps.lqa.models import AIProcessingResult
from apps.quality.models import QualityResult


class MQMAudibleDashboardService:
    """Composes the dashboard payload from existing Job/AIProcessingResult/QualityResult data."""

    AI_STAGE_KEY = "ai_processing"

    # --------------------------------------------------------------------- #
    # Public entry point                                                    #
    # --------------------------------------------------------------------- #

    @classmethod
    def build(cls, job: Job) -> dict:
        total_errors = cls._count_active_errors(job)
        ai_quality = cls._ai_quality_result(job)
        progress_percent = cls._workflow_progress_percent(job)

        return {
            "job_id": job.id,
            "job_uuid": job.uuid,
            "job_name": job.name,
            "status": job.status,
            "header": cls._build_header(job),
            "workflow_summary": {
                "total_errors": total_errors,
                "quality_score": (
                    float(ai_quality.score_percent)
                    if ai_quality and ai_quality.score_percent is not None
                    else None
                ),
                "is_pass": ai_quality.is_pass if ai_quality else None,
                "workflow_progress_percent": progress_percent,
            },
            "workflow_steps": cls._build_workflow_steps(job, total_errors),
            "mqm_audible": cls._build_mqm_audible(job, total_errors),
        }

    # --------------------------------------------------------------------- #
    # Sub-builders                                                          #
    # --------------------------------------------------------------------- #

    @classmethod
    def _build_header(cls, job: Job) -> dict:
        words = cls._total_words(job)
        segments = cls._total_segments(job)
        return {
            "created_by": cls._created_by_display_name(job),
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "languages": {
                "source": getattr(job.source_language, "code", None),
                "target": getattr(job.target_language, "code", None),
            },
            "full_scope":     {"words": words, "segments": segments},
            "analysis_scope": {"words": words, "segments": segments},
            "processing_log": {
                "available": bool(job.processing_log_report),
                "url": f"/api/jobs/{job.id}/processing-report/",
            },
        }

    @classmethod
    def _build_workflow_steps(cls, job: Job, total_errors: int) -> list[dict]:
        ai_status = cls._normalize_stage_status(job.ai_processing_status)
        audible_status = (
            "in_progress" if job.last_audible_synced_at else "pending"
        )

        return [
            {
                "step": 1,
                "key": "ai_error_detection",
                "label": "AI Error Detection",
                "description": (
                    "AI scans the content to detect potential issues based on "
                    "quality guidelines."
                ),
                "status": ai_status,
                "issues_found": total_errors,
            },
            {
                "step": 2,
                "key": "mqm_audible_ai",
                "label": "MQM Audible AI",
                "description": (
                    "Review and score errors in MQM Audible AI. Changes will "
                    "be synced in real-time."
                ),
                "status": audible_status,
                "last_synced_at": (
                    job.last_audible_synced_at.isoformat()
                    if job.last_audible_synced_at
                    else None
                ),
            },
        ]

    @classmethod
    def _build_mqm_audible(cls, job: Job, total_errors: int) -> dict:
        integration_enabled = bool(
            getattr(settings, "MQM_AUDIBLE_INTEGRATION_ENABLED", False)
        )
        return {
            "connected": integration_enabled and job.last_audible_synced_at is not None,
            "last_synced_at": (
                job.last_audible_synced_at.isoformat()
                if job.last_audible_synced_at
                else None
            ),
            "total_issues": total_errors,
            # Partner FE URL is intentionally null in v1 — we don't store the
            # partner's frontend base anywhere yet. The FE composes the link
            # from its own config until we add MQM_AUDIBLE_FRONTEND_URL.
            "partner_url": None,
        }

    # --------------------------------------------------------------------- #
    # Shared computations                                                   #
    # --------------------------------------------------------------------- #

    @staticmethod
    def _count_active_errors(job: Job) -> int:
        """Total AI errors for the job, excluding TM-suppressed slots.

        Mirrors the filter used in ``complete_ai_processing_stage`` so the
        dashboard count agrees with the rest of the pipeline.
        """
        any_slot_active = Q()
        for n in (1, 2, 3):
            any_slot_active |= Q(
                **{
                    f"error_{n}_category__isnull": False,
                    f"error_{n}_is_tm_suppressed": False,
                }
            )

        results = (
            AIProcessingResult.objects.filter(job=job)
            .filter(any_slot_active)
            .only(
                "error_1_category", "error_1_is_tm_suppressed",
                "error_2_category", "error_2_is_tm_suppressed",
                "error_3_category", "error_3_is_tm_suppressed",
            )
        )

        count = 0
        for r in results:
            for n in (1, 2, 3):
                category = getattr(r, f"error_{n}_category")
                suppressed = getattr(r, f"error_{n}_is_tm_suppressed")
                if category and not suppressed:
                    count += 1
        return count

    @classmethod
    def _ai_quality_result(cls, job: Job) -> Optional[QualityResult]:
        """Return the AI-stage QualityResult, or None if not computed yet."""
        # Use the prefetched cache when available; fall back to a query
        # so this service is also callable without a select_related view.
        prefetched = getattr(job, "_prefetched_objects_cache", {}).get("quality_results")
        if prefetched is not None:
            return next(
                (qr for qr in prefetched if qr.stage == cls.AI_STAGE_KEY),
                None,
            )
        return QualityResult.objects.filter(job=job, stage=cls.AI_STAGE_KEY).first()

    @staticmethod
    def _workflow_progress_percent(job: Job) -> float:
        progress = 0.0
        if job.ai_processing_status == "completed":
            progress += 50.0
        if job.last_audible_synced_at is not None:
            progress += 50.0
        return progress

    @staticmethod
    def _normalize_stage_status(raw: Optional[str]) -> str:
        """Reduce the wide AI status enum to the three states the card renders."""
        if raw == "completed":
            return "completed"
        if raw in ("pending", None, ""):
            return "pending"
        return "in_progress"

    @staticmethod
    def _total_words(job: Job) -> Optional[int]:
        return getattr(job, "total_words_count", None)

    @staticmethod
    def _total_segments(job: Job) -> Optional[int]:
        file_upload = getattr(job, "file_upload", None)
        headers = getattr(file_upload, "headers", None) if file_upload else None
        if not headers:
            return None
        total_file = (
            headers.get("total_row")
            or headers.get("total_rows")
            or headers.get("translation_units")
            or 0
        )
        if not total_file:
            return None
        initial_row = job.initial_row_number or 0
        final_row = job.final_row_number or 0
        if initial_row > 0 and final_row > 0 and final_row >= initial_row:
            return max(0, min(final_row, total_file) - (initial_row - 1))
        return total_file

    @staticmethod
    def _created_by_display_name(job: Job) -> Optional[str]:
        user = job.user
        if not user:
            return None
        if getattr(user, "display_name", None):
            return user.display_name
        first = (user.first_name or "").strip()
        last = (user.last_name or "").strip()
        if first and last:
            return f"{first} {last}"
        return first or user.email
