from typing import Optional, Dict, Any
from django.utils import timezone
from django.contrib.auth import get_user_model
from apps.lqa.models import LQASession, LQALog
from apps.projects.models import Project
from apps.jobs.models import Job
from apps.documents.models import Document

User = get_user_model()


class LQASessionService:
    """Service for managing LQA sessions"""

    @staticmethod
    def create_session(
        name: str,
        configuration_id: int,
        project_id: int,
        input_file_id: int,
        created_by: User,
        job_id: Optional[int] = None,
        description: str = "",
    ) -> LQASession:
        """Create a new LQA session"""

        # Validate related objects exist
        from apps.lqa.models import LQAConfiguration

        configuration = LQAConfiguration.objects.get(id=configuration_id)
        project = Project.objects.get(id=project_id)
        input_file = Document.objects.get(id=input_file_id)

        job = None
        if job_id:
            job = Job.objects.get(id=job_id)

        session = LQASession.objects.create(
            name=name,
            description=description,
            configuration=configuration,
            project=project,
            job=job,
            input_file=input_file,
            created_by=created_by,
        )

        # Log session creation
        LQALog.objects.create(
            session=session,
            level="INFO",
            step="session_created",
            message=f"LQA session '{name}' created successfully",
        )

        return session

    @staticmethod
    def get_session(session_id: int) -> Optional[LQASession]:
        """Get a session by ID"""
        try:
            return LQASession.objects.get(id=session_id)
        except LQASession.DoesNotExist:
            return None

    @staticmethod
    def list_sessions(
        user: User = None,
        project_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> list[LQASession]:
        """List sessions with optional filtering"""
        queryset = LQASession.objects.select_related(
            "configuration", "config", "job", "input_file", "created_by"
        )

        if user:
            queryset = queryset.filter(created_by=user)

        if project_id:
            queryset = queryset.filter(project_id=project_id)

        if status:
            queryset = queryset.filter(status=status)

        return list(queryset.order_by("-created_at"))

    @staticmethod
    def start_processing(session_id: int) -> bool:
        """Start the LQA processing pipeline"""
        try:
            session = LQASession.objects.get(id=session_id)

            if session.status != "pending":
                return False

            # Update session status
            session.status = "processing"
            session.current_step = "initialized"
            session.started_at = timezone.now()
            session.save()

            # Log session start
            LQALog.objects.create(
                session=session,
                level="INFO",
                step="processing_started",
                message="LQA processing started",
            )

            return True

        except LQASession.DoesNotExist:
            return False

    @staticmethod
    def update_progress(
        session_id: int, current_step: str, progress_percentage: int, **kwargs
    ) -> bool:
        """Update session progress"""
        try:
            session = LQASession.objects.get(id=session_id)

            session.current_step = current_step
            session.progress_percentage = progress_percentage

            # Update any additional fields
            for field, value in kwargs.items():
                if hasattr(session, field):
                    setattr(session, field, value)

            session.save()

            return True

        except LQASession.DoesNotExist:
            return False

    @staticmethod
    def complete_session(session_id: int, **kwargs) -> bool:
        """Mark session as completed"""
        try:
            session = LQASession.objects.get(id=session_id)

            session.status = "completed"
            session.current_step = "completed"
            session.progress_percentage = 100
            session.completed_at = timezone.now()

            # Update any additional fields
            for field, value in kwargs.items():
                if hasattr(session, field):
                    setattr(session, field, value)

            session.save()

            # Log completion
            LQALog.objects.create(
                session=session,
                level="INFO",
                step="processing_completed",
                message="LQA processing completed successfully",
            )

            return True

        except LQASession.DoesNotExist:
            return False

    @staticmethod
    def fail_session(session_id: int, error_message: str) -> bool:
        """Mark session as failed"""
        try:
            session = LQASession.objects.get(id=session_id)

            session.status = "failed"
            session.current_step = "failed"
            session.completed_at = timezone.now()
            session.save()

            # Log failure
            LQALog.objects.create(
                session=session,
                level="ERROR",
                step="processing_failed",
                message=f"LQA processing failed: {error_message}",
            )

            return True

        except LQASession.DoesNotExist:
            return False

    @staticmethod
    def cancel_session(session_id: int) -> bool:
        """Cancel a running session"""
        try:
            session = LQASession.objects.get(id=session_id)

            if session.status not in ["pending", "processing"]:
                return False

            session.status = "cancelled"
            session.current_step = "cancelled"
            session.completed_at = timezone.now()
            session.save()

            # Log cancellation
            LQALog.objects.create(
                session=session,
                level="WARNING",
                step="processing_cancelled",
                message="LQA processing cancelled by user",
            )

            return True

        except LQASession.DoesNotExist:
            return False

    @staticmethod
    def get_session_progress(session_id: int) -> Dict[str, Any]:
        """Get current processing progress"""
        try:
            session = LQASession.objects.get(id=session_id)

            return {
                "id": session.id,
                "name": session.name,
                "status": session.status,
                "current_step": session.current_step,
                "progress_percentage": session.progress_percentage,
                "total_segments": session.total_segments,
                "processed_segments": session.processed_segments,
                "segments_with_errors": session.segments_with_errors,
                "accepted_segments": session.accepted_segments,
                "edited_segments": session.edited_segments,
                "rejected_segments": session.rejected_segments,
                "started_at": session.started_at,
                "completed_at": session.completed_at,
                "created_at": session.created_at,
            }

        except LQASession.DoesNotExist:
            return {}

    @staticmethod
    def add_log(
        session_id: int,
        level: str,
        message: str,
        step: str = "",
        details: Dict[str, Any] = None,
    ) -> bool:
        """Add a log entry to the session"""
        try:
            session = LQASession.objects.get(id=session_id)

            LQALog.objects.create(
                session=session,
                level=level,
                message=message,
                step=step,
                details=details or {},
            )

            return True

        except LQASession.DoesNotExist:
            return False

    @staticmethod
    def get_session_logs(session_id: int, limit: int = 100) -> list[LQALog]:
        """Get logs for a session"""
        try:
            session = LQASession.objects.get(id=session_id)
            return list(session.logs.all()[:limit])
        except LQASession.DoesNotExist:
            return []
