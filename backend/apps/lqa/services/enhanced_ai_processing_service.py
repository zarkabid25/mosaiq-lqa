"""
Enhanced AI Processing Service with Term Base Integration
Integrates term base matching with AI processing for comprehensive LQA
"""

import logging
import asyncio
import time
from typing import Dict, List, Optional, Tuple, Any
from django.utils import timezone
from django.db import transaction
from tenacity import retry, stop_after_attempt, wait_exponential

from apps.lqa.models import LQASegment, LQAAIResult, LQASession, LQALog, LQATermMatch
from apps.lqa.services.prompt_service import PromptService
from apps.lqa.services.lqa_term_base_service import LQATermBaseService
from apps.lqa.llm.base_provider import BaseLLMProvider
from apps.jobs.models import Job

logger = logging.getLogger(__name__)


class EnhancedAIProcessingService:
    """
    Enhanced service for AI processing with term base integration
    """

    def __init__(self):
        self.term_base_service = LQATermBaseService()
        self.prompt_service = PromptService()

    async def process_job_with_term_base_ai(
        self,
        job: Job,
        session: LQASession,
        term_base_file=None,
        existing_term_base_id: int = None,
        match_threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> Dict[str, Any]:
        """
        Process job with integrated term base matching and AI analysis

        Args:
            job: Job instance
            session: LQA session instance
            term_base_file: Optional new term base file
            existing_term_base_id: Optional existing term base ID
            match_threshold: Term base matching threshold
            min_len_fuzzy: Minimum length for fuzzy matching

        Returns:
            Dict with processing results
        """
        try:
            # Update session status
            session.status = "processing"
            session.started_at = timezone.now()
            session.save()

            # Step 1: Apply term base matching
            tb_result = await self._apply_term_base_matching(
                job=job,
                session=session,
                term_base_file=term_base_file,
                existing_term_base_id=existing_term_base_id,
                match_threshold=match_threshold,
                min_len_fuzzy=min_len_fuzzy,
            )

            if not tb_result["success"]:
                return tb_result

            # Step 2: Process with AI-1 (Initial LQA with term base context)
            ai1_result = await self._process_with_ai1_enhanced(
                job=job, session=session, term_matches=tb_result["term_matches"]
            )

            if not ai1_result["success"]:
                return ai1_result

            # Step 3: Process with AI-2 (Review with term base validation)
            ai2_result = await self._process_with_ai2_enhanced(
                job=job, session=session, term_matches=tb_result["term_matches"]
            )

            if not ai2_result["success"]:
                return ai2_result

            # Step 4: Generate final results with term base analysis
            final_result = await self._generate_final_results_enhanced(
                session=session, term_matches=tb_result["term_matches"]
            )

            return {
                "success": True,
                "term_base_matches": tb_result["term_matches"],
                "ai1_results": ai1_result["results"],
                "ai2_results": ai2_result["results"],
                "final_results": final_result,
                "message": "Successfully completed enhanced LQA processing",
            }

        except Exception as e:
            logger.error(f"Error in enhanced AI processing: {str(e)}")
            session.status = "failed"
            session.save()
            return {
                "success": False,
                "error": f"Enhanced AI processing failed: {str(e)}",
            }

    async def _apply_term_base_matching(
        self,
        job: Job,
        session: LQASession,
        term_base_file=None,
        existing_term_base_id: int = None,
        match_threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> Dict[str, Any]:
        """Apply term base matching to job segments"""
        try:
            # Get segments for processing
            segments = job.segments.all().order_by("segment_order")

            # Apply term base matching using existing service
            tb_result = self.term_base_service.process_lqa_with_term_base(
                job_id=job.id,
                translation_file=None,  # We'll use segments directly
                term_base_file=term_base_file,
                existing_term_base_id=existing_term_base_id,
                source_language_code=(
                    job.source_language.code if job.source_language else "en"
                ),
                target_language_code=(
                    job.target_language.code if job.target_language else "es"
                ),
                match_threshold=match_threshold,
                min_len_fuzzy=min_len_fuzzy,
            )

            if not tb_result["success"]:
                return tb_result

            # Store term matches in database
            term_matches = await self._store_term_matches(
                segments, tb_result["tb_matches_result"]
            )

            return {
                "success": True,
                "term_matches": term_matches,
                "tb_result": tb_result,
            }

        except Exception as e:
            logger.error(f"Error applying term base matching: {str(e)}")
            return {"success": False, "error": f"Term base matching failed: {str(e)}"}

    async def _store_term_matches(
        self, segments, tb_matches_result: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Store term matches in database"""
        term_matches = []

        for segment_data in tb_matches_result.get("detailed_results", []):
            segment = segments.filter(segment_order=segment_data["segment_id"]).first()
            if not segment:
                continue

            # Store matches for this segment
            for match in segment_data.get("matches", []):
                term_match = LQATermMatch.objects.create(
                    segment=segment,
                    source_term=match["source_term"],
                    target_term=match["target_term"],
                    match_score=match["score"],
                    match_type="exact" if match["score"] == 100 else "fuzzy",
                )
                term_matches.append(
                    {
                        "segment_id": segment.segment_id,
                        "source_term": match["source_term"],
                        "target_term": match["target_term"],
                        "score": match["score"],
                        "match_type": "exact" if match["score"] == 100 else "fuzzy",
                    }
                )

        return term_matches

    async def _process_with_ai1_enhanced(
        self, job: Job, session: LQASession, term_matches: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Process with AI-1 enhanced with term base context"""
        try:
            segments = job.segments.all().order_by("segment_order")
            processed_count = 0
            results = []

            for segment in segments:
                # Get term matches for this segment
                segment_term_matches = [
                    tm for tm in term_matches if tm["segment_id"] == segment.segment_id
                ]

                # Process with AI-1
                result = await self._process_segment_with_ai1_enhanced(
                    segment=segment, job=job, term_matches=segment_term_matches
                )

                if result["success"]:
                    processed_count += 1
                    results.append(result)

                    # Update session progress
                    session.processed_segments = processed_count
                    session.progress_percentage = int(
                        (processed_count / session.total_segments) * 50
                    )
                    session.save()

            return {
                "success": True,
                "processed_count": processed_count,
                "results": results,
            }

        except Exception as e:
            logger.error(f"Error in AI-1 enhanced processing: {str(e)}")
            return {"success": False, "error": f"AI-1 processing failed: {str(e)}"}

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def _process_segment_with_ai1_enhanced(
        self, segment: LQASegment, job: Job, term_matches: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Process single segment with AI-1 enhanced with term base context"""
        try:
            start_time = time.time()

            # Get language codes
            source_lang = job.source_language.code if job.source_language else "en"
            target_lang = job.target_language.code if job.target_language else "es"

            # Format term base context
            term_base_context = self._format_term_base_context(term_matches)

            # Get style guide content
            style_guide = await self._get_style_guide_content(job)

            # Format enhanced prompt for AI-1
            prompt_data = await self._format_enhanced_agent_1_prompt(
                source_text=segment.source_text,
                target_text=segment.target_text,
                source_lang=source_lang,
                target_lang=target_lang,
                style_guide=style_guide,
                term_base_context=term_base_context,
            )

            # Call AI model (placeholder for actual implementation)
            ai_response = await self._call_ai_model(prompt_data, "agent1", job)

            # Create AI result
            processing_time = time.time() - start_time

            ai_result = LQAAIResult.objects.create(
                segment=segment,
                agent_type="agent1",
                edited_target=ai_response.get("edited_target", segment.target_text),
                rationale=ai_response.get("rationale", ""),
                error_1_category=ai_response.get("error_1_category", ""),
                error_1_severity=ai_response.get("error_1_severity", ""),
                error_1_description=ai_response.get("error_1_description", ""),
                error_2_category=ai_response.get("error_2_category", ""),
                error_2_severity=ai_response.get("error_2_severity", ""),
                error_2_description=ai_response.get("error_2_description", ""),
                error_3_category=ai_response.get("error_3_category", ""),
                error_3_severity=ai_response.get("error_3_severity", ""),
                error_3_description=ai_response.get("error_3_description", ""),
                model_used=job.ai_model.name if job.ai_model else "enhanced_ai",
                processing_time=processing_time,
                tokens_used=ai_response.get("tokens_used", 0),
            )

            # Update segment status
            segment.is_processed = True
            segment.processing_status = "completed"
            segment.processed_at = timezone.now()
            segment.save()

            return {
                "success": True,
                "segment_id": segment.segment_id,
                "ai_result_id": ai_result.id,
                "processing_time": processing_time,
            }

        except Exception as e:
            logger.error(
                f"Error processing segment {segment.segment_id} with AI-1: {str(e)}"
            )
            return {"success": False, "error": str(e)}

    async def _process_with_ai2_enhanced(
        self, job: Job, session: LQASession, term_matches: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Process with AI-2 enhanced with term base validation"""
        try:
            segments = job.segments.all().order_by("segment_order")
            processed_count = 0
            results = []

            for segment in segments:
                # Get AI-1 result
                ai1_result = LQAAIResult.objects.filter(
                    segment=segment, agent_type="agent1"
                ).first()

                if not ai1_result:
                    continue

                # Get term matches for this segment
                segment_term_matches = [
                    tm for tm in term_matches if tm["segment_id"] == segment.segment_id
                ]

                # Process with AI-2
                result = await self._process_segment_with_ai2_enhanced(
                    segment=segment,
                    job=job,
                    ai1_result=ai1_result,
                    term_matches=segment_term_matches,
                )

                if result["success"]:
                    processed_count += 1
                    results.append(result)

                    # Update session progress
                    session.processed_segments = processed_count
                    session.progress_percentage = 50 + int(
                        (processed_count / session.total_segments) * 50
                    )
                    session.save()

            return {
                "success": True,
                "processed_count": processed_count,
                "results": results,
            }

        except Exception as e:
            logger.error(f"Error in AI-2 enhanced processing: {str(e)}")
            return {"success": False, "error": f"AI-2 processing failed: {str(e)}"}

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def _process_segment_with_ai2_enhanced(
        self,
        segment: LQASegment,
        job: Job,
        ai1_result: LQAAIResult,
        term_matches: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Process single segment with AI-2 enhanced with term base validation"""
        try:
            start_time = time.time()

            # Get language codes
            source_lang = job.source_language.code if job.source_language else "en"
            target_lang = job.target_language.code if job.target_language else "es"

            # Format term base context
            term_base_context = self._format_term_base_context(term_matches)

            # Get style guide content
            style_guide = await self._get_style_guide_content(job)

            # Format enhanced prompt for AI-2
            prompt_data = await self._format_enhanced_agent_2_prompt(
                source_text=segment.source_text,
                target_text=segment.target_text,
                agent_1_response=ai1_result.edited_target,
                source_lang=source_lang,
                target_lang=target_lang,
                style_guide=style_guide,
                term_base_context=term_base_context,
            )

            # Call AI model (placeholder for actual implementation)
            ai_response = await self._call_ai_model(prompt_data, "agent2", job)

            # Create AI result
            processing_time = time.time() - start_time

            ai_result = LQAAIResult.objects.create(
                segment=segment,
                agent_type="agent2",
                edited_target=ai_response.get(
                    "edited_target", ai1_result.edited_target
                ),
                rationale=ai_response.get("rationale", ""),
                error_1_category=ai_response.get("error_1_category", ""),
                error_1_severity=ai_response.get("error_1_severity", ""),
                error_1_description=ai_response.get("error_1_description", ""),
                error_2_category=ai_response.get("error_2_category", ""),
                error_2_severity=ai_response.get("error_2_severity", ""),
                error_2_description=ai_response.get("error_2_description", ""),
                error_3_category=ai_response.get("error_3_category", ""),
                error_3_severity=ai_response.get("error_3_severity", ""),
                error_3_description=ai_response.get("error_3_description", ""),
                model_used=job.ai_model.name if job.ai_model else "enhanced_ai",
                processing_time=processing_time,
                tokens_used=ai_response.get("tokens_used", 0),
            )

            return {
                "success": True,
                "segment_id": segment.segment_id,
                "ai_result_id": ai_result.id,
                "processing_time": processing_time,
            }

        except Exception as e:
            logger.error(
                f"Error processing segment {segment.segment_id} with AI-2: {str(e)}"
            )
            return {"success": False, "error": str(e)}

    def _format_term_base_context(self, term_matches: List[Dict[str, Any]]) -> str:
        """Format term base matches as context for AI prompts"""
        if not term_matches:
            return "No term base matches found."

        context_lines = ["Term Base Matches:"]
        for match in term_matches:
            context_lines.append(
                f"- Source: '{match['source_term']}' → Target: '{match['target_term']}' "
                f"(Score: {match['score']}%, Type: {match['match_type']})"
            )

        return "\n".join(context_lines)

    async def _get_style_guide_content(self, job: Job) -> str:
        """Get style guide content for the job"""
        if job.style_guide_file and job.style_guide_file.file:
            # TODO: Implement style guide file reading
            return "Style guide content would be loaded here"
        return ""

    async def _format_enhanced_agent_1_prompt(
        self,
        source_text: str,
        target_text: str,
        source_lang: str,
        target_lang: str,
        style_guide: str,
        term_base_context: str,
    ) -> Dict[str, str]:
        """Format enhanced prompt for AI-1 with term base context"""
        system_prompt = self.prompt_service.load_prompt("system_agent_1") or ""
        user_prompt = self.prompt_service.load_prompt("user_agent_1") or ""

        # Enhance prompts with term base context
        enhanced_system_prompt = f"{system_prompt}\n\n{term_base_context}"

        enhanced_user_prompt = user_prompt.format(
            source_text=source_text,
            target_text=target_text,
            source_lang=source_lang,
            target_lang=target_lang,
            style_guide=style_guide,
            term_base_context=term_base_context,
        )

        return {"system": enhanced_system_prompt, "user": enhanced_user_prompt}

    async def _format_enhanced_agent_2_prompt(
        self,
        source_text: str,
        target_text: str,
        agent_1_response: str,
        source_lang: str,
        target_lang: str,
        style_guide: str,
        term_base_context: str,
    ) -> Dict[str, str]:
        """Format enhanced prompt for AI-2 with term base validation"""
        system_prompt = self.prompt_service.load_prompt("system_agent_2") or ""
        user_prompt = self.prompt_service.load_prompt("user_agent_2") or ""

        # Enhance prompts with term base context
        enhanced_system_prompt = f"{system_prompt}\n\n{term_base_context}"

        enhanced_user_prompt = user_prompt.format(
            source_text=source_text,
            target_text=target_text,
            agent_1_response=agent_1_response,
            source_lang=source_lang,
            target_lang=target_lang,
            style_guide=style_guide,
            term_base_context=term_base_context,
        )

        return {"system": enhanced_system_prompt, "user": enhanced_user_prompt}

    async def _call_ai_model(
        self, prompt_data: Dict[str, str], agent_type: str, job: Job
    ) -> Dict[str, Any]:
        """Call AI model with prompt data"""
        # TODO: Implement actual AI model integration
        # This is a placeholder that simulates AI response

        if agent_type == "agent1":
            return {
                "edited_target": f"[AI-1 Enhanced] {prompt_data.get('user', '')}",
                "rationale": "Enhanced AI-1 reasoning with term base context",
                "error_1_category": "terminology",
                "error_1_severity": "medium",
                "error_1_description": "Term base consistency check",
                "tokens_used": 200,
            }
        else:  # agent2
            return {
                "edited_target": f"[AI-2 Enhanced] {prompt_data.get('user', '')}",
                "rationale": "Enhanced AI-2 review with term base validation",
                "error_1_category": "consistency",
                "error_1_severity": "low",
                "error_1_description": "Term base validation review",
                "tokens_used": 250,
            }

    async def _generate_final_results_enhanced(
        self, session: LQASession, term_matches: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate final results with term base analysis"""
        try:
            segments = session.segments.all()

            # Analyze results
            total_segments = segments.count()
            segments_with_errors = 0
            segments_with_term_matches = 0
            accepted_segments = 0
            edited_segments = 0
            rejected_segments = 0

            term_base_analysis = {
                "total_matches": len(term_matches),
                "exact_matches": len(
                    [tm for tm in term_matches if tm["match_type"] == "exact"]
                ),
                "fuzzy_matches": len(
                    [tm for tm in term_matches if tm["match_type"] == "fuzzy"]
                ),
                "segments_with_matches": len(
                    set(tm["segment_id"] for tm in term_matches)
                ),
            }

            for segment in segments:
                # Get AI-2 result (final result)
                ai2_result = LQAAIResult.objects.filter(
                    segment=segment, agent_type="agent2"
                ).first()

                if ai2_result:
                    # Check for errors
                    if any(
                        [
                            ai2_result.error_1_category,
                            ai2_result.error_2_category,
                            ai2_result.error_3_category,
                        ]
                    ):
                        segments_with_errors += 1

                    # Count status
                    if ai2_result.is_accepted:
                        accepted_segments += 1
                    elif ai2_result.is_rejected:
                        rejected_segments += 1
                    else:
                        edited_segments += 1

                # Check for term matches
                if any(tm["segment_id"] == segment.segment_id for tm in term_matches):
                    segments_with_term_matches += 1

            # Update session with final results
            session.segments_with_errors = segments_with_errors
            session.accepted_segments = accepted_segments
            session.edited_segments = edited_segments
            session.rejected_segments = rejected_segments
            session.progress_percentage = 100
            session.status = "completed"
            session.completed_at = timezone.now()
            session.save()

            return {
                "total_segments": total_segments,
                "segments_with_errors": segments_with_errors,
                "accepted_segments": accepted_segments,
                "edited_segments": edited_segments,
                "rejected_segments": rejected_segments,
                "term_base_analysis": term_base_analysis,
                "segments_with_term_matches": segments_with_term_matches,
            }

        except Exception as e:
            logger.error(f"Error generating final results: {str(e)}")
            return {}
