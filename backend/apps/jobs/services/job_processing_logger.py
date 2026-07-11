"""
JobProcessingLogger
====================
Centralized logging service for the entire job processing lifecycle.
Creates structured JobLog entries at every key event so that a complete
audit trail exists in the database for debugging and reporting.
"""

import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.jobs.models import Job, JobLog

logger = logging.getLogger(__name__)


class JobProcessingLogger:
    """
    Facade that creates JobLog entries at lifecycle boundaries.

    Usage (from views / services / tasks):
        jpl = JobProcessingLogger(job_id=42, actor=request.user)
        jpl.log_job_initiated()
        jpl.log_agent_started(agent="agent1", model="gpt-4", total_segments=500)
        ...
    """

    def __init__(self, job_id: int, actor=None):
        self.job_id = job_id
        self.actor = actor

    def _create_log(
        self,
        level: str,
        step: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        agent_identifier: str = "",
        actor=None,
    ) -> Optional[JobLog]:
        try:
            return JobLog.objects.create(
                job_id=self.job_id,
                level=level,
                step=step,
                message=message,
                details=details or {},
                agent_identifier=agent_identifier,
                actor=actor or self.actor,
                created_by=actor or self.actor,
            )
        except Exception as e:
            logger.error(
                "Failed to create JobLog for job %d step=%s: %s",
                self.job_id, step, e,
            )
            return None

    # ------------------------------------------------------------------
    # Lifecycle events
    # ------------------------------------------------------------------

    def log_job_initiated(self, extra: Optional[Dict] = None):
        actor_name = _user_display(self.actor)
        return self._create_log(
            "INFO", "job_initiated",
            f"Job processing initiated by {actor_name}",
            details={"initiated_by": actor_name, **(extra or {})},
        )

    def log_job_queued(self, position: int = 0, extra: Optional[Dict] = None):
        actor_name = _user_display(self.actor)
        return self._create_log(
            "INFO", "job_queued",
            f"Job added to processing queue at position {position} by {actor_name}",
            details={"position": position, "queued_by": actor_name, **(extra or {})},
        )

    def log_job_started(self, total_segments: int = 0, resume: bool = False, extra: Optional[Dict] = None):
        action = "resumed" if resume else "started"
        return self._create_log(
            "INFO", "job_started",
            f"Job processing {action} — {total_segments} segments",
            details={"total_segments": total_segments, "resume": resume, **(extra or {})},
        )

    def log_job_paused(self, reason: str = "user_request", extra: Optional[Dict] = None):
        actor_name = _user_display(self.actor)
        return self._create_log(
            "WARNING", "job_paused",
            f"Job paused — reason: {reason}, by {actor_name}",
            details={"paused_by": actor_name, "reason": reason, **(extra or {})},
        )

    def log_job_resumed(self, extra: Optional[Dict] = None):
        actor_name = _user_display(self.actor)
        return self._create_log(
            "INFO", "job_resumed",
            f"Job resumed by {actor_name}",
            details={"resumed_by": actor_name, **(extra or {})},
        )

    def log_job_completed(self, summary: Optional[Dict] = None):
        return self._create_log(
            "INFO", "job_completed",
            "Job processing completed successfully",
            details=summary or {},
        )

    def log_job_failed(self, error: str, agent: str = "", extra: Optional[Dict] = None):
        return self._create_log(
            "ERROR", "job_failed",
            f"Job processing failed: {error}",
            details={"error": error, "agent": agent, **(extra or {})},
            agent_identifier=agent,
        )

    def log_job_cancelled(self, extra: Optional[Dict] = None):
        actor_name = _user_display(self.actor)
        return self._create_log(
            "WARNING", "job_cancelled",
            f"Job cancelled by {actor_name}",
            details={"cancelled_by": actor_name, **(extra or {})},
        )

    # ------------------------------------------------------------------
    # Agent-level events
    # ------------------------------------------------------------------

    def log_agent_started(self, agent: str, model: str, total_segments: int, extra: Optional[Dict] = None):
        label = "Agent 1 (Error Detection)" if agent == "agent1" else "Agent 2 (Review)"
        return self._create_log(
            "INFO", agent,
            f"{label} started — model: {model}, segments: {total_segments}",
            details={"model": model, "total_segments": total_segments, **(extra or {})},
            agent_identifier=agent,
        )

    def log_agent_progress(self, agent: str, completed: int, total: int, extra: Optional[Dict] = None):
        pct = round((completed / total * 100), 1) if total > 0 else 0
        return self._create_log(
            "DEBUG", agent,
            f"{agent} progress: {completed}/{total} ({pct}%)",
            details={"completed": completed, "total": total, "percentage": pct, **(extra or {})},
            agent_identifier=agent,
        )

    def log_agent_completed(self, agent: str, stats: Optional[Dict] = None):
        label = "Agent 1" if agent == "agent1" else "Agent 2"
        return self._create_log(
            "INFO", agent,
            f"{label} processing completed",
            details=stats or {},
            agent_identifier=agent,
        )

    def log_agent_failed(self, agent: str, model: str, error: str, extra: Optional[Dict] = None):
        label = "Agent 1" if agent == "agent1" else "Agent 2"
        return self._create_log(
            "ERROR", agent,
            f"{label} failed — model: {model}, error: {error}",
            details={"model": model, "error": error, **(extra or {})},
            agent_identifier=agent,
        )

    # ------------------------------------------------------------------
    # Model switch
    # ------------------------------------------------------------------

    def log_model_switched(self, agent: str, old_model: str, new_model: str, extra: Optional[Dict] = None):
        actor_name = _user_display(self.actor)
        return self._create_log(
            "INFO", "model_switched",
            f"Model switched for {agent}: {old_model} → {new_model} by {actor_name}",
            details={
                "agent": agent, "old_model": old_model,
                "new_model": new_model, "switched_by": actor_name,
                **(extra or {}),
            },
            agent_identifier=agent,
        )

    # ------------------------------------------------------------------
    # Checkpoint / progress persistence
    # ------------------------------------------------------------------

    def log_checkpoint_saved(self, agent: str, completed: int, total: int, extra: Optional[Dict] = None):
        return self._create_log(
            "DEBUG", "checkpoint_saved",
            f"Checkpoint saved for {agent}: {completed}/{total}",
            details={"agent": agent, "completed": completed, "total": total, **(extra or {})},
            agent_identifier=agent,
        )

    def log_progress_saved(self, a1_done: int, a2_done: int, total: int, extra: Optional[Dict] = None):
        return self._create_log(
            "INFO", "progress_saved",
            f"Progress persisted to DB — Agent 1: {a1_done}/{total}, Agent 2: {a2_done}",
            details={"a1_done": a1_done, "a2_done": a2_done, "total": total, **(extra or {})},
        )

    # ------------------------------------------------------------------
    # Pipeline step events (config, parsing, etc.)
    # ------------------------------------------------------------------

    def log_step(self, step: str, message: str, level: str = "INFO", details: Optional[Dict] = None, agent: str = ""):
        return self._create_log(level, step, message, details=details, agent_identifier=agent)

    # ------------------------------------------------------------------
    # Report generation
    # ------------------------------------------------------------------

    @classmethod
    def generate_report(cls, job_id: int) -> Optional[str]:
        """
        Generate a structured JSON log report for the given job and save it
        to the media/job_reports/ directory. Returns the relative file path
        (suitable for FileField storage) or None on failure.
        """
        try:
            job = Job.objects.select_related(
                "user", "project", "source_language", "target_language",
                "ai1_provider", "ai2_provider",
            ).get(id=job_id)

            logs = (
                JobLog.objects.filter(job_id=job_id)
                .select_related("actor", "created_by")
                .order_by("created_at")
            )

            report = {
                "report_generated_at": timezone.now().isoformat(),
                "job": {
                    "id": job.id,
                    "name": job.name,
                    "status": job.status,
                    "ai_processing_status": job.ai_processing_status,
                    "project": job.project.project_name if job.project else None,
                    "created_by": _user_display(job.user),
                    "source_language": job.source_language.name if job.source_language else None,
                    "target_language": job.target_language.name if job.target_language else None,
                    "ai1_provider": job.ai1_provider.provider if job.ai1_provider else None,
                    "ai1_model": job.ai1_model_name,
                    "ai2_provider": job.ai2_provider.provider if job.ai2_provider else None,
                    "ai2_model": job.ai2_model_name,
                    "total_words": job.total_words_count,
                    "created_at": job.created_at.isoformat() if job.created_at else None,
                    "updated_at": job.updated_at.isoformat() if job.updated_at else None,
                },
                "summary": _build_summary(logs),
                "timeline": [],
            }

            for log_entry in logs:
                report["timeline"].append({
                    "timestamp": log_entry.created_at.isoformat(),
                    "level": log_entry.level,
                    "step": log_entry.step,
                    "step_display": log_entry.get_step_display() if log_entry.step else "",
                    "message": log_entry.message,
                    "agent": log_entry.agent_identifier,
                    "actor": _user_display(log_entry.actor),
                    "details": log_entry.details,
                })

            timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")
            filename = f"job_{job_id}_processing_report_{timestamp}.json"
            relative_path = f"job_reports/{filename}"

            report_dir = os.path.join(settings.MEDIA_ROOT, "job_reports")
            os.makedirs(report_dir, exist_ok=True)

            report_json = json.dumps(report, indent=2, ensure_ascii=False, default=str)
            full_path = os.path.join(report_dir, filename)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(report_json)

            job.processing_log_report = relative_path
            job.save(update_fields=["processing_log_report"])

            JobLog.objects.create(
                job=job,
                level="INFO",
                step="report_generated",
                message=f"Processing log report generated: {filename}",
                details={"report_path": relative_path, "log_entries_count": logs.count()},
            )

            logger.info("Generated processing report for job %d: %s", job_id, relative_path)
            return relative_path

        except Job.DoesNotExist:
            logger.error("Cannot generate report: job %d not found", job_id)
            return None
        except Exception as e:
            logger.error("Failed to generate report for job %d: %s", job_id, e)
            return None


