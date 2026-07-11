"""
Terminal-state trigger for ContentQuo reviews.

A ``post_save`` on ``Job`` is the single hook for firing the outbound webhook,
because the internal pipeline sets ``Job.status`` terminal in many places
(``stage_completion_service`` — the no-errors skip path, each review stage, and
arbitration). One guarded signal beats patching every site, and keeps the
trigger inside the contentquo app (no edits to ``apps.lqa``).

Cheap + idempotent: only acts when status is terminal AND a not-yet-finalized
``ContentQuoReview`` exists for the job (``terminal_at IS NULL``). Non-contentquo
jobs hit one indexed query and return.
"""
import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.jobs.models import Job

from .models import ContentQuoReview
from .services import ContentQuoService

logger = logging.getLogger(__name__)

_TERMINAL_STATUSES = {"completed", "failed", "ai_failed", "model_failed", "cancelled"}


def _is_terminal(job) -> bool:
    # `status` is authoritative for failure/cancel terminals, but the human-review
    # COMPLETION path leaves `status` flaky (the word-count signal can reset it to
    # 'pending') while `stages` is set to 'completed' definitively. Trust both.
    status = (job.status or "").lower()
    stages = (job.stages or "").lower()
    return status in _TERMINAL_STATUSES or stages == "completed"


@receiver(post_save, sender=Job, dispatch_uid="contentquo_job_terminal")
def contentquo_job_terminal(sender, instance, **kwargs):
    job = instance
    if not _is_terminal(job):
        return
    review = ContentQuoReview.objects.filter(job=job, terminal_at__isnull=True).first()
    if review is None:
        return
    cq_status = ContentQuoService.translate_status(job)
    try:
        ContentQuoService.finalize_review(review, cq_status)
    except Exception:
        logger.exception(
            "ContentQuo: terminal finalize failed for review %s (job %s)",
            review.uuid, job.id,
        )
