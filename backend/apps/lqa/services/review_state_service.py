"""
First Review Service
Service layer for managing first reviews and integrating with AI processing
"""

import logging
from typing import Dict, List, Optional, Any
from django.db import transaction
from django.contrib.auth import get_user_model

from apps.lqa.models import FirstReview, AIProcessingResult
from apps.jobs.models import Job

User = get_user_model()
logger = logging.getLogger(__name__)


class FirstReviewService:
    """
    Service class for managing first reviews and workflow integration
    """

    @classmethod
    def create_first_review_from_ai_result(
        cls,
        job: Job,
        segment_order: int,
        action: str,
        reviewer: Optional[User] = None,
        reviewer_edited_target: Optional[str] = None,
        reviewer_rationale: Optional[str] = None,
        error_data: Optional[Dict[str, Any]] = None,
    ) -> FirstReview:
        """
        Create a first review from AI processing result

        Args:
            job: Job instance
            segment_order: Segment order number
            reviewer: User performing the first review
            action: Review action (accept/reject/edit)
            reviewer_edited_target: Edited target text (required for edit action)
            reviewer_rationale: Reviewer rationale (required for reject action)
            error_data: Error data JSON (optional)

        Returns:
            Created FirstReview instance

        Raises:
            ValueError: If required fields are missing for the action
            AIProcessingResult.DoesNotExist: If no AI result found for segment
        """
        try:
            # Get AI processing result for this segment
            ai_result = AIProcessingResult.objects.get(
                job=job, segment_order=segment_order, is_deleted=False
            )

            # Get source and target text from AI processing result
            source_text = ai_result.original_source
            target_text = ai_result.original_target

            # When copying AI errors onto the FirstReview row, drop any slot
            # the TM suppression layer flagged so R1 never sees rescued errors.
            # The audit data is preserved on AIProcessingResult; only the
            # denormalized copy used for reviewer display is cleared.
            def _ai_error(field: str, n: int) -> str:
                if getattr(ai_result, f"error_{n}_is_tm_suppressed", False):
                    return ""
                return getattr(ai_result, f"error_{n}_{field}", "") or ""

            # Prepare first review data
            review_data = {
                "job": job,
                "segment_order": segment_order,
                "ai_processing_result": ai_result,
                "action": action,
                "original_source_text": source_text,
                "original_target_text": target_text,
                "original_ai_edited_target": ai_result.edited_target,
                "original_ai_rationale": ai_result.rationale,
                "ai_error_1_category": _ai_error("category", 1),
                "ai_error_1_severity": _ai_error("severity", 1),
                "ai_error_2_category": _ai_error("category", 2),
                "ai_error_2_severity": _ai_error("severity", 2),
                "ai_error_3_category": _ai_error("category", 3),
                "ai_error_3_severity": _ai_error("severity", 3),
                "ai_lqa_status": ai_result.lqa_status,
                "error_data": error_data or {},
            }

            # Add reviewer if provided
            if reviewer:
                review_data["reviewer"] = reviewer

            # Add conditional fields based on action
            if action == "edit":
                if not reviewer_edited_target:
                    raise ValueError(
                        "Reviewer edited target is required for edit action"
                    )
                review_data["reviewer_edited_target"] = reviewer_edited_target

            if action == "reject":
                if not reviewer_rationale:
                    raise ValueError("Reviewer rationale is required for reject action")
                review_data["reviewer_rationale"] = reviewer_rationale

            if action == "edit" and reviewer_rationale:
                review_data["reviewer_rationale"] = reviewer_rationale

            # Create first review
            with transaction.atomic():
                existing_review = FirstReview.objects.filter(
                    job=job,
                    segment_order=segment_order,
                    ai_processing_result=ai_result,
                    is_deleted=False,
                ).first()

                if existing_review:
                    # Update existing first review
                    for key, value in review_data.items():
                        setattr(existing_review, key, value)
                    existing_review.save()
                    logger.info(
                        f"Updated existing first review for job {job.id}, segment {segment_order}"
                    )
                    return existing_review
                else:
                    # Create new first review
                    first_review = FirstReview.objects.create(**review_data)
                    logger.info(
                        f"Created new first review for job {job.id}, segment {segment_order}"
                    )
                    return first_review

        except AIProcessingResult.DoesNotExist:
            logger.error(
                f"No AI processing result found for job {job.id}, segment {segment_order}"
            )
            raise
        except Exception as e:
            logger.error(f"Error creating first review: {str(e)}")
            raise

    @classmethod
    def get_first_reviews_for_job(
        cls, job: Job, segment_order: Optional[int] = None, action: Optional[str] = None
    ) -> List[FirstReview]:
        """
        Get first reviews for a job with optional filtering

        Args:
            job: Job instance
            segment_order: Filter by segment order
            action: Filter by action

        Returns:
            List of FirstReview instances
        """
        queryset = (
            FirstReview.objects.filter(job=job, is_deleted=False)
            .select_related("reviewer")
            .order_by("segment_order")
        )

        if segment_order:
            queryset = queryset.filter(segment_order=segment_order)

        if action:
            queryset = queryset.filter(action=action)

        return list(queryset)

    @classmethod
    def get_first_reviews_for_job_id(cls, job_id: int) -> List[FirstReview]:
        """
        Get all first reviews for a job by ID

        Args:
            job_id: Job ID

        Returns:
            List of FirstReview instances
        """
        return FirstReview.objects.filter(job_id=job_id, is_deleted=False).order_by(
            "segment_order"
        )

    @classmethod
    def get_first_review_summary_for_job(cls, job: Job) -> Dict[str, Any]:
        """
        Get first review summary statistics for a job

        Args:
            job: Job instance

        Returns:
            Dictionary with first review summary statistics
        """
        first_reviews = cls.get_first_reviews_for_job(job)

        summary = {
            "total_reviews": len(first_reviews),
            "by_action": {"accept": 0, "reject": 0, "edit": 0},
            "by_segment": {},
        }

        for review in first_reviews:
            # Count by action
            summary["by_action"][review.action] += 1

            # Count by segment
            segment = review.segment_order
            if segment not in summary["by_segment"]:
                summary["by_segment"][segment] = {
                    "total": 0,
                    "review": {
                        "action": review.action,
                        "reviewer": (
                            review.reviewer.username if review.reviewer else None
                        ),
                        "reviewed_at": (
                            review.reviewed_at.isoformat()
                            if review.reviewed_at
                            else None
                        ),
                    },
                }
            summary["by_segment"][segment]["total"] += 1

        return summary

    @classmethod
    def update_job_first_review_status(cls, job: Job) -> None:
        """
        Update job first review status based on review completion

        Args:
            job: Job instance
        """
        try:
            # Get all first reviews for this job
            first_reviews = cls.get_first_reviews_for_job(job)

            if not first_reviews:
                logger.warning(f"No first reviews found for job {job.id}")
                return

            # Check if all AI processing results have been reviewed
            ai_results = AIProcessingResult.objects.filter(job=job, is_deleted=False)

            reviewed_ai_results = set(
                review.ai_processing_result_id for review in first_reviews
            )
            all_ai_results = set(ai_result.id for ai_result in ai_results)

            if reviewed_ai_results == all_ai_results:
                # All segments reviewed, mark first review as completed
                if hasattr(job, "reviewer_1_status"):
                    job.reviewer_1_status = "completed"
                    job.save()
                    logger.info(f"Marked first review as completed for job {job.id}")

                    # Update job stages if this was the current stage
                    if job.stages == "Reviewer 1":
                        # Move to next stage (this would need to be implemented based on your workflow)
                        pass
            else:
                # Some segments still need review, mark as in-progress
                if hasattr(job, "reviewer_1_status"):
                    current_status = job.reviewer_1_status
                    if current_status == "pending":
                        job.reviewer_1_status = "in-progress"
                        job.save()
                        logger.info(
                            f"Marked first review as in-progress for job {job.id}"
                        )

        except Exception as e:
            logger.error(f"Error updating job first review status: {str(e)}")

    @classmethod
    def get_segments_needing_first_review(
        cls, job_id: int, needs_review_only: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Get segments that need first review

        Args:
            job_id: Job ID
            needs_review_only: Filter to show only segments needing review

        Returns:
            List of segments needing first review with AI results and existing first reviews
        """
        try:
            # Get all AI processing results
            ai_results = AIProcessingResult.objects.filter(
                job_id=job_id, is_deleted=False
            ).order_by("segment_order")

            # Get existing first reviews
            existing_reviews = {
                review.ai_processing_result_id: review
                for review in cls.get_first_reviews_for_job_id(job_id)
            }

            segments_needing_review = []

            def _ai_error(ai, field: str, n: int) -> str:
                # Same suppression rule as create_first_review_for_segment:
                # rescued AI errors never reach the reviewer-facing payload.
                if getattr(ai, f"error_{n}_is_tm_suppressed", False):
                    return ""
                return getattr(ai, f"error_{n}_{field}", "") or ""

            for ai_result in ai_results:
                segment_data = {
                    "ai_result_id": ai_result.id,
                    "segment_order": ai_result.segment_order,
                    "source_text": ai_result.original_source,
                    "target_text": ai_result.original_target,
                    "ai_edited_target": ai_result.edited_target,
                    "ai_rationale": ai_result.rationale,
                    "ai_lqa_status": ai_result.lqa_status,
                    "ai_error_1_category": _ai_error(ai_result, "category", 1),
                    "ai_error_1_severity": _ai_error(ai_result, "severity", 1),
                    "ai_error_2_category": _ai_error(ai_result, "category", 2),
                    "ai_error_2_severity": _ai_error(ai_result, "severity", 2),
                    "ai_error_3_category": _ai_error(ai_result, "category", 3),
                    "ai_error_3_severity": _ai_error(ai_result, "severity", 3),
                    "needs_review": True,
                    "existing_review": None,
                }

                # Check if already reviewed
                if ai_result.id in existing_reviews:
                    existing_review = existing_reviews[ai_result.id]
                    segment_data["needs_review"] = False
                    segment_data["existing_review"] = {
                        "id": existing_review.id,
                        "action": existing_review.action,
                        "reviewer_edited_target": existing_review.reviewer_edited_target,
                        "reviewer_rationale": existing_review.reviewer_rationale,
                        "reviewed_at": (
                            existing_review.reviewed_at.isoformat()
                            if existing_review.reviewed_at
                            else None
                        ),
                        "reviewer_name": (
                            existing_review.reviewer.get_full_name()
                            if existing_review.reviewer
                            else None
                        ),
                    }

                segments_needing_review.append(segment_data)

            return segments_needing_review

        except Exception as e:
            logger.error(f"Error getting segments needing first review: {str(e)}")
            return []
