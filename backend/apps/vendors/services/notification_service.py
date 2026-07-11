"""
Notification Service for JobNotification management.

Handles creating, sending, and managing job notifications for linguists.
"""

import logging
from typing import Optional, Literal
from django.db import transaction
from django.utils import timezone

from apps.vendors.models import JobNotification
from apps.jobs.models import Job
from apps.users.models import CustomUser

logger = logging.getLogger(__name__)


class NotificationService:
    """Service for managing job notifications to linguists."""

    ROLE_DISPLAY_NAMES = {
        "reviewer_1": "Reviewer Validation",
        "translator": "Translator Response",
        "reviewer_2": "Reviewer Reconciliation",
        "arbitrator": "Arbitrator",
    }

    @classmethod
    def create_job_assignment_notification(
        cls,
        job: Job,
        user: CustomUser,
        role: Literal["reviewer_1", "translator", "reviewer_2", "arbitrator"],
        created_by: Optional[CustomUser] = None,
    ) -> Optional[JobNotification]:
        """
        Create a job assignment notification for a linguist.

        Args:
            job: The Job being assigned
            user: The linguist to notify
            role: The role being assigned (reviewer_1, translator, reviewer_2, arbitrator)
            created_by: Optional user who triggered the notification

        Returns:
            JobNotification instance or None if creation failed
        """
        try:
            # Check if there's already a pending notification for this job + user + role
            existing = JobNotification.objects.filter(
                job=job,
                user=user,
                assigned_role=role,
                status="pending",
                is_deleted=False,
            ).first()

            if existing:
                logger.info(
                    f"Pending notification already exists for job {job.id}, "
                    f"user {user.email}, role {role}"
                )
                return existing

            # Get project name for more context
            project_name = job.project.project_name if job.project else "Unknown Project"
            
            # Get source and target languages
            source_lang = job.source_language.name if job.source_language else "Unknown"
            target_lang = job.target_language.name if job.target_language else "Unknown"

            role_display = cls.ROLE_DISPLAY_NAMES.get(role, role)

            # Create the notification
            notification = JobNotification.objects.create(
                user=user,
                job=job,
                notification_type="job_assignment",
                status="pending",
                assigned_role=role,
                title=f"New Job Assignment: {job.name}",
                message=(
                    f"You have been assigned to the job '{job.name}' as {role_display}. "
                    f"Project: {project_name}. "
                    f"Languages: {source_lang} → {target_lang}. "
                    f"Please accept or reject this assignment."
                ),
                created_by=created_by,
            )

            logger.info(
                f"Created job assignment notification {notification.id} for "
                f"job {job.id}, user {user.email}, role {role}"
            )

            return notification

        except Exception as e:
            logger.error(
                f"Error creating notification for job {job.id}, user {user.email}: {e}"
            )
            return None

    @classmethod
    def create_stage_assignment_notification(
        cls,
        job: Job,
        role: Literal["reviewer_1", "translator", "reviewer_2", "arbitrator"],
    ) -> Optional[JobNotification]:
        """
        Create a notification for the appropriate user based on the job's role assignment.

        Args:
            job: The Job with assigned roles
            role: The role to create the notification for

        Returns:
            JobNotification instance or None if no user assigned or creation failed
        """
        # Map role to job field
        role_to_field = {
            "reviewer_1": "reviewer",
            "translator": "translator",
            "reviewer_2": "arbitrator",  # Reviewer 2 is often the same as arbitrator
            "arbitrator": "arbitrator",
        }

        field_name = role_to_field.get(role)
        if not field_name:
            logger.warning(f"Unknown role: {role}")
            return None

        user = getattr(job, field_name, None)
        if not user:
            logger.info(f"No {field_name} assigned to job {job.id} for role {role}")
            return None

        return cls.create_job_assignment_notification(job, user, role)

    @classmethod
    def cancel_pending_notifications(
        cls,
        job: Job,
        role: Optional[str] = None,
    ) -> int:
        """
        Cancel all pending notifications for a job (and optionally a specific role).

        Args:
            job: The Job to cancel notifications for
            role: Optional specific role to cancel notifications for

        Returns:
            Number of notifications cancelled
        """
        try:
            filters = {
                "job": job,
                "status": "pending",
                "is_deleted": False,
            }
            if role:
                filters["assigned_role"] = role

            notifications = JobNotification.objects.filter(**filters)
            count = notifications.count()

            with transaction.atomic():
                for notification in notifications:
                    notification.status = "expired"
                    notification.save(update_fields=["status", "updated_at"])

            logger.info(f"Cancelled {count} pending notifications for job {job.id}")
            return count

        except Exception as e:
            logger.error(f"Error cancelling notifications for job {job.id}: {e}")
            return 0

    @classmethod
    def get_pending_notifications_for_user(
        cls,
        user: CustomUser,
        role: Optional[str] = None,
    ):
        """
        Get all pending notifications for a user.

        Args:
            user: The user to get notifications for
            role: Optional specific role to filter by

        Returns:
            QuerySet of JobNotification objects
        """
        filters = {
            "user": user,
            "status": "pending",
            "is_deleted": False,
        }
        if role:
            filters["assigned_role"] = role

        return JobNotification.objects.filter(**filters).select_related("job", "job__project")

    @classmethod
    def accept_notification(cls, notification: JobNotification) -> bool:
        """
        Accept a notification and update the job's stage status.

        Args:
            notification: The notification to accept

        Returns:
            True if successful, False otherwise
        """
        try:
            with transaction.atomic():
                # Accept the notification
                notification.accept()

                # Update the job's stage status
                job = notification.job
                role = notification.assigned_role

                role_to_status_field = {
                    "reviewer_1": "reviewer_1_status",
                    "translator": "translator_status",
                    "reviewer_2": "reviewer_2_status",
                    "arbitrator": "arbitrator_status",
                }

                status_field = role_to_status_field.get(role)
                if status_field and hasattr(job, status_field):
                    setattr(job, status_field, "in-progress")
                    job.save(update_fields=[status_field, "updated_at"])
                    logger.info(
                        f"Job {job.id} stage {role} status updated to in-progress "
                        f"after notification {notification.id} acceptance"
                    )

            return True

        except Exception as e:
            logger.error(f"Error accepting notification {notification.id}: {e}")
            return False

    @classmethod
    def reject_notification(cls, notification: JobNotification, reason: str = None) -> bool:
        """
        Reject a notification.

        Args:
            notification: The notification to reject
            reason: Optional reason for rejection

        Returns:
            True if successful, False otherwise
        """
        try:
            notification.reject(reason)
            logger.info(
                f"Notification {notification.id} rejected for job {notification.job.id}"
            )
            return True

        except Exception as e:
            logger.error(f"Error rejecting notification {notification.id}: {e}")
            return False
