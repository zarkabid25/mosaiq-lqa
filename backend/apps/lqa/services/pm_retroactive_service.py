"""
Score Recalculation Service
Handles recalculating scores and downstream effects when segment decisions change
"""

import logging
from typing import Dict, Any, Optional, List
from django.db import transaction
from django.utils import timezone

from apps.jobs.models import Job
from apps.lqa.models import (
    AIProcessingResult,
    FirstReview,
    Translation,
    Reviewer2,
    Arbitrator,
)
from apps.quality.services import QualityScoringService

logger = logging.getLogger(__name__)


class ScoreRecalculationService:
    """
    Service to handle score recalculation when segment decisions change.
    
    Called automatically when:
    - A user updates an existing segment decision
    - PM makes retroactive changes
    
    The service:
    1. Recalculates the score for the affected stage
    2. Cascades the effect to all downstream stages
    """
    
    # Stage order for cascading
    STAGE_ORDER = ["reviewer_1", "translator", "reviewer_2", "arbitrator"]
    
    @classmethod
    def recalculate_from_first_review(cls, job: Job, old_action: str = None, new_action: str = None) -> Dict[str, Any]:
        """
        Recalculate scores starting from FirstReview (Reviewer 1) stage.
        Called when a FirstReview segment is updated.
        
        Args:
            job: Job instance
            old_action: Previous action (for logging)
            new_action: New action (for logging)
            
        Returns:
            Dict with recalculated scores for each affected stage
        """
        logger.info(
            f"Recalculating scores for job {job.id} from reviewer_1 stage "
            f"(action changed: {old_action} -> {new_action})"
        )
        return cls._recalculate_from_stage(job, "reviewer_1")
    
    @classmethod
    def recalculate_from_translation(cls, job: Job, old_action: str = None, new_action: str = None) -> Dict[str, Any]:
        """
        Recalculate scores starting from Translation stage.
        Note: Translator stage inherits score from R1, so we only recalculate downstream.
        
        Args:
            job: Job instance
            old_action: Previous action (for logging)
            new_action: New action (for logging)
            
        Returns:
            Dict with recalculated scores for each affected stage
        """
        logger.info(
            f"Recalculating scores for job {job.id} from reviewer_2 stage "
            f"(translation action changed: {old_action} -> {new_action})"
        )
        # Translator stage doesn't recalculate score (inherits from R1)
        # Start recalculation from reviewer_2
        return cls._recalculate_from_stage(job, "reviewer_2")
    
    @classmethod
    def recalculate_from_reviewer2(cls, job: Job, old_action: str = None, new_action: str = None) -> Dict[str, Any]:
        """
        Recalculate scores starting from Reviewer2 stage.
        
        Args:
            job: Job instance
            old_action: Previous action (for logging)
            new_action: New action (for logging)
            
        Returns:
            Dict with recalculated scores for each affected stage
        """
        logger.info(
            f"Recalculating scores for job {job.id} from reviewer_2 stage "
            f"(action changed: {old_action} -> {new_action})"
        )
        return cls._recalculate_from_stage(job, "reviewer_2")
    
    @classmethod
    def recalculate_from_arbitrator(cls, job: Job, old_action: str = None, new_action: str = None) -> Dict[str, Any]:
        """
        Recalculate scores for Arbitrator stage.
        
        Args:
            job: Job instance
            old_action: Previous action (for logging)
            new_action: New action (for logging)
            
        Returns:
            Dict with recalculated scores
        """
        logger.info(
            f"Recalculating scores for job {job.id} for arbitrator stage "
            f"(action changed: {old_action} -> {new_action})"
        )
        return cls._recalculate_from_stage(job, "arbitrator")
    
    @classmethod
    def _recalculate_from_stage(cls, job: Job, start_stage: str) -> Dict[str, Any]:
        """
        Recalculate scores from a given stage and all downstream stages.
        
        Args:
            job: Job instance
            start_stage: Stage to start recalculating from
            
        Returns:
            Dict with recalculated scores for each stage
        """
        scores = {}
        
        # Find the starting index
        try:
            start_idx = cls.STAGE_ORDER.index(start_stage)
        except ValueError:
            logger.warning(f"Unknown stage: {start_stage}")
            return scores
        
        # Recalculate from start_stage onwards
        for stage in cls.STAGE_ORDER[start_idx:]:
            try:
                # Translator stage inherits from reviewer_1, don't recalculate
                if stage == "translator":
                    result = QualityScoringService.copy_score_from_previous_stage(job, stage)
                    if result:
                        scores[stage] = {
                            "wep": float(result.wep) if result.wep else None,
                            "ept": float(result.ept) if result.ept else None,
                            "score_percent": float(result.score_percent) if result.score_percent else None,
                            "is_pass": result.is_pass,
                            "inherited": True,
                        }
                else:
                    result = QualityScoringService.calculate_for_stage(job, stage)
                    if result:
                        scores[stage] = {
                            "wep": float(result.wep) if result.wep else None,
                            "ept": float(result.ept) if result.ept else None,
                            "score_percent": float(result.score_percent) if result.score_percent else None,
                            "is_pass": result.is_pass,
                            "inherited": False,
                        }
                        
                logger.info(f"Recalculated score for job {job.id} stage '{stage}': {scores.get(stage)}")
                
            except Exception as e:
                logger.error(f"Error recalculating score for stage {stage}: {str(e)}")
                scores[stage] = {"error": str(e)}
        
        return scores

