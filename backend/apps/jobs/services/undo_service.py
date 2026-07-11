import logging
from django.db import transaction
from django.utils import timezone
from apps.jobs.models import Job
from apps.lqa.models import FirstReview, Translation, Reviewer2, Arbitrator
from typing import Dict, List, Tuple, Optional

logger = logging.getLogger(__name__)


class UndoService:

    # Define workflow stages in order (both field values and display names)
    WORKFLOW_STAGES = [
        "ai1_processing",
        "ai2_processing",
        "reviewer1",
        "translator",
        "reviewer2",
        "arbitrator",
    ]

    # Stage mapping from display names to field values
    STAGE_DISPLAY_TO_FIELD = {
        "AI1 Processing": "ai1_processing",
        "AI2 Processing": "ai2_processing",
        "Reviewer 1": "reviewer1",
        "Translator": "translator",
        "Reviewer 2": "reviewer2",
        "Arbitrator": "arbitrator",
    }

    # Stage mapping from field values to display names
    STAGE_FIELD_TO_DISPLAY = {
        "ai1_processing": "AI1 Processing",
        "ai2_processing": "AI2 Processing",
        "reviewer1": "Reviewer 1",
        "translator": "Translator",
        "reviewer2": "Reviewer 2",
        "arbitrator": "Arbitrator",
    }

    # Stage to model mapping
    STAGE_MODELS = {
        "reviewer1": FirstReview,
        "translator": Translation,
        "reviewer2": Reviewer2,
        "arbitrator": Arbitrator,
    }

    # Model to stage mapping (reverse lookup)
    MODEL_TO_STAGE = {
        FirstReview: "reviewer1",
        Translation: "translator",
        Reviewer2: "reviewer2",
        Arbitrator: "arbitrator",
    }

    @classmethod
    def normalize_stage_name(cls, stage_name: str) -> str:
        """
        Normalize stage name to field value format.
        Converts display names like 'Reviewer 1' to field values like 'reviewer1'.
        """
        if stage_name in cls.STAGE_DISPLAY_TO_FIELD:
            return cls.STAGE_DISPLAY_TO_FIELD[stage_name]
        return stage_name

    @classmethod
    def get_actual_current_stage(cls, job: Job) -> str:

        try:
            if job.ai_processing_status == "in-progress":
                return "ai1_processing"
            elif job.ai_processing_status == "completed":
                if job.reviewer_1_status in ["pending", "in-progress"]:
                    return "reviewer1"
                elif job.reviewer_1_status == "completed":
                    if job.translator_status == "pending":
                        return "translator"
                    elif job.translator_status == "in-progress":
                        return "translator"
                    elif job.translator_status == "completed":
                        if job.reviewer_2_status == "pending":
                            return "reviewer2"
                        elif job.reviewer_2_status == "in-progress":
                            return "reviewer2"
                        elif job.reviewer_2_status == "completed":
                            if job.arbitrator_status == "pending":
                                return "arbitrator"
                            elif job.arbitrator_status == "in-progress":
                                return "arbitrator"
                            elif job.arbitrator_status == "completed":
                                return "completed"
                            else:
                                return "arbitrator"
                        else:
                            return "reviewer2"
                    else:
                        return "translator"
                else:
                    return "reviewer1"
            else:
                return job.stages  # Fallback to original field

        except Exception as e:
            logger.error(
                f"Error getting actual current stage for job {job.id}: {str(e)}"
            )
            return job.stages  # Fallback to original field

    @classmethod
    def get_stage_display_name(cls, stage_name: str) -> str:
        """
        Get display name for a stage field value.
        Converts field values like 'reviewer1' to display names like 'Reviewer 1'.
        """
        return cls.STAGE_FIELD_TO_DISPLAY.get(stage_name, stage_name)

    @classmethod
    def can_undo_to_stage(cls, job: Job, target_stage: str) -> Tuple[bool, str]:

        try:
            # Normalize stage names
            normalized_target_stage = cls.normalize_stage_name(target_stage)
            # Use actual current stage based on statuses (same as current status API)
            actual_current_stage = cls.get_actual_current_stage(job)
            normalized_current_stage = cls.normalize_stage_name(actual_current_stage)

            # Check if target stage is valid
            if normalized_target_stage not in cls.WORKFLOW_STAGES:
                return False, f"Invalid stage: {target_stage}"

            # AI Processing stages cannot be undone
            if normalized_target_stage in ["ai1_processing", "ai2_processing"]:
                return (
                    False,
                    "Cannot undo to AI Processing stages. AI Processing is the starting point and cannot be reverted.",
                )

            # Check if job exists and is not deleted
            if job.is_deleted:
                return False, "Cannot undo deleted job"

            # Check if job has progressed beyond the target stage
            current_index = (
                cls.WORKFLOW_STAGES.index(normalized_current_stage)
                if normalized_current_stage in cls.WORKFLOW_STAGES
                else -1
            )
            target_index = cls.WORKFLOW_STAGES.index(normalized_target_stage)

            if current_index <= target_index:
                return (
                    False,
                    f"Job is currently at stage '{actual_current_stage}' which is not beyond target stage '{target_stage}'",
                )

            return True, "Undo operation is valid"

        except Exception as e:
            logger.error(f"Error checking undo validity for job {job.id}: {str(e)}")
            return False, f"Error validating undo operation: {str(e)}"

    @classmethod
    def get_stages_to_undo(cls, current_stage: str, target_stage: str) -> List[str]:

        try:
            normalized_current_stage = cls.normalize_stage_name(current_stage)
            normalized_target_stage = cls.normalize_stage_name(target_stage)

            current_index = cls.WORKFLOW_STAGES.index(normalized_current_stage)
            target_index = cls.WORKFLOW_STAGES.index(normalized_target_stage)

            # Return stages from current (exclusive) back to target (inclusive)
            return cls.WORKFLOW_STAGES[target_index + 1 : current_index + 1][::-1]

        except (ValueError, IndexError) as e:
            logger.error(f"Error getting stages to undo: {str(e)}")
            return []

    @classmethod
    def undo_job_to_stage(cls, job: Job, target_stage: str, user=None) -> Dict:

        try:
            # Validate undo operation
            can_undo, reason = cls.can_undo_to_stage(job, target_stage)
            if not can_undo:
                return {
                    "success": False,
                    "error": reason,
                    "job_id": job.id,
                    "target_stage": target_stage,
                }

            # Get stages to undo
            original_stage = job.stages  # Store original stage for logging
            actual_current_stage = cls.get_actual_current_stage(job)
            stages_to_undo = cls.get_stages_to_undo(actual_current_stage, target_stage)
            if not stages_to_undo:
                return {
                    "success": False,
                    "error": "No stages to undo",
                    "job_id": job.id,
                    "target_stage": target_stage,
                }

            # Perform undo operation in transaction
            with transaction.atomic():
                deleted_data = {}

                # Delete data for each stage to undo
                for stage in stages_to_undo:
                    stage_deleted = cls._delete_stage_data(job, stage)
                    if stage_deleted:
                        deleted_data[stage] = stage_deleted

                # Normalize target stage and set correct values
                normalized_target_stage = cls.normalize_stage_name(target_stage)

                # Update job stage and status
                job.stages = normalized_target_stage
                job.status = normalized_target_stage

                # Reset stage statuses
                cls._reset_stage_statuses(job, normalized_target_stage)

                # Update job timestamp
                job.updated_at = timezone.now()
                job.save()

                logger.info(
                    f"Successfully undone job {job.id} from stage '{original_stage}' to stage '{normalized_target_stage}'"
                )

                return {
                    "success": True,
                    "message": f"Job {job.id} successfully undone to stage '{normalized_target_stage}'",
                    "job_id": job.id,
                    "original_stage": original_stage,
                    "target_stage": normalized_target_stage,
                    "stages_undone": stages_to_undo,
                    "deleted_data": deleted_data,
                    "undo_performed_by": user.id if user else None,
                    "undo_performed_at": timezone.now().isoformat(),
                }

        except Exception as e:
            logger.error(
                f"Error undoing job {job.id} to stage {target_stage}: {str(e)}"
            )
            return {
                "success": False,
                "error": f"Failed to undo job: {str(e)}",
                "job_id": job.id,
                "target_stage": target_stage,
            }

    @classmethod
    def _delete_stage_data(cls, job: Job, stage: str) -> Dict:

        try:
            if stage not in cls.STAGE_MODELS:
                return {"error": f"No model found for stage: {stage}"}

            model_class = cls.STAGE_MODELS[stage]

            # Get existing data count before deletion
            existing_count = model_class.objects.filter(job=job).count()

            if existing_count == 0:
                return {"count": 0, "message": f"No {stage} data found to delete"}

            # Delete all data for this stage
            deleted_count, deleted_details = model_class.objects.filter(
                job=job
            ).delete()

            logger.info(f"Deleted {deleted_count} {stage} records for job {job.id}")

            return {
                "count": deleted_count,
                "details": deleted_details,
                "message": f"Deleted {deleted_count} {stage} records",
            }

        except Exception as e:
            logger.error(f"Error deleting {stage} data for job {job.id}: {str(e)}")
            return {"error": str(e)}

    @classmethod
    def _reset_stage_statuses(cls, job: Job, target_stage: str) -> None:

        try:
            # Map stage to status field name
            stage_status_mapping = {
                "ai1_processing": "ai_processing_status",
                "ai2_processing": "ai_processing_status",
                "reviewer1": "reviewer_1_status",
                "translator": "translator_status",
                "reviewer2": "reviewer_2_status",
                "arbitrator": "arbitrator_status",
            }

            # Get target stage index
            target_index = (
                cls.WORKFLOW_STAGES.index(target_stage)
                if target_stage in cls.WORKFLOW_STAGES
                else -1
            )

            if target_index == -1:
                logger.warning(
                    f"Target stage {target_stage} not found in workflow stages"
                )
                return

            # Reset only target and future stage statuses
            for stage in cls.WORKFLOW_STAGES:
                status_field = stage_status_mapping.get(stage)
                if status_field and hasattr(job, status_field):
                    stage_index = cls.WORKFLOW_STAGES.index(stage)

                    if stage_index < target_index:
                        # Previous stages: REMAIN UNCHANGED - do not modify their status
                        logger.info(
                            f"Keeping {status_field} unchanged for job {job.id} (previous stage)"
                        )
                    elif stage_index == target_index:
                        # Target stage: set to 'in-progress'
                        setattr(job, status_field, "in-progress")
                        logger.info(
                            f"Reset {status_field} to 'in-progress' for job {job.id}"
                        )
                    else:
                        # Future stages: set to 'pending' (data is deleted, status should be pending)
                        setattr(job, status_field, "pending")
                        logger.info(
                            f"Reset {status_field} to 'pending' for job {job.id}"
                        )

        except Exception as e:
            logger.error(
                f"Error resetting stage statuses for job {job.id}, target stage {target_stage}: {str(e)}"
            )

    @classmethod
    def _reset_stage_status(cls, job: Job, stage: str) -> None:

        cls._reset_stage_statuses(job, stage)

    @classmethod
    def get_available_undo_stages(cls, job: Job) -> List[str]:

        try:
            available_stages = []
            # Use actual current stage based on statuses (same as current status API)
            actual_current_stage = cls.get_actual_current_stage(job)
            normalized_current_stage = cls.normalize_stage_name(actual_current_stage)

            if normalized_current_stage not in cls.WORKFLOW_STAGES:
                return available_stages

            current_index = cls.WORKFLOW_STAGES.index(normalized_current_stage)

            # AI Processing stages cannot be undone to
            for i in range(2, current_index):  # Start from reviewer1 (index 2)
                stage = cls.WORKFLOW_STAGES[i]
                available_stages.append(stage)

            return available_stages

        except Exception as e:
            logger.error(
                f"Error getting available undo stages for job {job.id}: {str(e)}"
            )
            return []

    @classmethod
    def get_undo_preview(cls, job: Job, target_stage: str) -> Dict:

        try:
            can_undo, reason = cls.can_undo_to_stage(job, target_stage)
            if not can_undo:
                return {"success": False, "error": reason}

            stages_to_undo = cls.get_stages_to_undo(job.stages, target_stage)
            preview_data = {}

            for stage in stages_to_undo:
                if stage in cls.STAGE_MODELS:
                    model_class = cls.STAGE_MODELS[stage]
                    count = model_class.objects.filter(job=job).count()
                    preview_data[stage] = {
                        "model": model_class.__name__,
                        "count": count,
                        "description": cls._get_stage_description(stage),
                    }

            return {
                "success": True,
                "job_id": job.id,
                "current_stage": job.stages,
                "target_stage": target_stage,
                "stages_to_undo": stages_to_undo,
                "preview_data": preview_data,
                "warning": f"This will permanently delete all data from {len(stages_to_undo)} stage(s) and revert the job to '{target_stage}' stage.",
            }

        except Exception as e:
            logger.error(f"Error getting undo preview for job {job.id}: {str(e)}")
            return {"success": False, "error": f"Failed to get preview: {str(e)}"}

    @classmethod
    def _get_stage_description(cls, stage: str) -> str:
        """Get human-readable description of a stage."""
        descriptions = {
            "reviewer1": "First Reviewer - Reviews and approves/rejects/edits AI processing results",
            "translator": "Translator - Accepts or rejects first review results",
            "reviewer2": "Second Reviewer - Reviews translator decisions and can edit",
            "arbitrator": "Arbitrator - Final decision maker for disputed segments",
        }
        return descriptions.get(stage, stage)