def _user_display(user) -> str:
    if user is None:
        return "System"
    if hasattr(user, "get_full_name") and user.get_full_name():
        return user.get_full_name()
    if hasattr(user, "email"):
        return user.email
    return str(user)


def _build_summary(logs) -> Dict[str, Any]:
    """Build a quick summary section from the log queryset."""
    summary: Dict[str, Any] = {
        "total_log_entries": 0,
        "errors": 0,
        "warnings": 0,
        "initiated_by": None,
        "paused_by": [],
        "resumed_by": [],
        "cancelled_by": None,
        "agents_used": [],
    }

    seen_agents = set()
    for log_entry in logs:
        summary["total_log_entries"] += 1
        if log_entry.level == "ERROR":
            summary["errors"] += 1
        if log_entry.level == "WARNING":
            summary["warnings"] += 1

        if log_entry.step == "job_initiated":
            summary["initiated_by"] = log_entry.details.get("initiated_by", _user_display(log_entry.actor))

        if log_entry.step == "job_paused":
            summary["paused_by"].append({
                "user": log_entry.details.get("paused_by", _user_display(log_entry.actor)),
                "at": log_entry.created_at.isoformat(),
                "reason": log_entry.details.get("reason", ""),
            })

        if log_entry.step == "job_resumed":
            summary["resumed_by"].append({
                "user": log_entry.details.get("resumed_by", _user_display(log_entry.actor)),
                "at": log_entry.created_at.isoformat(),
            })

        if log_entry.step == "job_cancelled":
            summary["cancelled_by"] = log_entry.details.get("cancelled_by", _user_display(log_entry.actor))

        if log_entry.agent_identifier and log_entry.agent_identifier not in seen_agents:
            seen_agents.add(log_entry.agent_identifier)
            if log_entry.step in ("agent1", "agent2"):
                summary["agents_used"].append({
                    "agent": log_entry.agent_identifier,
                    "model": log_entry.details.get("model", ""),
                })

    return summary
