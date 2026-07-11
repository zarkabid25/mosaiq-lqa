# services/log_management.py
from django.db import transaction, models
from django.utils import timezone
from datetime import timedelta
from apps.jobs.models import JobLog, Job
from apps.projects.models import Project


class JobLogManagementService:
    """Service for managing job logs"""

    def __init__(self, user=None):
        self.user = user

    @transaction.atomic
    def cleanup_old_logs(self, days_to_keep=90):
        """Clean up old logs (soft delete)"""
        cutoff_date = timezone.now() - timedelta(days=days_to_keep)

        old_logs = JobLog.objects.filter(
            created_at__lt=cutoff_date,
            level__in=["DEBUG", "INFO"],  # Only cleanup non-critical logs
        )

        count = old_logs.count()

        # Soft delete old logs
        old_logs.update(
            is_deleted=True, deleted_at=timezone.now(), deleted_by=self.user
        )

        return count

    @transaction.atomic
    def archive_job_logs(self, job_id):
        """Archive logs for a specific job"""
        try:
            job = Job.objects.get(id=job_id)

            # Mark all job logs as archived in details
            JobLog.objects.filter(job=job).update(
                details=models.F("details").update(archived=True)
            )

            return True, "Job logs archived successfully"

        except Job.DoesNotExist:
            return False, "Job not found"
        except Exception as e:
            return False, f"Error archiving job logs: {str(e)}"

    def get_job_logs(self, job_id, include_deleted=False):
        """Get logs for a job"""
        if include_deleted:
            logs = JobLog.all_objects.filter(job_id=job_id)
        else:
            logs = JobLog.objects.filter(job_id=job_id)

        return logs.order_by("-created_at")

    def get_error_logs(self, job_id=None, last_hours=24):
        """Get recent error logs"""
        since = timezone.now() - timedelta(hours=last_hours)

        queryset = JobLog.objects.filter(
            level__in=["ERROR", "CRITICAL"], created_at__gte=since
        )

        if job_id:
            queryset = queryset.filter(job_id=job_id)

        return queryset.order_by("-created_at")

    def get_step_performance(self, step=None, last_days=7):
        """Get performance metrics for pipeline steps"""
        since = timezone.now() - timedelta(days=last_days)

        queryset = JobLog.objects.filter(created_at__gte=since, step__isnull=False)

        if step:
            queryset = queryset.filter(step=step)

        return (
            queryset.values("step")
            .annotate(
                count=models.Count("id"),
                error_count=models.Count("id", filter=models.Q(level="ERROR")),
            )
            .order_by("-count")
        )

    def restore_deleted_logs(self, log_ids):
        """Restore soft-deleted logs"""
        restored = JobLog.all_objects.filter(id__in=log_ids, is_deleted=True)

        count = restored.count()
        restored.update(is_deleted=False, deleted_at=None, deleted_by=None)

        return count
