"""
Stage Completion Service
Handles automatic stage progression and skipping logic for all workflow stages
"""

import logging
from django.db.models import Q
from django.db import transaction
from apps.jobs.models import Job
from apps.lqa.models import (
    AIProcessingResult,
    FirstReview,
    Translation,
    Reviewer2,
    Arbitrator,
)
from apps.quality.services import QualityScoringService
from apps.vendors.services.notification_service import NotificationService
from apps.lqa.tasks import send_job_assignment_email

logger = logging.getLogger(__name__)


class StageCompletionService:
    """
    Service to handle stage completion and automatic progression/skipping
    """

    @classmethod
    def complete_ai_processing_stage(cls, job: Job):
        """
        Complete AI processing stage and move to next stage or skip

        Args:
            job: Job instance
        """
        try:
            # Any new AI run invalidates downstream quality scores. Clear them up front
            QualityScoringService.clear_stage_result(job, "ai_processing")
            for stage in ("reviewer_1", "translator", "reviewer_2", "arbitrator"):
                QualityScoringService.clear_stage_result(job, stage)

            # Check if AI processing found any errors
            ai_results = AIProcessingResult.objects.filter(job=job)
            total_results = ai_results.count()

            # Count segments with errors. TM-suppressed errors are excluded so
            # a segment whose only errors are TM-suppressed counts as zero —
            # which lets the "skip all stages if 0 errors" path trigger when
            # Translation Memory rescues every flag on the job.
            results_with_errors = ai_results.filter(
                Q(error_1_category__isnull=False) & ~Q(error_1_category="") & Q(error_1_is_tm_suppressed=False)
                | Q(error_2_category__isnull=False) & ~Q(error_2_category="") & Q(error_2_is_tm_suppressed=False)
                | Q(error_3_category__isnull=False) & ~Q(error_3_category="") & Q(error_3_is_tm_suppressed=False)
            ).count()

            logger.info(
                f"Job {job.id} AI processing complete: {total_results} segments, {results_with_errors} with errors"
            )

            cls._safe_score_stage(job, "ai_processing")

            # AI-only completion (M-Editor / ContentQuo integrations).
            # These integrations pin all four human-review stages to "skipped"
            # at creation. When NO linguist is assigned there is no human stage
            # to route to, so complete after AI regardless of error count.
            # Without this, such a job with >=1 error would fall into the "else"
            # branch below, hit _assign_to_next_available_stage's no-assignee
            # path, and PARK at stages="reviewer1" forever (never completing,
            # never firing the integration's outbound webhook).
            #
            # Hybrid: if a linguist IS assigned (reviewer/translator/arbitrator),
            # we DON'T short-circuit — the job routes through the human-review
            # stages as normal. So optional human review still works for these
            # integrations; only the "nobody to review it" case auto-completes.
            #
            # Internal jobs leave these statuses at "pending" here, so the
            # `stages_pinned_skipped` check is False for them — fully unaffected.
            stages_pinned_skipped = all(
                (getattr(job, f, "") or "") == "skipped"
                for f in (
                    "reviewer_1_status", "translator_status",
                    "reviewer_2_status", "arbitrator_status",
                )
            )
            no_human_assignee = not (
                job.reviewer_id or job.translator_id or job.arbitrator_id
            )
            if stages_pinned_skipped and no_human_assignee:
                cls._skip_all_stages_and_complete(
                    job, "AI-only job (stages pinned skipped, no linguist assigned)"
                )

            # If NO errors found, skip all remaining stages.
            # Note: total_results can be 0 when AI finds no errors because
            # only error segments (Accepted/Edited) are saved to AIProcessingResult.
            elif results_with_errors == 0:
                cls._skip_all_stages_and_complete(job, "AI processing found no errors")

            # If HAS errors, assign to next stage
            else:
                cls._assign_to_next_available_stage(
                    job, "reviewer_1", results_with_errors
                )

        except Exception as e:
            logger.error(
                f"Error completing AI processing stage for job {job.id}: {str(e)}"
            )

    @classmethod
    def complete_reviewer1_stage(cls, job: Job):
        """
        Complete Reviewer 1 stage and move to next or skip

        Args:
            job: Job instance
        """
        try:
            # Mark reviewer1 stage as completed first
            job.reviewer_1_status = "completed"
            job.save()

            # Check if any FirstReview records were created
            first_reviews = FirstReview.objects.filter(ai_processing_result__job=job)
            review_count = first_reviews.count()

            logger.info(
                f"Job {job.id} Reviewer 1 complete: {review_count} reviews created"
            )

            # If NO reviews created, inherit score from AI processing and create pass-through records
            if review_count == 0:
                # Copy score from AI processing stage since no work was done
                cls._inherit_previous_stage_score(job, "reviewer_1")
                # Create pass-through FirstReview records so segments flow to translator
                cls._create_pass_through_first_reviews(job)
                # Move to next available stage without marking remaining stages as skipped
                cls._assign_to_next_available_stage(job, "translator", 0)

            # If reviews created, calculate score and check if any need translator
            else:
                cls._safe_score_stage(job, "reviewer_1")

                # Check if there are any FirstReview records that need Translator (accept or edit actions)
                segments_needing_translator = first_reviews.filter(
                    action__in=["accept", "edit"]
                ).count()

                # If NO segments need Translator (all are "reject"), complete the job
                if segments_needing_translator == 0:
                    logger.info(
                        f"Job {job.id} Reviewer 1 complete: All errors rejected. Marking job as completed."
                    )
                    job.reviewer_1_status = "completed"
                    job.translator_status = "skipped"
                    job.reviewer_2_status = "skipped"
                    job.arbitrator_status = "skipped"
                    job.status = "completed"
                    job.stages = "completed"
                    job.save()
                else:
                    # If there ARE segments needing Translator, proceed to Translator stage
                    cls._assign_to_next_available_stage(job, "translator", segments_needing_translator)

        except Exception as e:
            logger.error(
                f"Error completing Reviewer 1 stage for job {job.id}: {str(e)}"
            )

    @classmethod
    def complete_translator_stage(cls, job: Job):
        """
        Complete Translator stage and move to next or skip

        Translator stage is VALIDATION ONLY - they agree/disagree with Reviewer 1.
        Score is inherited from Reviewer 1, NOT recalculated.
        Only segments where Translator REJECTED (disagreed) go to Reviewer 2.

        Args:
            job: Job instance
        """
        try:
            # Mark translator stage as completed first
            job.translator_status = "completed"
            job.save()

            # Check if any Translation records were created
            translations = Translation.objects.filter(
                first_review__ai_processing_result__job=job
            )
            translation_count = translations.count()

            logger.info(
                f"Job {job.id} Translator complete: {translation_count} translations created"
            )

            # IMPORTANT: Translator stage ALWAYS inherits score from Reviewer 1
            # Translator only validates (agrees/disagrees), they don't change errors
            cls._inherit_previous_stage_score(job, "translator")

            # If NO translations created, create pass-through records
            if translation_count == 0:
                # Create pass-through Translation records so segments flow to reviewer_2
                cls._create_pass_through_translations(job)
                # Move to next available stage without marking remaining stages as skipped
                cls._assign_to_next_available_stage(job, "reviewer_2", 0)

            # If translations created, check how many were REJECTED (need Reviewer 2 attention)
            else:
                # Count segments where Translator REJECTED (disagreed with Reviewer 1)
                rejected_translations = translations.filter(action="reject").count()
                
                # If NO rejected segments, all accepted - job can complete
                if rejected_translations == 0:
                    logger.info(
                        f"Job {job.id} Translator complete: All segments accepted, no conflicts. Skipping Reviewer 2."
                    )
                    job.reviewer_2_status = "skipped"
                    job.arbitrator_status = "skipped"
                    job.status = "completed"
                    job.stages = "completed"
                    job.save()
                else:
                    # Some segments rejected - send to Reviewer 2
                    cls._assign_to_next_available_stage(
                        job, "reviewer_2", rejected_translations
                    )

        except Exception as e:
            logger.error(
                f"Error completing Translator stage for job {job.id}: {str(e)}"
            )

    @classmethod
    def complete_reviewer2_stage(cls, job: Job):
        """
        Complete Reviewer 2 stage and move to next or skip

        Args:
            job: Job instance
        """
        try:
            # Mark reviewer2 stage as completed first
            job.reviewer_2_status = "completed"
            job.save()

            # Check if any Reviewer2 records were created
            reviewer2_reviews = Reviewer2.objects.filter(
                translation__first_review__ai_processing_result__job=job
            )
            review2_count = reviewer2_reviews.count()

            logger.info(
                f"Job {job.id} Reviewer 2 complete: {review2_count} reviews created"
            )

            # If NO reviews created, inherit score from translator and create pass-through records
            if review2_count == 0:
                # Copy score from translator stage since no work was done
                cls._inherit_previous_stage_score(job, "reviewer_2")
                # Create pass-through Reviewer2 records so segments flow to arbitrator
                cls._create_pass_through_reviewer2_reviews(job)
                # Move to next available stage without marking remaining stages as skipped
                cls._assign_to_next_available_stage(job, "arbitrator", 0)

            # If reviews created, check if any need Arbitrator (edit/reject actions)
            else:
                cls._safe_score_stage(job, "reviewer_2")
                
                # Check if there are any Reviewer2 reviews that need Arbitrator.
                # Eligible: action='edit', or action='reject' with at least
                # one fresh per-error reject (a slot R1 had not locked).
                # Pure-inherited R2-rejects and R2-accepts terminate at R2.
                from apps.lqa.views import _reviewer2_eligible_for_arbitrator
                segments_needing_arbitrator = sum(
                    1 for r in reviewer2_reviews.filter(
                        action__in=["edit", "reject"]
                    ).select_related('translation', 'translation__first_review')
                    if _reviewer2_eligible_for_arbitrator(r)
                )
                
                # If NO segments need Arbitrator (all are "accept"), complete the job
                if segments_needing_arbitrator == 0:
                    logger.info(
                        f"Job {job.id} Reviewer 2 complete: All segments accepted, no conflicts. Marking job as completed."
                    )
                    job.arbitrator_status = "skipped"
                    job.status = "completed"
                    job.stages = "completed"
                    job.save()
                else:
                    # If there ARE segments needing Arbitrator, proceed to Arbitrator stage
                    cls._assign_to_next_available_stage(job, "arbitrator", segments_needing_arbitrator)

        except Exception as e:
            logger.error(
                f"Error completing Reviewer 2 stage for job {job.id}: {str(e)}"
            )

    @classmethod
    def complete_arbitrator_stage(cls, job: Job):
        """
        Complete Arbitrator stage and finish job
        Arbitrator is the final stage, so just mark as completed

        Args:
            job: Job instance
        """
        job.status = "completed"
        job.stages = "completed"
        job.arbitrator_status = "completed"
        job.save()

        # Check if any Arbitrator records were created
        arbitrator_decisions = Arbitrator.objects.filter(job=job)
        decision_count = arbitrator_decisions.count()

        logger.info(
            f"Job {job.id} Arbitrator complete: {decision_count} decisions created"
        )

        # If NO decisions created, inherit score from reviewer_2
        if decision_count == 0:
            cls._inherit_previous_stage_score(job, "arbitrator")
        else:
            # Calculate score if work was done
            cls._safe_score_stage(job, "arbitrator")

        logger.info(f"Job {job.id} Arbitrator complete - job marked as completed")

    @classmethod
    def _skip_all_stages_and_complete(cls, job: Job, reason: str):
        """
        Skip all remaining stages and mark job as completed

        Args:
            job: Job instance
            reason: Reason for skipping
        """
        job.reviewer_1_status = "skipped"
        job.translator_status = "skipped"
        job.reviewer_2_status = "skipped"
        job.arbitrator_status = "skipped"
        job.status = "completed"
        # Also advance `stages` so it doesn't keep a stale human-stage label
        # (e.g. "Reviewer 1") set earlier in the AI completion path. Downstream
        # status mappers read `stages`, so leaving it stale is misleading.
        job.stages = "completed"
        job.save()

        logger.info(
            f"Job {job.id} - {reason} - all stages skipped, marked as completed"
        )

    @classmethod
    def _skip_remaining_stages_and_complete(
        cls, job: Job, current_stage: str, reason: str
    ):
        """
        Skip all stages after current stage and mark job as completed

        Args:
            job: Job instance
            current_stage: Current stage that just completed
            reason: Reason for skipping
        """
        # Mark current stage as completed
        if current_stage == "reviewer_1":
            job.reviewer_1_status = "completed"
            job.translator_status = "skipped"
            job.reviewer_2_status = "skipped"
            job.arbitrator_status = "skipped"

        elif current_stage == "translator":
            job.translator_status = "completed"
            job.reviewer_2_status = "skipped"
            job.arbitrator_status = "skipped"

        elif current_stage == "reviewer_2":
            job.reviewer_2_status = "completed"
            job.arbitrator_status = "skipped"

        job.status = "completed"
        job.save()

        logger.info(
            f"Job {job.id} - {reason} - remaining stages skipped, marked as completed"
        )

    @classmethod
    def _assign_to_next_available_stage(
        cls, job: Job, target_stage: str, data_count: int
    ):
        """
        Assign job to the next available stage based on assignees.
        
        Creates a notification for the assigned linguist and sets the stage status
        to 'getting_ready' (pending acceptance) until they accept.

        Args:
            job: Job instance
            target_stage: Target stage to assign to
            data_count: Number of items needing attention
        """
        notification_created = False
        
        if target_stage == "reviewer_1":
            if job.reviewer:
                job.status = "reviewer1"
                job.stages = "reviewer1"
                job.reviewer_1_status = "getting_ready"  # Pending acceptance
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.reviewer,
                    role="reviewer_1",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "reviewer_1", job.reviewer.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for reviewer_1 on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} ready for Reviewer 1: {job.reviewer.email} ({data_count} items) "
                    f"- notification created: {notification_created}"
                )
            elif job.translator:
                job.status = "translator"
                job.stages = "translator"
                job.translator_status = "getting_ready"  # Pending acceptance
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.translator,
                    role="translator",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "translator", job.translator.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for translator on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} skipped Reviewer 1 (not assigned), ready for Translator: {job.translator.email} "
                    f"- notification created: {notification_created}"
                )
            elif job.arbitrator:
                job.status = "arbitrator"
                job.stages = "arbitrator"
                job.arbitrator_status = "getting_ready"  # Pending acceptance
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.arbitrator,
                    role="arbitrator",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "arbitrator", job.arbitrator.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for arbitrator on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} skipped Reviewer 1 & Translator (not assigned), ready for Arbitrator: {job.arbitrator.email} "
                    f"- notification created: {notification_created}"
                )
            else:
                job.status = "pending"
                job.stages = "reviewer1"
                job.reviewer_1_status = "pending"
                logger.warning(
                    f"Job {job.id} has {data_count} items but NO assignees - staying in pending"
                )

        elif target_stage == "translator":
            if job.translator:
                job.status = "translator"
                job.stages = "translator"
                job.translator_status = "getting_ready"  # Pending acceptance
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.translator,
                    role="translator",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "translator", job.translator.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for translator on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} ready for Translator: {job.translator.email} ({data_count} items) "
                    f"- notification created: {notification_created}"
                )
            elif job.arbitrator:
                job.status = "arbitrator"
                job.stages = "arbitrator"
                job.arbitrator_status = "getting_ready"  # Pending acceptance
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.arbitrator,
                    role="arbitrator",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "arbitrator", job.arbitrator.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for arbitrator on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} skipped Translator (not assigned), ready for Arbitrator: {job.arbitrator.email} "
                    f"- notification created: {notification_created}"
                )
            else:
                job.status = "pending"
                job.stages = "translator"
                job.translator_status = "pending"
                logger.warning(
                    f"Job {job.id} has {data_count} items but no Translator/Arbitrator assigned - staying in pending"
                )

        elif target_stage == "reviewer_2":
            # Reviewer 2 is the SAME person as Reviewer 1 (reviewing translator's disagreements)
            if job.reviewer:
                job.status = "reviewer2"
                job.stages = "reviewer2"
                job.reviewer_2_status = "getting_ready"  # Pending acceptance
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.reviewer,
                    role="reviewer_2",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "reviewer_2", job.reviewer.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for reviewer_2 on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} ready for Reviewer 2 (same as Reviewer 1): {job.reviewer.email} ({data_count} items) "
                    f"- notification created: {notification_created}"
                )
            elif job.arbitrator:
                # Fallback to arbitrator if no reviewer assigned
                job.status = "arbitrator"
                job.stages = "arbitrator"
                job.arbitrator_status = "getting_ready"
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.arbitrator,
                    role="reviewer_2",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "reviewer_2", job.arbitrator.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for reviewer_2 on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} ready for Reviewer 2 (Arbitrator fallback): {job.arbitrator.email} ({data_count} items) "
                    f"- notification created: {notification_created}"
                )
            else:
                job.status = "pending"
                job.stages = "reviewer2"
                job.reviewer_2_status = "pending"
                logger.warning(
                    f"Job {job.id} has {data_count} items but no Reviewer/Arbitrator assigned - staying in pending"
                )

        elif target_stage == "arbitrator":
            if job.arbitrator:
                job.status = "arbitrator"
                job.stages = "arbitrator"
                job.arbitrator_status = "getting_ready"  # Pending acceptance
                notification_created = NotificationService.create_job_assignment_notification(
                    job=job,
                    user=job.arbitrator,
                    role="arbitrator",
                ) is not None
                try:
                    send_job_assignment_email.delay(job.id, "arbitrator", job.arbitrator.id)
                except Exception as e:
                    logger.warning(f"Failed to queue assignment email for arbitrator on job {job.id}: {e}")
                logger.info(
                    f"Job {job.id} ready for Arbitrator: {job.arbitrator.email} ({data_count} items) "
                    f"- notification created: {notification_created}"
                )
            else:
                # No arbitrator assigned but disputes exist - cannot auto-complete
                # Keep job in pending state until arbitrator is assigned
                job.status = "pending"
                job.stages = "arbitrator"
                job.arbitrator_status = "pending"
                logger.error(
                    f"Job {job.id} has {data_count} disputed items but NO Arbitrator assigned! "
                    f"Job cannot be completed. Please assign an arbitrator to resolve disputes."
                )

        job.save()

    @classmethod
    def _safe_score_stage(cls, job: Job, stage: str) -> None:
        """Best-effort wrapper around QualityScoringService."""
        try:
            QualityScoringService.calculate_for_stage(job, stage)
        except Exception as exc:
            logger.error(
                "Failed to calculate quality score for job %s stage '%s': %s",
                job.id,
                stage,
                exc,
            )

    @classmethod
    def _inherit_previous_stage_score(cls, job: Job, current_stage: str) -> None:
        """
        Inherit quality score from previous stage when current stage is submitted without work.

        Args:
            job: Job instance
            current_stage: Current stage name (e.g., "reviewer_1", "translator")
        """
        try:
            result = QualityScoringService.copy_score_from_previous_stage(
                job, current_stage
            )
            if result:
                logger.info(
                    "Job %s stage '%s' inherited score from previous stage",
                    job.id,
                    current_stage,
                )
            else:
                logger.warning(
                    "Job %s stage '%s' could not inherit score from previous stage (no previous score found)",
                    job.id,
                    current_stage,
                )
        except Exception as exc:
            logger.error(
                "Failed to inherit score for job %s stage '%s': %s",
                job.id,
                current_stage,
                exc,
            )

    @classmethod
    def _create_pass_through_first_reviews(cls, job: Job) -> int:
        """
        Create pass-through FirstReview records for all AI processing results when reviewer_1 is skipped.
        These records allow segments to flow to the translator stage.

        Args:
            job: Job instance

        Returns:
            Number of pass-through records created
        """
        try:
            # Get all AI processing results for this job
            ai_results = AIProcessingResult.objects.filter(
                job=job, is_deleted=False
            ).select_related("job")

            created_count = 0
            with transaction.atomic():
                for ai_result in ai_results:
                    # Check if FirstReview already exists for this segment
                    existing_review = FirstReview.objects.filter(
                        job=job,
                        segment_order=ai_result.segment_order,
                        ai_processing_result=ai_result,
                        is_deleted=False,
                    ).first()

                    if not existing_review:
                        # Create pass-through FirstReview with action="accept"
                        FirstReview.objects.create(
                            job=job,
                            segment_order=ai_result.segment_order,
                            ai_processing_result=ai_result,
                            action="accept",  # Accept so it flows to translator
                            segment_status="completed",
                            reviewer=None,  # No reviewer since stage was skipped
                        )
                        created_count += 1

            logger.info(
                f"Created {created_count} pass-through FirstReview records for job {job.id}"
            )
            return created_count
        except Exception as exc:
            logger.error(
                f"Failed to create pass-through FirstReview records for job {job.id}: {exc}"
            )
            return 0

    @classmethod
    def _create_pass_through_translations(cls, job: Job) -> int:
        """
        Create pass-through Translation records for all eligible FirstReview records when translator is skipped.
        These records allow segments to flow to the reviewer_2 stage.

        Args:
            job: Job instance

        Returns:
            Number of pass-through records created
        """
        try:
            # Get all FirstReview records that are eligible for translation (accept or edit)
            eligible_first_reviews = FirstReview.objects.filter(
                job=job, is_deleted=False, action__in=["accept", "edit"]
            ).select_related("ai_processing_result")

            created_count = 0
            with transaction.atomic():
                for first_review in eligible_first_reviews:
                    # Check if Translation already exists for this segment
                    existing_translation = Translation.objects.filter(
                        job=job,
                        segment_order=first_review.segment_order,
                        first_review=first_review,
                        is_deleted=False,
                    ).first()

                    if not existing_translation:
                        # Create pass-through Translation with action="accept"
                        Translation.objects.create(
                            job=job,
                            segment_order=first_review.segment_order,
                            first_review=first_review,
                            action="accept",  # Accept so it flows to reviewer_2
                            segment_status="completed",
                            translator=None,  # No translator since stage was skipped
                        )
                        created_count += 1

            logger.info(
                f"Created {created_count} pass-through Translation records for job {job.id}"
            )
            return created_count
        except Exception as exc:
            logger.error(
                f"Failed to create pass-through Translation records for job {job.id}: {exc}"
            )
            return 0

    @classmethod
    def _create_pass_through_reviewer2_reviews(cls, job: Job) -> int:
        """
        Create pass-through Reviewer2 records for all rejected Translation records when reviewer_2 is skipped.
        These records allow segments to flow to the arbitrator stage.

        Args:
            job: Job instance

        Returns:
            Number of pass-through records created
        """
        try:
            # Get all Translation records that were rejected (eligible for reviewer_2)
            rejected_translations = Translation.objects.filter(
                job=job, is_deleted=False, action="reject"
            ).select_related("first_review", "first_review__ai_processing_result")

            created_count = 0
            with transaction.atomic():
                for translation in rejected_translations:
                    # Check if Reviewer2 already exists for this segment
                    existing_reviewer2 = Reviewer2.objects.filter(
                        job=job,
                        segment_order=translation.segment_order,
                        translation=translation,
                        is_deleted=False,
                    ).first()

                    if not existing_reviewer2:
                        # Create pass-through Reviewer2 with action="accept"
                        Reviewer2.objects.create(
                            job=job,
                            segment_order=translation.segment_order,
                            translation=translation,
                            action="accept",  # Accept so it flows to arbitrator
                            segment_status="completed",
                            reviewer2=None,  # No reviewer since stage was skipped
                        )
                        created_count += 1

            logger.info(
                f"Created {created_count} pass-through Reviewer2 records for job {job.id}"
            )
            return created_count
        except Exception as exc:
            logger.error(
                f"Failed to create pass-through Reviewer2 records for job {job.id}: {exc}"
            )
            return 0
