"""
Integrated Style Guide Service
Handles integration with LQA workflow and combines style guide and term base functionality
"""

import logging
from typing import Dict, Any, Optional, List
from django.db import transaction
from apps.style_guide.services.style_guide_manager import StyleGuideManager
from apps.term_base.services.term_base_manager import TermBaseManager
from apps.jobs.models import Job
from apps.languages.models import Language

logger = logging.getLogger(__name__)


class IntegratedStyleGuideService:
    """
    Integrated service that combines style guide and term base functionality
    for LQA processing, similar to the main.py workflow.
    """

    def __init__(self):
        self.style_guide_manager = StyleGuideManager()
        self.term_base_manager = TermBaseManager()

    def process_job_with_style_guide_and_term_base(self, job_id: int) -> Dict[str, Any]:
        """
        Process a job using both style guide and term base configurations.
        This mimics the workflow from the main.py file.

        Parameters
        ----------
        job_id : int
            Job ID to process

        Returns
        -------
        Dict containing processing results
        """
        try:
            job = Job.objects.get(id=job_id)

            # Get style guide content
            style_guide_content = (
                self.style_guide_manager.create_style_guide_content_for_ai_processing(
                    job_id
                )
            )

            # Get term base data
            term_base_data = self.term_base_manager.create_dataframe_for_ai_processing(
                job_id
            )

            # Combine both for LQA processing
            combined_data = self._combine_style_guide_and_term_base(
                style_guide_content, term_base_data, job
            )

            return {
                "success": True,
                "job_id": job_id,
                "style_guide_enabled": style_guide_content is not None,
                "term_base_enabled": term_base_data is not None,
                "combined_data": combined_data,
            }

        except Exception as e:
            logger.error(
                f"Error processing job with style guide and term base: {str(e)}"
            )
            return {"success": False, "error": str(e)}

    def _combine_style_guide_and_term_base(
        self,
        style_guide_content: Optional[str],
        term_base_data: Optional[Any],
        job: Job,
    ) -> Dict[str, Any]:
        """
        Combine style guide and term base data for LQA processing.

        Parameters
        ----------
        style_guide_content : str, optional
            Style guide content string
        term_base_data : Any, optional
            Term base data (DataFrame or similar)
        job : Job
            Job object

        Returns
        -------
        Dict containing combined data
        """
        combined_data = {
            "source_language": job.source_language.code,
            "target_language": job.target_language.code,
            "style_guide_content": style_guide_content,
            "term_base_matches": [],
            "processing_config": {},
        }

        # Add style guide configuration
        if hasattr(job, "style_guide_config") and job.style_guide_config:
            sg_config = job.style_guide_config
            combined_data["processing_config"]["style_guide"] = {
                "match_threshold": sg_config.match_threshold,
                "min_len_fuzzy": sg_config.min_len_fuzzy,
                "is_active": sg_config.is_active,
            }

        # Add term base configuration
        if hasattr(job, "term_base_config") and job.term_base_config:
            tb_config = job.term_base_config
            combined_data["processing_config"]["term_base"] = {
                "match_threshold": tb_config.match_threshold,
                "min_len_fuzzy": tb_config.min_len_fuzzy,
                "is_active": tb_config.is_active,
            }

        # Process term base data if available
        if term_base_data is not None:
            combined_data["term_base_matches"] = self._extract_term_base_matches(
                term_base_data
            )

        return combined_data

    def _extract_term_base_matches(self, term_base_data: Any) -> List[Dict[str, Any]]:
        """
        Extract term base matches from the data.

        Parameters
        ----------
        term_base_data : Any
            Term base data (DataFrame or similar)

        Returns
        -------
        List of term base matches
        """
        matches = []

        try:
            # If it's a pandas DataFrame
            if hasattr(term_base_data, "to_dict"):
                # Convert DataFrame to list of dictionaries
                matches = term_base_data.to_dict("records")
            elif isinstance(term_base_data, list):
                matches = term_base_data
            elif isinstance(term_base_data, dict):
                matches = [term_base_data]

        except Exception as e:
            logger.warning(f"Error extracting term base matches: {str(e)}")
            matches = []

        return matches

    def get_style_guide_for_ai_prompt(self, job_id: int) -> Optional[str]:
        """
        Get formatted style guide content for AI prompt generation.
        This mimics the style guide loading in main.py.

        Parameters
        ----------
        job_id : int
            Job ID

        Returns
        -------
        Formatted style guide content string or None
        """
        try:
            style_guide_content = (
                self.style_guide_manager.create_style_guide_content_for_ai_processing(
                    job_id
                )
            )

            if style_guide_content:
                # Format for AI prompt (similar to main.py)
                formatted_content = f"""
Style Guide Guidelines:
{style_guide_content}

Please apply these guidelines when reviewing the translation.
"""
                return formatted_content

            return None

        except Exception as e:
            logger.error(f"Error getting style guide for AI prompt: {str(e)}")
            return None

    def get_term_base_matches_for_segment(
        self, source_text: str, job_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get term base matches for a specific source text segment.
        This mimics the term base matching in main.py.

        Parameters
        ----------
        source_text : str
            Source text to find matches for
        job_id : int
            Job ID

        Returns
        -------
        List of term base matches
        """
        try:
            job = Job.objects.get(id=job_id)

            # Check if job has term base configuration
            if not hasattr(job, "term_base_config") or not job.term_base_config:
                return []

            tb_config = job.term_base_config

            if not tb_config.is_processing_enabled:
                return []

            # Get term base entries
            from apps.term_base.models import TermBaseEntry

            entries = TermBaseEntry.objects.filter(
                term_base=tb_config.term_base, is_active=True
            ).order_by("-frequency", "-priority")

            # Simple matching (can be enhanced with fuzzy matching)
            matches = []
            for entry in entries:
                if entry.source_term.lower() in source_text.lower():
                    matches.append(
                        {
                            "source_term": entry.source_term,
                            "target_term": entry.target_term,
                            "frequency": entry.frequency,
                            "priority": entry.priority,
                            "context": entry.context,
                        }
                    )

            return matches

        except Exception as e:
            logger.error(f"Error getting term base matches: {str(e)}")
            return []

    def create_complete_lqa_prompt(
        self, source_text: str, target_text: str, job_id: int
    ) -> Dict[str, Any]:
        """
        Create a complete LQA prompt with style guide and term base information.
        This combines all the elements needed for LQA processing.

        Parameters
        ----------
        source_text : str
            Source text
        target_text : str
            Target text
        job_id : int
            Job ID

        Returns
        -------
        Dict containing complete prompt data
        """
        try:
            job = Job.objects.get(id=job_id)

            # Get style guide content
            style_guide_content = self.get_style_guide_for_ai_prompt(job_id)

            # Get term base matches
            term_base_matches = self.get_term_base_matches_for_segment(
                source_text, job_id
            )

            # Build the complete prompt
            prompt_data = {
                "source_text": source_text,
                "target_text": target_text,
                "source_language": job.source_language.code,
                "target_language": job.target_language.code,
                "style_guide_content": style_guide_content,
                "term_base_matches": term_base_matches,
                "processing_instructions": self._get_processing_instructions(job),
            }

            return prompt_data

        except Exception as e:
            logger.error(f"Error creating complete LQA prompt: {str(e)}")
            return {"error": str(e)}

    def _get_processing_instructions(self, job: Job) -> Dict[str, Any]:
        """
        Get processing instructions based on job configuration.

        Parameters
        ----------
        job : Job
            Job object

        Returns
        -------
        Dict containing processing instructions
        """
        instructions = {
            "style_guide_enabled": False,
            "term_base_enabled": False,
            "match_threshold": 85,
            "min_len_fuzzy": 5,
        }

        # Style guide instructions
        if hasattr(job, "style_guide_config") and job.style_guide_config:
            sg_config = job.style_guide_config
            instructions["style_guide_enabled"] = sg_config.is_processing_enabled
            if sg_config.is_processing_enabled:
                instructions["style_guide_match_threshold"] = sg_config.match_threshold
                instructions["style_guide_min_len_fuzzy"] = sg_config.min_len_fuzzy

        # Term base instructions
        if hasattr(job, "term_base_config") and job.term_base_config:
            tb_config = job.term_base_config
            instructions["term_base_enabled"] = tb_config.is_processing_enabled
            if tb_config.is_processing_enabled:
                instructions["term_base_match_threshold"] = tb_config.match_threshold
                instructions["term_base_min_len_fuzzy"] = tb_config.min_len_fuzzy

        return instructions
