"""
Quality scoring utilities for ai_processing/reviewer_1/translator/reviewer_2/arbitrator stages.
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Dict, Tuple

from django.db import transaction
from django.db.models import QuerySet

from apps.jobs.models import Job
from apps.lqa.models import (
    AIProcessingResult,
    FirstReview,
    Translation,
    Reviewer2,
    Arbitrator,
)
from apps.quality.models import QualityFramework, QualityResult

logger = logging.getLogger(__name__)


class QualityScoringService:
    """
    Calculate weighted quality scores per stage and persist them on QualityResult.
    """

    STAGE_CONFIG = {
        "ai_processing": {
            "model": AIProcessingResult,
            "status_field": "processing_status",
            "status_value": "completed",
            "select_related": None,
        },
        "reviewer_1": {
            "model": FirstReview,
            "status_field": "segment_status",
            "status_value": "completed",
            "select_related": [
                "ai_processing_result",
            ],
        },
        "translator": {
            "model": Translation,
            "status_field": "segment_status",
            "status_value": "completed",
            "select_related": [
                "first_review",
                "first_review__ai_processing_result",
            ],
        },
        "reviewer_2": {
            "model": Reviewer2,
            "status_field": "segment_status",
            "status_value": "completed",
            "select_related": [
                "translation",
                "translation__first_review",
                "translation__first_review__ai_processing_result",
            ],
        },
        "arbitrator": {
            "model": Arbitrator,
            "status_field": "segment_status",
            "status_value": "completed",
            "select_related": [
                "reviewer2_review",
                "reviewer2_review__translation",
                "reviewer2_review__translation__first_review",
                "reviewer2_review__translation__first_review__ai_processing_result",
            ],
        },
    }

    @classmethod
    def calculate_for_stage(cls, job: Job, stage: str) -> QualityResult | None:
        """
        Aggregate errors for the given stage and store/update QualityResult.
        """
        stage_key = (stage or "").lower()
        config = cls.STAGE_CONFIG.get(stage_key)
        if not config:
            logger.warning("Unsupported quality scoring stage '%s'", stage)
            return None

        framework = cls._resolve_framework(job)
        if not framework:
            logger.info(
                "Skipping quality scoring for job %s stage '%s' (no framework)",
                job.id,
                stage_key,
            )
            cls.clear_stage_result(job, stage_key)
            return None

        queryset = cls._get_queryset(job, config)
        if not queryset.exists():
            # For AI processing with 0 errors: save a perfect-score QualityResult
            # so the UI can display correct word counts and score (100% PASS).
            if stage_key == "ai_processing":
                total_words = job.total_words_count or 0
                wep = 0.0
                ept = 0.0
                score_percent = (
                    100.0 if framework.scoring_model == "PERCENTAGE" else None
                )
                is_pass = True
                details = {
                    "severity_counts": {"minor": 0, "major": 0, "critical": 0},
                    "total_errors": 0,
                    "total_words": total_words,
                    "total_segments": 0,
                    "normalization_type": framework.normalization_type,
                    "normalization_factor": framework.normalization_factor,
                    "error_breakdown": {
                        "total": 0,
                        "accepted": 0,
                        "resolved": 0,
                        "remaining": 0,
                    },
                }
                with transaction.atomic():
                    result, _ = QualityResult.objects.update_or_create(
                        job=job,
                        stage=stage_key,
                        defaults={
                            "framework": framework,
                            "model_type": framework.scoring_model,
                            "wep": wep,
                            "ept": ept,
                            "score_percent": score_percent,
                            "is_pass": is_pass,
                            "details": details,
                        },
                    )
                logger.info(
                    "Saved perfect quality result for job %s stage 'ai_processing' (0 errors)",
                    job.id,
                )
                return result
            logger.info(
                "No %s records for job %s, removing any previous quality result",
                stage_key,
                job.id,
            )
            cls.clear_stage_result(job, stage_key)
            return None

        # Calculate error breakdown (total, accepted, resolved, remaining)
        error_breakdown = cls._calculate_error_breakdown(job, stage_key, queryset)

        # Count errors - for reviewer_2 and arbitrator, include translator-agreed errors
        if stage_key in ("reviewer_2", "arbitrator"):
            severity_counts, total_segments = cls._aggregate_combined_severities(job, stage_key)
        else:
            severity_counts, total_segments = cls._aggregate_severities(queryset, stage_key)
        total_errors = sum(severity_counts.values())
        total_words = job.total_words_count or 0

        wep = cls._calculate_wep(severity_counts, framework)
        ept = cls._calculate_ept(
            wep,
            framework.normalization_type,
            framework.normalization_factor or 1,
            total_words,
            total_segments,
        )
        score_percent = cls._calculate_score_percent(framework, ept)

        # If there are confirmed errors, score must never be 100%
        if total_errors > 0 and score_percent is not None and score_percent >= 100.0:
            score_percent = 99.99

        is_pass = cls._calculate_pass(framework, ept, score_percent)

        # Log why score_percent might be None
        if score_percent is None:
            logger.warning(
                "Score percentage is None for job %s stage '%s': scoring_model=%s, max_ept=%s, pass_threshold=%s",
                job.id,
                stage_key,
                framework.scoring_model,
                framework.max_ept,
                framework.pass_threshold,
            )

        details = {
            "severity_counts": dict(severity_counts),
            "total_errors": total_errors,
            "total_words": total_words,
            "total_segments": total_segments,
            "normalization_type": framework.normalization_type,
            "normalization_factor": framework.normalization_factor,
            "error_breakdown": error_breakdown,  # Add error breakdown statistics
        }

        with transaction.atomic():
            result, _ = QualityResult.objects.update_or_create(
                job=job,
                stage=stage_key,
                defaults={
                    "framework": framework,
                    "model_type": framework.scoring_model,
                    "wep": round(wep, 4),
                    "ept": round(ept, 4),
                    "score_percent": (
                        round(score_percent, 2) if score_percent is not None else None
                    ),
                    "is_pass": is_pass,
                    "details": details,
                },
            )

        logger.info(
            "Quality score updated for job %s stage '%s': wep=%.4f ept=%.4f score_percent=%s pass=%s",
            job.id,
            stage_key,
            wep,
            ept,
            score_percent,
            is_pass,
        )
        return result

    @classmethod
    def clear_stage_result(cls, job: Job, stage: str) -> None:
        """Remove any persisted result for a stage."""
        QualityResult.objects.filter(job=job, stage=(stage or "").lower()).delete()

    @classmethod
    def copy_score_from_previous_stage(
        cls, job: Job, current_stage: str
    ) -> QualityResult | None:
        """
        Copy quality score from the previous stage to the current stage.
        Used when a stage is directly submitted without any work being done.

        Args:
            job: Job instance
            current_stage: Current stage name (e.g., "reviewer_1", "translator")

        Returns:
            QualityResult instance if copied, None otherwise
        """
        # Map current stage to its previous stage
        stage_precedence = {
            "reviewer_1": "ai_processing",
            "translator": "reviewer_1",
            "reviewer_2": "translator",
            "arbitrator": "reviewer_2",
        }

        previous_stage = stage_precedence.get(current_stage.lower())
        if not previous_stage:
            logger.warning(
                "No previous stage defined for '%s', cannot copy score", current_stage
            )
            return None

        # Get the previous stage's quality result
        try:
            previous_result = QualityResult.objects.get(job=job, stage=previous_stage)
        except QualityResult.DoesNotExist:
            logger.info(
                "No quality result found for job %s stage '%s', cannot copy to '%s'",
                job.id,
                previous_stage,
                current_stage,
            )
            return None

        # Copy the result to current stage
        with transaction.atomic():
            result, created = QualityResult.objects.update_or_create(
                job=job,
                stage=current_stage.lower(),
                defaults={
                    "framework": previous_result.framework,
                    "model_type": previous_result.model_type,
                    "wep": previous_result.wep,
                    "ept": previous_result.ept,
                    "score_percent": previous_result.score_percent,
                    "is_pass": previous_result.is_pass,
                    "details": (
                        previous_result.details.copy()
                        if previous_result.details
                        else {}
                    ),
                },
            )

        logger.info(
            "Copied quality score from '%s' to '%s' for job %s: wep=%.4f ept=%.4f pass=%s",
            previous_stage,
            current_stage,
            job.id,
            result.wep,
            result.ept,
            result.is_pass,
        )
        return result

    @classmethod
    def _resolve_framework(cls, job: Job) -> QualityFramework | None:
        """
        Prefer job-specific framework; otherwise fallback to client's default and persist it.
        """
        if job.quality_framework_id:
            return job.quality_framework

        client = getattr(getattr(job.project, "client", None), "client", None)
        if not client:
            return None

        framework = (
            QualityFramework.objects.filter(
                client=client,
                is_active=True,
            )
            .order_by("-is_default", "-updated_at")
            .first()
        )

        if framework:
            Job.objects.filter(id=job.id).update(quality_framework=framework)
            job.quality_framework = framework

        return framework

    @classmethod
    def _get_queryset(cls, job: Job, config: Dict) -> QuerySet:
        """Build queryset with consistent filters per stage."""
        qs = config["model"].objects.filter(job=job)
        if config.get("status_field") and config.get("status_value"):
            qs = qs.filter(**{config["status_field"]: config["status_value"]})
        if hasattr(config["model"], "is_deleted"):
            qs = qs.filter(is_deleted=False)
        if config.get("select_related"):
            qs = qs.select_related(*config["select_related"])
        return qs

    @classmethod
    def _calculate_error_breakdown(cls, job: Job, stage: str, queryset: QuerySet) -> Dict:
        """
        Calculate error breakdown for a stage.

        Error counting logic varies by stage:
        - ai_processing: All AI-found errors
        - reviewer_1: Per-error action_N fields used (accept/edit = confirmed, reject = resolved).
                      Handles mixed decisions within a single segment correctly.
        - translator: Inherited from reviewer_1 (no recalculation)
        - reviewer_2: Errors from rejected segments (R2 disagrees with Translator = error stands)
        - arbitrator: Errors from accepted segments (Arb agrees with R2 = error stands)
        """
        breakdown = {
            "total_from_previous": 0,
            "accepted": 0,
            "resolved": 0,
            "remaining": 0,
        }

        # For ai_processing, there's no previous stage
        if stage == "ai_processing":
            # Count all errors from AI processing
            total_errors = 0
            for record in queryset.iterator():
                for idx in range(1, 4):
                    severity = cls._get_severity(record, idx)
                    if severity:
                        total_errors += 1
            breakdown["total_from_previous"] = total_errors
            breakdown["accepted"] = total_errors  # All AI errors are "accepted" initially
            breakdown["remaining"] = total_errors
            return breakdown

        # Get previous stage's remaining errors
        stage_precedence = {
            "reviewer_1": "ai_processing",
            "translator": "reviewer_1",
            "reviewer_2": "translator",
            "arbitrator": "reviewer_2",
        }
        previous_stage = stage_precedence.get(stage)
        if previous_stage:
            try:
                prev_result = QualityResult.objects.get(job=job, stage=previous_stage)
                if prev_result.details and prev_result.details.get("error_breakdown"):
                    breakdown["total_from_previous"] = prev_result.details["error_breakdown"].get("remaining", 0)
                else:
                    # Fallback: use total_errors from previous stage
                    breakdown["total_from_previous"] = prev_result.details.get("total_errors", 0) if prev_result.details else 0
            except QualityResult.DoesNotExist:
                breakdown["total_from_previous"] = 0

        # Count errors by action type - logic varies by stage
        accepted_errors = 0
        resolved_errors = 0

        # For reviewer_2 and arbitrator, walk the full review chain to include
        # translator-agreed errors (which have no R2/Arbitrator records).
        if stage in ("reviewer_2", "arbitrator"):
            accepted_errors, resolved_errors = cls._calculate_combined_error_breakdown(job, stage)
        else:
            for record in queryset.iterator():
                if hasattr(record, "action"):
                    action = getattr(record, "action", None)

                    # Reviewer 1 stage: use per-error action_N fields for precise counting
                    if stage == "reviewer_1":
                        for idx in range(1, 4):
                            severity = cls._get_severity(record, idx)
                            if not severity:
                                continue
                            per_action = getattr(record, f'action_{idx}', 'pending')
                            if per_action in ('accept', 'edit'):
                                accepted_errors += 1
                            elif per_action == 'reject':
                                resolved_errors += 1
                        continue

                    # Count errors in this segment (for other stages)
                    segment_errors = 0
                    for idx in range(1, 4):
                        severity = cls._get_severity(record, idx)
                        if severity:
                            segment_errors += 1

                    # Translator stage: inherits from R1
                    if stage == "translator":
                        if action == "accept":
                            accepted_errors += segment_errors
                        else:
                            resolved_errors += segment_errors

                    else:
                        # Default: accept = error
                        if action == "accept":
                            accepted_errors += segment_errors
                        elif action in ["edit", "reject"]:
                            resolved_errors += segment_errors
                else:
                    # If no action field, treat as accepted (for ai_processing)
                    segment_errors = 0
                    for idx in range(1, 4):
                        severity = cls._get_severity(record, idx)
                        if severity:
                            segment_errors += 1
                    accepted_errors += segment_errors

        breakdown["accepted"] = accepted_errors
        breakdown["resolved"] = resolved_errors
        breakdown["remaining"] = accepted_errors  # Remaining = accepted (carry forward)

        return breakdown

    @classmethod
    def _calculate_combined_error_breakdown(cls, job: Job, stage: str) -> Tuple[int, int]:
        """
        Walk the full review chain for reviewer_2/arbitrator to count accepted
        and resolved errors (including translator-agreed errors).

        Returns (accepted_errors, resolved_errors).
        """
        accepted_errors = 0
        resolved_errors = 0

        first_reviews = FirstReview.objects.filter(job=job, is_deleted=False)

        translations_by_fr: dict = {}
        for t in Translation.objects.filter(job=job, is_deleted=False):
            if t.first_review_id:
                translations_by_fr[t.first_review_id] = t

        reviewer2_by_trans: dict = {}
        if stage in ("reviewer_2", "arbitrator"):
            for r2 in Reviewer2.objects.filter(
                translation__first_review__job=job, is_deleted=False
            ):
                if r2.translation_id:
                    reviewer2_by_trans[r2.translation_id] = r2

        arbitrator_by_r2: dict = {}
        if stage == "arbitrator":
            for arb in Arbitrator.objects.filter(job=job, is_deleted=False):
                if arb.reviewer2_review_id:
                    arbitrator_by_r2[arb.reviewer2_review_id] = arb

        for fr in first_reviews:
            translation = translations_by_fr.get(fr.id)
            r2_record = reviewer2_by_trans.get(translation.id) if translation else None
            arb_record = arbitrator_by_r2.get(r2_record.id) if r2_record else None

            for idx in range(1, 4):
                fr_action = getattr(fr, f"action_{idx}", "pending")
                if fr_action == "reject":
                    resolved_errors += 1
                    continue
                if fr_action not in ("accept", "edit"):
                    if getattr(fr, "action", "pending") not in ("accept", "edit"):
                        continue

                severity = cls._get_severity(fr, idx)
                if not severity:
                    continue

                t_action = "pending"
                if translation:
                    t_action = getattr(translation, f"action_{idx}", "pending")
                    if t_action == "pending":
                        t_action = getattr(translation, "action", "pending")

                if t_action == "accept":
                    # Translator agreed → confirmed
                    accepted_errors += 1
                elif t_action == "reject":
                    r2_action = "pending"
                    if r2_record:
                        r2_action = getattr(r2_record, f"action_{idx}", "pending")
                        if r2_action == "pending":
                            r2_action = getattr(r2_record, "action", "pending")

                    if stage == "reviewer_2":
                        if r2_action in ("reject", "edit"):
                            accepted_errors += 1
                        elif r2_action == "accept":
                            resolved_errors += 1
                    elif stage == "arbitrator":
                        if r2_action in ("reject", "edit"):
                            arb_action = "pending"
                            if arb_record:
                                arb_action = getattr(arb_record, f"action_{idx}", "pending")
                                if arb_action == "pending":
                                    arb_action = getattr(arb_record, "action", "pending")
                            if arb_action in ("accept", "edit"):
                                accepted_errors += 1
                            elif arb_action == "reject":
                                resolved_errors += 1
                        elif r2_action == "accept":
                            resolved_errors += 1

        return accepted_errors, resolved_errors

    @classmethod
    def _aggregate_severities(cls, queryset, stage: str = None) -> Tuple[Counter, int]:
        """
        Count severities for up to 3 errors per record.

        Error counting logic varies by stage:
        - ai_processing: Count all errors found by AI
        - reviewer_1: Count errors using per-error action_N fields (accept/edit = confirmed error)
                      A segment qualifies if ANY per-error action is 'accept' or 'edit'.
                      Only the individual errors with action_N in ('accept', 'edit') are counted.
                      This handles mixed decisions (e.g., error_1=accept, error_2=reject).
        - translator: NO recalculation - score inherited from reviewer_1

        NOTE: reviewer_2 and arbitrator use _aggregate_combined_severities instead.
        """
        counts: Counter = Counter()
        total_segments = 0

        for record in queryset.iterator():
            # reviewer_1 uses per-error action_N fields for precise counting
            if stage == "reviewer_1":
                # Check if ANY per-error action is confirmed (accept/edit)
                has_confirmed = any(
                    getattr(record, f'action_{idx}', 'pending') in ('accept', 'edit')
                    for idx in range(1, 4)
                )
                if not has_confirmed:
                    continue  # Segment has no confirmed errors at all

                total_segments += 1
                for idx in range(1, 4):
                    per_action = getattr(record, f'action_{idx}', 'pending')
                    if per_action in ('accept', 'edit'):
                        severity = cls._get_severity(record, idx)
                        if severity:
                            key = severity.strip().lower()
                            counts[key] += 1
                continue  # Per-error counting done; skip general counting below

            # For translator stage, filter based on segment-level action
            # NOTE: reviewer_2 and arbitrator are handled by _aggregate_combined_severities
            if stage and stage != "ai_processing":
                if hasattr(record, "action"):
                    action = getattr(record, "action", None)

                    if stage == "translator":
                        if action != "accept":
                            continue
                        if hasattr(record, "first_review"):
                            first_review = getattr(record, "first_review", None)
                            if first_review and hasattr(first_review, "action"):
                                if first_review.action != "accept":
                                    continue

                    else:
                        # Default: count errors from accepted segments
                        if action != "accept":
                            continue

            total_segments += 1
            for idx in range(1, 4):
                severity = cls._get_severity(record, idx)
                if severity:
                    key = severity.strip().lower()
                    counts[key] += 1

        return counts, total_segments

    @classmethod
    def _aggregate_combined_severities(cls, job, stage: str) -> Tuple[Counter, int]:
        """
        Count errors for reviewer_2 and arbitrator stages by walking the full
        review chain.  These stages must include ALL confirmed errors, not just
        those in their own model records.

        A confirmed error is one that survived through all stages up to and
        including the current one:

        reviewer_2 total =
            translator-agreed errors (translator action_N == accept)
          + R2-confirmed disputed errors (R2 action_N in reject/edit)

        arbitrator total =
            translator-agreed errors
          + arbitrator-confirmed errors (arb action_N in accept/edit)
        """
        counts: Counter = Counter()
        total_segments = 0

        first_reviews = FirstReview.objects.filter(
            job=job, is_deleted=False
        )

        # Build look-ups keyed by parent FK
        translations_by_fr: dict = {}
        for t in Translation.objects.filter(job=job, is_deleted=False):
            if t.first_review_id:
                translations_by_fr[t.first_review_id] = t

        reviewer2_by_trans: dict = {}
        if stage in ("reviewer_2", "arbitrator"):
            for r2 in Reviewer2.objects.filter(
                translation__first_review__job=job, is_deleted=False
            ):
                if r2.translation_id:
                    reviewer2_by_trans[r2.translation_id] = r2

        arbitrator_by_r2: dict = {}
        if stage == "arbitrator":
            for arb in Arbitrator.objects.filter(job=job, is_deleted=False):
                if arb.reviewer2_review_id:
                    arbitrator_by_r2[arb.reviewer2_review_id] = arb

        for fr in first_reviews:
            segment_counted = False
            translation = translations_by_fr.get(fr.id)
            r2_record = reviewer2_by_trans.get(translation.id) if translation else None
            arb_record = arbitrator_by_r2.get(r2_record.id) if r2_record else None

            for idx in range(1, 4):
                # --- Was this error confirmed by reviewer 1? ---
                fr_action = getattr(fr, f"action_{idx}", "pending")
                if fr_action == "reject":
                    continue
                if fr_action not in ("accept", "edit"):
                    # per-error not set → segment-level fallback
                    if getattr(fr, "action", "pending") not in ("accept", "edit"):
                        continue

                severity = cls._get_severity(fr, idx)
                if not severity:
                    continue

                # --- Translator decision ---
                t_action = "pending"
                if translation:
                    t_action = getattr(translation, f"action_{idx}", "pending")
                    if t_action == "pending":
                        t_action = getattr(translation, "action", "pending")

                if t_action == "accept":
                    # Translator agreed → confirmed error at all downstream stages
                    key = severity.strip().lower()
                    counts[key] += 1
                    segment_counted = True

                elif t_action == "reject":
                    # Translator disagreed → check downstream
                    r2_action = "pending"
                    if r2_record:
                        r2_action = getattr(r2_record, f"action_{idx}", "pending")
                        if r2_action == "pending":
                            r2_action = getattr(r2_record, "action", "pending")

                    if stage == "reviewer_2":
                        if r2_action in ("reject", "edit"):
                            # R2 held reviewer1 decision → IS an error
                            r2_sev = cls._get_severity(r2_record, idx) if r2_record else None
                            key = ((r2_sev or severity).strip().lower())
                            counts[key] += 1
                            segment_counted = True
                        # r2 accept → sided with translator → NOT an error

                    elif stage == "arbitrator":
                        if r2_action in ("reject", "edit"):
                            # Went to arbitrator
                            arb_action = "pending"
                            if arb_record:
                                arb_action = getattr(arb_record, f"action_{idx}", "pending")
                                if arb_action == "pending":
                                    arb_action = getattr(arb_record, "action", "pending")

                            if arb_action in ("accept", "edit"):
                                # Arb confirmed → IS an error
                                arb_sev = cls._get_severity(arb_record, idx) if arb_record else None
                                key = ((arb_sev or severity).strip().lower())
                                counts[key] += 1
                                segment_counted = True
                            # arb reject → sided with translator → NOT an error
                        # r2 accept → resolved, NOT an error

            if segment_counted:
                total_segments += 1

        return counts, total_segments

    @staticmethod
    def _get_severity(record, index: int):
        method_name = f"get_final_error_{index}_severity"
        if hasattr(record, method_name):
            return getattr(record, method_name)()
        attr_name = f"error_{index}_severity"
        return getattr(record, attr_name, None)

    @staticmethod
    def _calculate_wep(severity_counts: Dict[str, int], framework: QualityFramework):
        weights = {k.lower(): v for k, v in (framework.severity_weights or {}).items()}
        return sum(
            weights.get(sev, 0) * count for sev, count in severity_counts.items()
        )

    @staticmethod
    def _calculate_ept(
        wep: float,
        normalization_type: str,
        normalization_factor: int,
        total_words: int,
        total_segments: int,
    ) -> float:
        factor = normalization_factor or 1
        baseline = 1.0

        if normalization_type == "per_1000_words":
            baseline = (total_words / factor) if total_words else 1.0
        elif normalization_type == "per_100_segments":
            baseline = (total_segments / factor) if total_segments else 1.0

        if baseline <= 0:
            baseline = 1.0

        return wep / baseline if baseline else wep

    @staticmethod
    def _calculate_score_percent(
        framework: QualityFramework, ept: float
    ) -> float | None:
        """
        Calculate score percentage.

        Linear zone (ept ≤ max_ept):
            Score% = 100 - ((100 - P) / T) × EPT
            → 100% at ept=0, P% at ept=T (pass/fail boundary)

        Hyperbolic zone (ept > max_ept, pass_threshold > 0):
            Score% = P × T / EPT
            → Proportional decay toward 0 as errors worsen; never hard-clamps
              to 0% for files that are merely bad (not literally all-errors).

        Where P = pass_threshold, T = max_ept.
        """
        if framework.scoring_model != "PERCENTAGE":
            logger.debug(
                "Score percent not calculated: scoring_model is '%s', expected 'PERCENTAGE'",
                framework.scoring_model,
            )
            return None
        if not framework.max_ept or framework.max_ept <= 0:
            logger.debug(
                "Score percent not calculated: max_ept is %s (must be > 0)",
                framework.max_ept,
            )
            return None

        pass_threshold = framework.pass_threshold or 0.0
        max_ept = framework.max_ept
        spread = max(0.0, 100.0 - pass_threshold)
        slope = spread / max_ept if max_ept else 0

        score = 100.0 - (slope * ept)

        # When the linear formula would produce a negative score (EPT well beyond
        # max_ept) and pass_threshold > 0, switch to hyperbolic decay so that
        # genuinely poor files still receive a proportional non-zero score instead
        # of all collapsing to 0%.  Files with pass_threshold=0 correctly stay at 0.
        if score < 0 and pass_threshold > 0 and ept > 0:
            score = pass_threshold * max_ept / ept

        final_score = max(0.0, min(100.0, score))

        logger.debug(
            "Score percent calculated: ept=%.4f, pass_threshold=%.2f, max_ept=%.4f, spread=%.2f, slope=%.4f, score=%.2f",
            ept,
            pass_threshold,
            max_ept,
            spread,
            slope,
            final_score,
        )

        return final_score

    @staticmethod
    def _calculate_pass(
        framework: QualityFramework, ept: float, score_percent: float | None
    ) -> bool:
        if framework.max_ept:
            return ept <= framework.max_ept
        if framework.scoring_model == "PERCENTAGE" and score_percent is not None:
            return score_percent >= (framework.pass_threshold or 0.0)
        return True
