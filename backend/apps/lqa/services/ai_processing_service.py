"""
AI Processing Service
Implements the complete MosAIQ-LQA AI processing workflow
"""

import logging
import asyncio
import time
import re
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from string import Template
from django.utils import timezone
from django.db import transaction
from asgiref.sync import sync_to_async
from celery.result import AsyncResult

from apps.term_base.models import TermBaseMatch
from apps.lqa.models import Prompt
from apps.lqa.models import AIProcessingResult
from apps.lqa.models import LQASegment, LQAAIResult, LQASession, LQALog
from apps.lqa.services.prompt_service import PromptService
from apps.lqa.services.file_parser_service import FileParserService
from apps.jobs.models import Job
from apps.ai_providers.models import AIProvider

from apps.lqa.utils.ai_utils import get_claude_LQA, get_gemini_LQA, get_gpt_LQA, get_bedrock_LQA
from apps.lqa.pipeline import run_agent1_async, run_agent2_async

logger = logging.getLogger(__name__)


async def get_api_key(model_name: str, provider_cfg: dict) -> str:
    """
    Return the API key for *model_name* from database ai_providers table.

    Priority:
      1. providers section in YAML
      2. database ai_providers table
      3. raise RuntimeError
    """
    name = model_name.lower()

    # Bedrock detection MUST come first — Bedrock model IDs (e.g.
    # "us.anthropic.claude-3-5-haiku-...") contain "claude" substring and would
    # otherwise be misrouted to the Anthropic provider.
    if name.startswith("us.") or name.startswith("eu."):
        provider_name = "bedrock"
    elif any(tok in name for tok in ("gpt", "o1", "o3", "o4")):
        provider_name = "openai"
    elif "claude" in name:
        provider_name = "anthropic"
    elif "gemini" in name:
        provider_name = "google"
    else:
        raise ValueError(f"Cannot resolve provider for model: {model_name}")

    # 1) YAML / passed-in provider config
    key = (provider_cfg or {}).get(provider_name, "") or ""

    # 2) database ai_providers table
    if not key:
        try:
            provider = await sync_to_async(AIProvider.objects.filter)(
                provider=provider_name
            )
            provider_obj = await sync_to_async(lambda: provider.first())()

            if provider_obj and provider_obj.api_key:
                key = provider_obj.api_key
        except Exception as e:
            logger.error(
                f"Error fetching API key from database for provider {provider_name}: {e}"
            )

    if not key:
        error_msg = f"No API key supplied for provider '{provider_name}'. Set it in the YAML (providers.{provider_name}) or in the ai_providers table."
        logger.error(error_msg)
        raise RuntimeError(error_msg)

    return key


class AIProcessingService:
    """
    Service for handling AI processing of LQA segments
    """

    DEFAULT_REPEATED_ERROR_SEVERITY_POLICY = "neutral"

    @classmethod
    def process_job_with_ai(cls, job: Job, session: LQASession) -> bool:
        """
        Process a job's segments through AI-1 and AI-2

        Args:
            job: Job instance
            session: LQA session instance

        Returns:
            bool: True if processing was successful
        """
        try:
            # Update session status
            session.status = "processing"
            session.started_at = timezone.now()
            session.save()

            # Get segments for processing
            segments = job.segments.all().order_by("segment_order")
            total_segments = segments.count()

            if total_segments == 0:
                cls._log_session(session, "WARNING", "No segments found for processing")
                session.status = "completed"
                session.save()
                return True

            # Update session with total segments
            session.total_segments = total_segments
            session.save()

            # Step 1: Process with AI-1 (Initial LQA)
            cls._log_session(
                session,
                "INFO",
                f"Starting AI-1 processing for {total_segments} segments",
            )
            ai1_success = cls._process_with_ai1(job, session, segments)

            if not ai1_success:
                cls._log_session(session, "ERROR", "AI-1 processing failed")
                session.status = "failed"
                session.save()
                return False

            # Step 2: Process with AI-2 (Review)
            cls._log_session(
                session,
                "INFO",
                f"Starting AI-2 processing for {total_segments} segments",
            )
            ai2_success = cls._process_with_ai2(job, session, segments)

            if not ai2_success:
                cls._log_session(session, "ERROR", "AI-2 processing failed")
                session.status = "failed"
                session.save()
                return False

            # Step 3: Generate final results
            cls._generate_final_results(session, segments)

            # Update session status
            session.status = "completed"
            session.completed_at = timezone.now()
            session.save()

            cls._log_session(
                session,
                "INFO",
                f"Successfully completed AI processing for {total_segments} segments",
            )
            return True

        except Exception as e:
            logger.error(f"Error processing job {job.name} with AI: {str(e)}")
            session.status = "failed"
            session.save()
            cls._log_session(session, "ERROR", f"AI processing failed: {str(e)}")
            return False

    @classmethod
    def _process_with_ai1(cls, job: Job, session: LQASession, segments) -> bool:
        """Process segments with AI-1 (Initial LQA)"""
        try:
            processed_count = 0

            for segment in segments:
                try:
                    # Check if already processed
                    if LQAAIResult.objects.filter(
                        segment=segment, agent_type="agent1"
                    ).exists():
                        continue

                    # Process segment with AI-1
                    success = cls._process_segment_with_ai1(segment, job)

                    if success:
                        processed_count += 1
                        session.processed_segments = processed_count
                        session.progress_percentage = int(
                            (processed_count / session.total_segments) * 50
                        )  # AI-1 is 50% of total
                        session.save()

                except Exception as e:
                    logger.error(
                        f"Error processing segment {segment.segment_id} with AI-1: {str(e)}"
                    )
                    segment.processing_status = "error"
                    segment.save()

            cls._log_session(
                session,
                "INFO",
                f"AI-1 processing completed: {processed_count}/{session.total_segments} segments",
            )
            return True

        except Exception as e:
            logger.error(f"Error in AI-1 processing: {str(e)}")
            return False

    @classmethod
    def _process_with_ai2(cls, job: Job, session: LQASession, segments) -> bool:
        """Process segments with AI-2 (Review)"""
        try:
            processed_count = 0

            for segment in segments:
                try:
                    # Check if AI-1 result exists
                    ai1_result = LQAAIResult.objects.filter(
                        segment=segment, agent_type="agent1"
                    ).first()
                    if not ai1_result:
                        continue

                    # Check if already processed with AI-2
                    if LQAAIResult.objects.filter(
                        segment=segment, agent_type="agent2"
                    ).exists():
                        continue

                    # Process segment with AI-2
                    success = cls._process_segment_with_ai2(segment, job, ai1_result)

                    if success:
                        processed_count += 1
                        session.processed_segments = processed_count
                        session.progress_percentage = 50 + int(
                            (processed_count / session.total_segments) * 50
                        )  # AI-2 is remaining 50%
                        session.save()

                except Exception as e:
                    logger.error(
                        f"Error processing segment {segment.segment_id} with AI-2: {str(e)}"
                    )
                    segment.processing_status = "error"
                    segment.save()

            cls._log_session(
                session,
                "INFO",
                f"AI-2 processing completed: {processed_count}/{session.total_segments} segments",
            )
            return True

        except Exception as e:
            logger.error(f"Error in AI-2 processing: {str(e)}")
            return False

    @classmethod
    def _process_segment_with_ai1(cls, segment: LQASegment, job: Job) -> bool:
        """Process a single segment with AI-1"""
        try:
            start_time = time.time()

            # Get language codes
            source_lang = job.source_language.code if job.source_language else "en"
            target_lang = job.target_language.code if job.target_language else "es"

            # Get style guide content
            style_guide = ""
            if job.style_guide_file and job.style_guide_file.file:
                # TODO: Read style guide file content
                style_guide = "Style guide content would be loaded here"

            # Get term base matches
            term_matches = []
            if job.term_base_file:
                # TODO: Implement term base matching
                term_matches = []

            # Format prompt for AI-1
            prompt_data = PromptService.format_agent_1_prompt(
                source_text=segment.source_text,
                target_text=segment.target_text,
                source_lang=source_lang,
                target_lang=target_lang,
                style_guide=style_guide,
                term_matches=term_matches,
            )

            # TODO: Call actual AI model
            # For now, simulate AI processing
            ai_response = cls._simulate_ai_response(prompt_data, "agent1")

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
                model_used=job.ai1_model_name if job.ai1_model_name else "simulated",
                processing_time=processing_time,
                tokens_used=ai_response.get("tokens_used", 0),
            )

            # Update segment status
            segment.is_processed = True
            segment.processing_status = "completed"
            segment.processed_at = timezone.now()
            segment.save()

            return True

        except Exception as e:
            logger.error(
                f"Error processing segment {segment.segment_id} with AI-1: {str(e)}"
            )
            return False

    @classmethod
    def _process_segment_with_ai2(
        cls, segment: LQASegment, job: Job, ai1_result: LQAAIResult
    ) -> bool:
        """Process a single segment with AI-2 (Review)"""
        try:
            start_time = time.time()

            # Get language codes
            source_lang = job.source_language.code if job.source_language else "en"
            target_lang = job.target_language.code if job.target_language else "es"

            # Get style guide content
            style_guide = ""
            if job.style_guide_file and job.style_guide_file.file:
                # TODO: Read style guide file content
                style_guide = "Style guide content would be loaded here"

            # Format prompt for AI-2
            prompt_data = PromptService.format_agent_2_prompt(
                source_text=segment.source_text,
                target_text=segment.target_text,
                agent_1_response=ai1_result.edited_target,
                source_lang=source_lang,
                target_lang=target_lang,
                style_guide=style_guide,
            )

            # TODO: Call actual AI model
            # For now, simulate AI processing
            ai_response = cls._simulate_ai_response(prompt_data, "agent2")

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
                model_used=job.ai1_model_name if job.ai1_model_name else "simulated",
                processing_time=processing_time,
                tokens_used=ai_response.get("tokens_used", 0),
            )

            return True

        except Exception as e:
            logger.error(
                f"Error processing segment {segment.segment_id} with AI-2: {str(e)}"
            )
            return False

    @classmethod
    def _generate_final_results(cls, session: LQASession, segments):
        """Generate final results summary"""
        try:
            total_segments = segments.count()
            segments_with_errors = 0
            accepted_segments = 0
            edited_segments = 0
            rejected_segments = 0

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

            # Update session with final results
            session.segments_with_errors = segments_with_errors
            session.accepted_segments = accepted_segments
            session.edited_segments = edited_segments
            session.rejected_segments = rejected_segments
            session.progress_percentage = 100
            session.save()

        except Exception as e:
            logger.error(f"Error generating final results: {str(e)}")

    @classmethod
    def _simulate_ai_response(cls, prompt_data: Dict, agent_type: str) -> Dict:
        """Simulate AI response for testing purposes"""
        # This is a placeholder for actual AI model integration
        if agent_type == "agent1":
            return {
                "edited_target": f"[AI-1] {prompt_data.get('user', '')}",
                "rationale": "Simulated AI-1 reasoning",
                "error_1_category": "grammar",
                "error_1_severity": "medium",
                "error_1_description": "Simulated grammar error",
                "tokens_used": 150,
            }
        else:  # agent2
            return {
                "edited_target": f"[AI-2] {prompt_data.get('user', '')}",
                "rationale": "Simulated AI-2 review reasoning",
                "error_1_category": "style",
                "error_1_severity": "low",
                "error_1_description": "Simulated style improvement",
                "tokens_used": 200,
            }

    @classmethod
    def _log_session(cls, session: LQASession, level: str, message: str):
        """Log message for session"""
        LQALog.objects.create(
            session=session, level=level, message=message, step="ai_processing"
        )

    # ────────────────────────────────────────────────────────────────────────────
    #  MosAIQ-LQA Async Processing Methods
    # ────────────────────────────────────────────────────────────────────────────

    @classmethod
    async def _process_job_async_with_context(
        cls, job_id: int, context_data: Dict[str, Any]
    ):
        """
        Process job asynchronously with enhanced context (MosAIQ-LQA pattern)

        Args:
            job_id: Job ID to process
            context_data: Enhanced context data including segments, TB matches, style guide
        """
        try:
            logger.info(
                f"=== Starting MosAIQ-LQA async processing for job {job_id} ==="
            )

            job = await sync_to_async(
                lambda: Job.objects.select_related(
                    "ai1_provider", "ai2_provider"
                ).get(id=job_id, is_deleted=False)
            )()
            ai1_provider = job.ai1_provider
            ai1_model_name = job.ai1_model_name
            ai2_provider = job.ai2_provider
            ai2_model_name = job.ai2_model_name
            source_column = job.source_column
            target_column = job.target_column
            ai_batch_size = getattr(job, "ai_batch_size", 50)

            logger.info(
                f"Job data loaded: AI1={ai1_model_name if ai1_model_name else 'None'} (provider: {ai1_provider.provider if ai1_provider else 'None'}), AI2={ai2_model_name if ai2_model_name else 'None'} (provider: {ai2_provider.provider if ai2_provider else 'None'}), batch_size={ai_batch_size}"
            )

            segments_data = context_data.get("segments_data", [])
            term_base_matches = context_data.get("term_base_matches", 0)
            style_guide = context_data.get("style_guide")
            source_language = context_data.get("source_language", "en")
            target_language = context_data.get("target_language", "en")
            job.status = "running"
            job.stages = "ai1_processing"
            job.ai_processing_status = "in-progress"
            await sync_to_async(job.save)()

            # Pre-filter the job's Translation Memory by source-overlap with the
            # file segments and inject into the system prompt's $translation_memory
            # placeholder. Empty when no TM is attached or no rows match.
            try:
                from apps.translation_memory.services import (
                    TranslationMemoryMatchingService,
                )
                tm_segment_sources = [
                    (s.get("Source") or s.get("source") or "")
                    for s in (segments_data or [])
                ]
                tm_context = await sync_to_async(
                    TranslationMemoryMatchingService.build_prompt_context
                )(job, tm_segment_sources)
            except Exception as tm_exc:
                logger.warning(
                    "TM context build failed for job %s (non-fatal): %s",
                    getattr(job, "id", "?"),
                    tm_exc,
                )
                tm_context = ""

            repeated_error_severity_policy = (
                await cls._get_job_repeated_error_severity_policy(job)
            )

            agent1_cfg = await cls._build_task_config_ai1(
                ai1_provider, ai1_model_name, source_language, target_language, style_guide, ai_batch_size,
                translation_memory_context=tm_context,
                repeated_error_severity_policy=repeated_error_severity_policy,
            )
            df = await cls._segments_to_dataframe_simple(
                segments_data, source_column, target_column
            )
            df = await cls._run_lqa_first_pass_async(
                df, agent1_cfg, agent1_cfg.batch_size, agent1_cfg.wait_seconds
            )

            # Ensure required columns exist
            if "Error_1_Category" not in df.columns:
                df["Error_1_Category"] = ""
            if "Error_1_Severity" not in df.columns:
                df["Error_1_Severity"] = ""

            # Only keep rows that contain errors: has_error = df["Error_1_Category"].notna() & (df["Error_1_Category"] != "")
            has_error = df["Error_1_Category"].notna() & (df["Error_1_Category"] != "")
            df_errors = df[has_error].copy().reset_index(drop=True)
            logger.info(f"Rows forwarded to Agent-2: {len(df_errors)}")

            if len(df_errors) > 0:
                # Keep job status as running, stages as AI Processing
                # (AI2 is part of AI Processing stage)
                pass

                # Step 3: Run Agent-2 (review pass) only on error rows
                logger.info(f"=== Starting Agent-2 (review pass) for job {job.id} ===")
                agent2_cfg = await cls._build_task_config_ai2(
                    ai2_provider,
                    ai2_model_name,
                    source_language,
                    target_language,
                    style_guide,
                    ai_batch_size,
                    translation_memory_context=tm_context,
                    repeated_error_severity_policy=repeated_error_severity_policy,
                )
                df_reviewed = (
                    await cls._run_lqa_review_pass_async_with_immediate_save_simple(
                        job_id,
                        df_errors,
                        agent2_cfg,
                        agent2_cfg.batch_size,
                        agent2_cfg.wait_seconds,
                        ai2_provider,
                        ai2_model_name,
                    )
                )
                logger.info(
                    f"Agent-2 completed - results saved immediately for Accepted/Edited segments"
                )
            else:
                logger.info("No error segments found - skipping Agent-2")

            # Step 3b: Backstop — ensure every segment in df has a row.
            # Idempotent via get_or_create. Captures clean Agent-1 results and
            # Agent-2-rejected segments that the immediate-save path skipped.
            placeholder_count = await cls._ensure_all_segments_have_results(
                job_id, df, ai2_provider, ai2_model_name
            )
            if placeholder_count:
                logger.info(
                    "Seeded %d clean-segment placeholders for job %s",
                    placeholder_count, job_id,
                )

            # Step 4: Complete processing
            await cls._complete_processing_simple(job_id)
            ai2_accepted = 0
            ai2_rejected = 0
            ai2_edited = 0

            if len(df_errors) > 0:
                for _, row in df_errors.iterrows():
                    lqa_status = row.get("LQA_Status", "")
                    if lqa_status == "Accepted":
                        ai2_accepted += 1
                    elif lqa_status == "Rejected":
                        ai2_rejected += 1
                    elif lqa_status == "Edited":
                        ai2_edited += 1

            # Get final count of saved results
            final_saved_count = await sync_to_async(
                lambda: AIProcessingResult.objects.filter(
                    job_id=job_id, processing_status="completed"
                ).count()
            )()

            logger.info(f"=== AI Processing Summary for Job {job_id} ===")
            logger.info(f"Total segments processed: {len(df)}")
            logger.info(f"Segments with errors detected: {len(df_errors)}")
            logger.info(f"Final results saved to DB: {final_saved_count}")
            logger.info(
                f"AI2 Results - Accepted: {ai2_accepted}, Rejected: {ai2_rejected}, Edited: {ai2_edited}"
            )
            logger.info(f"=== AI Processing Completed Successfully ===")

            # Return processing summary
            return {
                "total_segments_processed": len(df),
                "segments_with_errors": len(df_errors),
                "results_saved_to_db": final_saved_count,
                "ai2_accepted": ai2_accepted,
                "ai2_rejected": ai2_rejected,
                "ai2_edited": ai2_edited,
                "status": "completed",
            }

        except Exception as e:
            logger.error(
                f"Error in MosAIQ-LQA async processing for job {job_id}: {str(e)}"
            )
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")

            # Set job status to failed
            try:
                await cls._set_job_failed(job_id)
            except Exception as job_error:
                logger.error(f"Error setting job failed status: {str(job_error)}")

            # Return error summary
            return {
                "status": "failed",
                "error": str(e),
                "total_segments_processed": 0,
                "results_saved_to_db": 0,
            }

    @dataclass
    class TaskConfig:
        """TaskConfig matching MosAIQ-LQA pattern"""

        # Languages
        source_lang: str
        target_lang: str

        # LLM selection
        model: str
        api_key: str
        temp: float = 0.0

        # Prompt templates
        #   • `system` is rendered *once* at start-up
        #   • `prompt` is rendered per-row during batch processing
        prompt: Template | str = ""
        system: Template | str = ""

        # Batch control
        batch_size: int = 8
        wait_seconds: int = 10  # pause between batches to respect rate limits

        # Provider-specific override (optional)
        max_tokens: Optional[int] = None

    @classmethod
    def _normalize_repeated_error_severity_policy(cls, policy: Optional[str]) -> str:
        normalized = str(policy or "").strip().lower()
        if normalized in {"neutral", "original"}:
            return normalized
        return cls.DEFAULT_REPEATED_ERROR_SEVERITY_POLICY

    @classmethod
    def _repeated_error_severity_instruction(cls, policy: Optional[str]) -> str:
        normalized = cls._normalize_repeated_error_severity_policy(policy)
        if normalized == "original":
            return (
                "# Repeated Error Severity Policy\n"
                "When the same underlying issue appears repeatedly, evaluate each "
                "instance independently and keep the severity it deserves "
                "(Critical, Major, Minor, or Neutral). Do not downgrade repeated "
                "instances to Neutral just because they repeat."
            )

        return (
            "# Repeated Error Severity Policy\n"
            "When the same underlying issue appears repeatedly, keep the first/root "
            "occurrence at its normal severity, and mark later repeated instances as "
            "Neutral. Use this only for true repeats of the same issue, not for "
            "separate errors that merely share a category."
        )

    @classmethod
    def _append_repeated_error_severity_instruction(
        cls, system_content: str, policy: Optional[str]
    ) -> str:
        return (
            f"{system_content.rstrip()}\n\n"
            f"{cls._repeated_error_severity_instruction(policy)}"
        )

    @classmethod
    async def _get_job_repeated_error_severity_policy(cls, job: Job) -> str:
        def _resolve_policy():
            framework = getattr(job, "quality_framework", None)
            return getattr(framework, "repeated_error_severity_policy", None)

        policy = await sync_to_async(_resolve_policy)()
        return cls._normalize_repeated_error_severity_policy(policy)

    @classmethod
    async def _build_task_config(
        cls,
        job: Job,
        ai_pass: int,
        source_lang: str,
        target_lang: str,
        style_guide: str = None,
        translation_memory_context: str = None,
    ) -> TaskConfig:
        """
        Build TaskConfig like MosAIQ-LQA pattern

        Args:
            job: Job object
            ai_pass: 1 for first pass, 2 for second pass
            source_lang: Source language
            target_lang: Target language
            style_guide: Style guide text
            translation_memory_context: Pre-filtered TM rows for the
                ``$translation_memory`` placeholder in the system prompt.

        Returns:
            TaskConfig object
        """
        try:
            if ai_pass == 1:
                system_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                    name="system_agent_1", prompt_type="system", is_active=True
                )
                user_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                    name="user_agent_1", prompt_type="user", is_active=True
                )
            else:
                system_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                    name="system_agent_2", prompt_type="system", is_active=True
                )
                user_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                    name="user_agent_2", prompt_type="user", is_active=True
                )

            # Get the first active prompt
            system_prompt = await sync_to_async(lambda: system_prompt_obj.first())()
            user_prompt = await sync_to_async(lambda: user_prompt_obj.first())()

            if not system_prompt or not user_prompt:
                raise ValueError(f"Missing prompts for AI pass {ai_pass}")

            # Process system prompt with variables (like MosAIQ-LQA _system_prompt)
            system_content = system_prompt.content
            system_content = system_content.replace("$source_lang", source_lang)
            system_content = system_content.replace("$target_lang", target_lang)
            system_content = system_content.replace(
                "$lang_specific_guidelines", style_guide or ""
            )
            system_content = system_content.replace(
                "$translation_memory", translation_memory_context or ""
            )
            system_content = cls._append_repeated_error_severity_instruction(
                system_content,
                await cls._get_job_repeated_error_severity_policy(job),
            )

            # Process user prompt template with variables
            user_content = user_prompt.content
            user_content = user_content.replace("$source_lang", source_lang)
            user_content = user_content.replace("$target_lang", target_lang)

            if ai_pass == 1:
                provider = job.ai1_provider
                model_name = job.ai1_model_name
                if not provider or not model_name:
                    raise ValueError(f"AI1 provider and model not configured for job {job.id}")
                logger.info(
                    f"Using AI1 model: {model_name} (provider: {provider.provider if provider else 'None'})"
                )
            else:
                provider = job.ai2_provider
                model_name = job.ai2_model_name
                if not provider or not model_name:
                    raise ValueError(f"AI2 provider and model not configured for job {job.id}")
                logger.info(
                    f"Using AI2 model: {model_name} (provider: {provider.provider if provider else 'None'})"
                )

            # Get API key for the model
            provider_cfg = {}
            api_key = await get_api_key(model_name, provider_cfg)

            # Get batch size from job configuration or use default
            batch_size = getattr(job, "ai_batch_size", 50)  # Default to 50 if not set

            logger.info(
                f"TaskConfig built successfully for AI pass {ai_pass}: model={model_name}, batch_size={batch_size}"
            )

            return cls.TaskConfig(
                source_lang=source_lang,
                target_lang=target_lang,
                model=model_name,
                api_key=api_key,
                temp=0,
                prompt=user_content,
                system=system_content,
                batch_size=batch_size,
                wait_seconds=1,
            )

        except Exception as e:
            logger.error(f"Error building TaskConfig for AI pass {ai_pass}: {str(e)}")
            raise

    @classmethod
    async def _segments_to_dataframe(
        cls, segments_data: List[Dict[str, Any]], job: Job
    ) -> pd.DataFrame:
        """
        Convert segments data to DataFrame with TB matches (like MosAIQ-LQA)

        Args:
            segments_data: List of segment data
            job: Job object

        Returns:
            DataFrame with Source, Target, TB Matches columns
        """
        try:
            logger.info(f"Converting {len(segments_data)} segments to DataFrame...")

            # Batch query all TB matches for this job at once
            segment_orders = [segment.get("segment_order") for segment in segments_data]
            logger.info(f"Fetching TB matches for {len(segment_orders)} segments...")

            all_tb_matches = await sync_to_async(
                lambda: list(
                    TermBaseMatch.objects.filter(
                        job=job, segment_order__in=segment_orders, is_deleted=False
                    )
                )
            )()

            logger.info(f"Found {len(all_tb_matches)} total TB matches")

            # Create a lookup dictionary for faster access
            tb_matches_lookup = {}
            for match in all_tb_matches:
                segment_order = match.segment_order
                if segment_order not in tb_matches_lookup:
                    tb_matches_lookup[segment_order] = []
                tb_matches_lookup[segment_order].append(
                    {
                        "source_term": match.matched_source,
                        "target_term": match.matched_target,
                        "match_score": match.match_score,
                    }
                )

            data = []
            for segment in segments_data:
                segment_order = segment.get("segment_order")

                # Get TB matches from lookup (empty list if none found)
                tb_matches_list = tb_matches_lookup.get(segment_order, [])

                row = {
                    "Segment ID": segment_order,
                    "Source": segment.get(
                        job.source_column, segment.get("source_text", "")
                    ),
                    "Target": segment.get(
                        job.target_column, segment.get("target_text", "")
                    ),
                    "TB Matches": tb_matches_list,
                }
                data.append(row)

            df = pd.DataFrame(data)
            logger.info(f"DataFrame created successfully with {len(df)} rows")

            # Ensure TB Matches column exists
            if "TB Matches" not in df.columns:
                df["TB Matches"] = [[]] * len(df)

            return df

        except Exception as e:
            logger.error(f"Error converting segments to DataFrame: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return pd.DataFrame()

    @classmethod
    async def _run_lqa_first_pass_async(
        cls, df: pd.DataFrame, cfg: TaskConfig, batch_size: int, wait_seconds: int
    ) -> pd.DataFrame:
        """
        Run first pass LQA using MosAIQ-LQA pattern
        """
        return await cls._process_dataframe(
            df,
            cfg,
            batch_size,
            wait_seconds,
            build_prompt=cls._prompt_first,
            apply_response=cls._apply_first,
        )

    @classmethod
    async def _run_lqa_review_pass_async(
        cls, df: pd.DataFrame, cfg: TaskConfig, batch_size: int, wait_seconds: int
    ) -> pd.DataFrame:
        """
        Run review pass LQA using MosAIQ-LQA pattern
        """
        return await cls._process_dataframe(
            df,
            cfg,
            batch_size,
            wait_seconds,
            build_prompt=cls._prompt_review,
            apply_response=cls._apply_review,
        )

    @classmethod
    async def _run_lqa_review_pass_async_with_immediate_save(
        cls,
        job: Job,
        df: pd.DataFrame,
        cfg: TaskConfig,
        batch_size: int,
        wait_seconds: int,
    ) -> pd.DataFrame:
        """
        Run review pass LQA with immediate saving of Accepted/Edited results
        """
        if len(df) == 0:
            logger.info("No rows to process")
            return df

        logger.info(
            f"Starting review pass processing: {len(df)} rows, batch_size={batch_size}"
        )
        start_time = time.time()

        # Get LLM runner
        runner = cls._llm_runner(cfg.model)
        logger.info(f"LLM runner loaded for model: {cfg.model}")

        # Process first row for warm-up
        logger.info("Processing first row for warm-up...")
        first_prompt = [cls._prompt_review(df.iloc[0], cfg)]

        first_start = time.time()
        resp = await runner(
            api_key=cfg.api_key,
            llm_model=cfg.model,
            temp=cfg.temp,
            prompt_parts_list=first_prompt,
        )
        first_time = time.time() - first_start
        logger.info(f"First row processed in {first_time:.2f}s")

        cls._apply_review(df, 0, resp[0])

        # Check if first row should be saved immediately
        if cls._should_save_segment(df.iloc[0]):
            save_start = time.time()
            await cls._save_single_segment_result(job, df.iloc[0], 2)
            save_time = time.time() - save_start
            logger.info(f"First row saved in {save_time:.2f}s")

        # Process remaining rows in batches
        if len(df) > 1:
            total_batches = (len(df) - 1 + batch_size - 1) // batch_size
            logger.info(
                f"Processing {len(df) - 1} remaining rows in {total_batches} batches..."
            )

            for batch_num, start in enumerate(range(1, len(df), batch_size), 1):
                batch_start_time = time.time()
                end = min(start + batch_size, len(df))
                batch_idx = list(range(start, end))
                batch_rows = df.iloc[start:end]

                logger.info(
                    f"Processing review batch {batch_num}/{total_batches}: rows {start}-{end-1} ({len(batch_rows)} rows)"
                )

                # Build prompts
                prompt_build_start = time.time()
                prompt_parts = [
                    cls._prompt_review(r, cfg) for _, r in batch_rows.iterrows()
                ]
                prompt_build_time = time.time() - prompt_build_start
                logger.info(f"  Prompts built in {prompt_build_time:.2f}s")

                # Call AI provider
                ai_start = time.time()
                responses = await runner(
                    api_key=cfg.api_key,
                    llm_model=cfg.model,
                    temp=cfg.temp,
                    prompt_parts_list=prompt_parts,
                )
                ai_time = time.time() - ai_start
                logger.info(
                    f"  AI responses received in {ai_time:.2f}s ({len(responses)} responses)"
                )

                # Apply responses
                apply_start = time.time()
                for idx, resp in zip(batch_idx, responses):
                    cls._apply_review(df, idx, resp)
                apply_time = time.time() - apply_start
                logger.info(f"  Responses applied in {apply_time:.2f}s")

                batch_total_time = time.time() - batch_start_time
                logger.info(
                    f"  Batch {batch_num} completed in {batch_total_time:.2f}s (prompt: {prompt_build_time:.2f}s, AI: {ai_time:.2f}s, apply: {apply_time:.2f}s)"
                )

                if end < len(df):
                    await asyncio.sleep(wait_seconds)

        total_time = time.time() - start_time
        logger.info(
            f"Review pass processing completed in {total_time:.2f}s for {len(df)} rows"
        )
        return df

    @classmethod
    def _should_save_segment(cls, row: pd.Series) -> bool:
        """Check if segment should be saved (Accepted or Edited)"""
        lqa_status = row.get("LQA_Status", "")
        should_save = lqa_status in ["Accepted", "Edited"]
        return should_save

    @classmethod
    async def _save_single_segment_result(cls, job: Job, row: pd.Series, ai_pass: int):
        """Save a single segment result immediately"""
        try:
            segment_order = row["Segment ID"]
            ai_result, created = await sync_to_async(
                lambda: AIProcessingResult.objects.get_or_create(
                    job=job,
                    segment_order=segment_order,
                    defaults={
                        "ai_provider": job.ai2_provider,
                        "ai_model_name": job.ai2_model_name,
                        "processing_status": "pending",
                        "original_source": row["Source"],
                        "original_target": row["Target"],
                    },
                )
            )()

            # Update with results
            ai_result.processing_status = "completed"

            if "Feedback Error" in row and pd.notna(row["Feedback Error"]):
                ai_result.feedback_error = row["Feedback Error"]
            else:
                # Process valid response
                ai_result.lqa_status = row.get("LQA_Status", "")

                if row.get("LQA_Status") in ["Accepted", "Edited"]:
                    ai_result.edited_target = row.get("Edited Target", "")

                    # Process errors and their individual rationales
                    for i in range(1, 4):
                        category = row.get(f"Error_{i}_Category", "")
                        severity = row.get(f"Error_{i}_Severity", "")
                        rationale = row.get(f"Rationale_{i}", "")  # Get individual rationale
                        if pd.notna(category) and category:
                            setattr(ai_result, f"error_{i}_category", category)
                            setattr(ai_result, f"error_{i}_severity", severity)
                            setattr(ai_result, f"rationale_{i}", rationale)  # Save individual rationale

            await sync_to_async(ai_result.save)()

        except Exception as e:
            logger.error(f"Error saving single segment result: {str(e)}")
            logger.warning(f"DB Save Error for segment {segment_order}: {str(e)}")
            raise

    @classmethod
    async def _process_dataframe(
        cls,
        df: pd.DataFrame,
        cfg: TaskConfig,
        batch_size: int,
        wait_seconds: int,
        build_prompt,
        apply_response,
    ) -> pd.DataFrame:
        """
        Process DataFrame in batches using MosAIQ-LQA pattern
        """
        if len(df) == 0:
            logger.info("No rows to process")
            return df

        logger.info(
            f"Starting DataFrame processing: {len(df)} rows, batch_size={batch_size}"
        )
        start_time = time.time()

        # Get LLM runner
        runner = cls._llm_runner(cfg.model)
        logger.info(f"LLM runner loaded for model: {cfg.model}")

        # Process first row for warm-up
        logger.info("Processing first row for warm-up...")
        first_prompt = [build_prompt(df.iloc[0], cfg)]

        first_start = time.time()
        resp = await runner(
            api_key=cfg.api_key,
            llm_model=cfg.model,
            temp=cfg.temp,
            prompt_parts_list=first_prompt,
        )
        first_time = time.time() - first_start
        logger.info(f"First row processed in {first_time:.2f}s")

        apply_response(df, 0, resp[0])

        # Process remaining rows in batches
        if len(df) > 1:
            total_batches = (len(df) - 1 + batch_size - 1) // batch_size
            logger.info(
                f"Processing {len(df) - 1} remaining rows in {total_batches} batches..."
            )

            for batch_num, start in enumerate(range(1, len(df), batch_size), 1):
                batch_start_time = time.time()
                end = min(start + batch_size, len(df))
                batch_idx = list(range(start, end))
                batch_rows = df.iloc[start:end]

                logger.info(
                    f"Processing batch {batch_num}/{total_batches}: rows {start}-{end-1} ({len(batch_rows)} rows)"
                )

                # Build prompts
                prompt_build_start = time.time()
                prompt_parts = [build_prompt(r, cfg) for _, r in batch_rows.iterrows()]
                prompt_build_time = time.time() - prompt_build_start
                logger.info(f"  Prompts built in {prompt_build_time:.2f}s")

                # Call AI provider
                ai_start = time.time()
                responses = await runner(
                    api_key=cfg.api_key,
                    llm_model=cfg.model,
                    temp=cfg.temp,
                    prompt_parts_list=prompt_parts,
                )
                ai_time = time.time() - ai_start
                logger.info(
                    f"  AI responses received in {ai_time:.2f}s ({len(responses)} responses)"
                )

                # Apply responses
                apply_start = time.time()
                for idx, resp in zip(batch_idx, responses):
                    apply_response(df, idx, resp)
                apply_time = time.time() - apply_start
                logger.info(f"  Responses applied in {apply_time:.2f}s")

                batch_total_time = time.time() - batch_start_time
                logger.info(
                    f"  Batch {batch_num} completed in {batch_total_time:.2f}s (prompt: {prompt_build_time:.2f}s, AI: {ai_time:.2f}s, apply: {apply_time:.2f}s)"
                )

                if end < len(df):
                    await asyncio.sleep(wait_seconds)

        total_time = time.time() - start_time
        logger.info(
            f"DataFrame processing completed in {total_time:.2f}s for {len(df)} rows"
        )
        return df

    @classmethod
    def _llm_runner(cls, model_name: str):
        """Get LLM runner function based on model name"""
        try:
            model_name_lower = model_name.lower()

            # Bedrock IDs (us./eu. prefix) MUST be checked before the "claude"
            # substring branch, otherwise "us.anthropic.claude-..." gets
            # mis-routed to the direct Anthropic API.
            if model_name_lower.startswith("us.") or model_name_lower.startswith("eu."):
                return get_bedrock_LQA
            elif "claude" in model_name_lower:
                return get_claude_LQA
            elif "gpt" in model_name_lower or any(
                o_model in model_name_lower for o_model in ["o1-", "o3-", "o4-", "o5-"]
            ):
                return get_gpt_LQA
            elif "gemini" in model_name_lower:
                return get_gemini_LQA
            else:
                raise ValueError(f"No LLM handler for model '{model_name}'")
        except Exception as e:
            logger.error(f"Error loading LLM runner for model {model_name}: {str(e)}")
            raise

    @classmethod
    def _prompt_first(cls, row: pd.Series, cfg: TaskConfig) -> Dict[str, str]:
        """Build prompt for first pass (like MosAIQ-LQA _prompt_first)"""
        tb = cls.format_tb_matches(row["TB Matches"])

        # Build the prompt
        prompt_result = {
            "system": cls._render_tmpl(cfg.system),
            "prompt": cls._render_tmpl(
                cfg.prompt,
                source_lang=cfg.source_lang,
                target_lang=cfg.target_lang,
                source=row["Source"],
                target=row["Target"],
                tb_matches=tb,
            ),
        }

        # No debug output needed

        return prompt_result

    @classmethod
    def _prompt_review(cls, row: pd.Series, cfg: TaskConfig) -> Dict[str, str]:
        """Build prompt for review pass (like MosAIQ-LQA _prompt_review)"""

        tb = cls.format_tb_matches(row["TB Matches"])

        # Build the prompt
        prompt_result = {
            "system": cls._render_tmpl(cfg.system),
            "prompt": cls._render_tmpl(
                cfg.prompt,
                source_lang=cfg.source_lang,
                target_lang=cfg.target_lang,
                source=row["Source"],
                target=row["Target"],
                lqa_results=cls._convert_row(row),
                tb_matches=tb,
            ),
        }

        # No debug output needed

        return prompt_result

    @classmethod
    def _render_tmpl(cls, tpl, **kw) -> str:
        """Render template (like MosAIQ-LQA _render_tmpl)"""
        if hasattr(tpl, "substitute"):
            result = tpl.safe_substitute(**kw)
        else:
            # Handle string templates with manual substitution
            result = str(tpl)
            for key, value in kw.items():
                placeholder = f"${key}"
                result = result.replace(placeholder, str(value))

        return result

    @classmethod
    def _convert_row(cls, row: pd.Series) -> str:
        """Convert row to string for review prompt (like MosAIQ-LQA _convert_row)"""
        blocks = []
        i = 1
        while f"Error_{i}_Category" in row:
            cat = row.get(f"Error_{i}_Category", "")
            sev = row.get(f"Error_{i}_Severity", "")
            if pd.isna(cat) and pd.isna(sev):
                break
            blocks.append(f"Error {i}:\nError Category: {cat}\nSeverity: {sev}\n")
            i += 1
        return (
            "\n".join(blocks)
            + f"\nEdited Target: {row.get('Edited Target','')}\nRationale: {row.get('Rationale','')}"
        )

    @classmethod
    def _apply_first(cls, df: pd.DataFrame, idx: int, resp: Dict):
        """Apply first pass response (like MosAIQ-LQA _apply_first)
        
        Handles two response formats:
        1. New format: {"segments": [{"seg_id": "...", "errors": [...], "edited_target": "..."}]}
        2. Old format: {"corrections": {"edited_target": "...", "rationale": "..."}, "errors": [...]}
        """

        if not resp or "error" in resp:
            error_msg = resp.get("error", "APIError") if resp else "APIError"
            df.loc[idx, "Feedback Error"] = error_msg
            logger.warning(f"AI1 Error for segment {df.iloc[idx]['Segment ID']}: {error_msg}")
            return

        # Check for new format (segments array)
        segments = resp.get("segments", [])
        if segments and len(segments) > 0:
            # New format - process first segment (for single-segment processing)
            segment_data = segments[0]
            edited_target = segment_data.get("edited_target", "")
            errors = segment_data.get("errors", [])
            
            df.loc[idx, "Edited Target"] = edited_target
            
            for i, err in enumerate(errors, 1):
                category = err.get("category", "")
                severity = err.get("severity", "")
                subcategory = err.get("subcategory", "")
                rationale = err.get("rationale", "")  # Extract rationale from each error
                
                # Store category with subcategory if available
                full_category = f"{category}/{subcategory}" if subcategory else category
                
                df.loc[idx, f"Error_{i}_Category"] = full_category
                df.loc[idx, f"Error_{i}_Severity"] = severity
                df.loc[idx, f"Rationale_{i}"] = rationale  # Store individual rationale
        else:
            # Old format - fallback for backward compatibility
            corr = resp.get("corrections", {})
            edited_target = corr.get("edited_target", "")

            df.loc[idx, "Edited Target"] = edited_target

            errors = resp.get("errors", [])

            for i, err in enumerate(errors, 1):
                category = err.get("category", "")
                severity = err.get("severity", "")
                rationale = err.get("rationale", "")  # Extract rationale from each error

                df.loc[idx, f"Error_{i}_Category"] = category
                df.loc[idx, f"Error_{i}_Severity"] = severity
                df.loc[idx, f"Rationale_{i}"] = rationale  # Store individual rationale

        # Ensure at least Error_1 columns exist even if no errors
        if "Error_1_Category" not in df.columns:
            df["Error_1_Category"] = ""
        if "Error_1_Severity" not in df.columns:
            df["Error_1_Severity"] = ""


    @classmethod
    def _apply_review(cls, df: pd.DataFrame, idx: int, resp: Dict):
        """Apply review pass response (like MosAIQ-LQA _apply_review)
        
        Handles two response formats:
        1. New format: {"segments": [{"seg_id": "...", "status": "...", "errors": [...], "edited_target": "..."}]}
        2. Old format: {"status": "...", "errors": [...], "corrections": {...}}
        """
        if not resp or "error" in resp:
            error_msg = resp.get("error", "APIError") if resp else "APIError"
            df.loc[idx, "Feedback Error"] = error_msg
            logger.warning(f"AI2 Error for segment {df.iloc[idx]['Segment ID']}: {error_msg}")
            return

        # Debug: Show response structure
        logger.warning(f"AI2 Response for segment {df.iloc[idx]['Segment ID']}: status={resp.get('status', 'MISSING')}, has_segments={bool(resp.get('segments', []))}, keys={list(resp.keys())}")

        # Check for new format (segments array with status at root)
        segments = resp.get("segments", [])
        if segments and len(segments) > 0:
            # New format - status is at root level, segment data is in segments array
            segment_data = segments[0]
            # Status is at root level, not inside segment
            status = resp.get("status", "") or segment_data.get("status", "")
            df.loc[idx, "LQA_Status"] = status

            if status == "Edited":
                # Clear old errors and rationales
                for col in df.columns:
                    if col.startswith("Error_") or col.startswith("Rationale_") or col in ("Edited Target",):
                        df.loc[idx, col] = ""
                
                # Write new errors
                errors = segment_data.get("errors", [])
                for i, err in enumerate(errors, 1):
                    category = err.get("category", "")
                    severity = err.get("severity", "")
                    subcategory = err.get("subcategory", "")
                    rationale = err.get("rationale", "")  # Extract rationale from each error

                    # Debug: show rationale extraction
                    logger.warning(f"  Error {i}: category={category}, severity={severity}, rationale={rationale[:50] if rationale else 'EMPTY'}...")

                    # Store category with subcategory if available
                    full_category = f"{category}/{subcategory}" if subcategory else category
                    
                    df.loc[idx, f"Error_{i}_Category"] = full_category
                    df.loc[idx, f"Error_{i}_Severity"] = severity
                    df.loc[idx, f"Rationale_{i}"] = rationale  # Store individual rationale
                
                # Write edited target
                df.loc[idx, "Edited Target"] = segment_data.get("edited_target", "")

            elif status == "Accepted":
                # Keep Agent 1's errors as-is, just mark as accepted
                pass  # No changes needed - Agent 1 errors remain
                
            elif status == "Rejected":
                # Clear any prior edits / errors (false positive from Agent 1)
                for col in df.columns:
                    if col.startswith("Error_") or col.startswith("Rationale_") or col in ("Edited Target",):
                        df.loc[idx, col] = ""
        
        else:
            # Old format - fallback for backward compatibility
            status = resp.get("status", "")
            df.loc[idx, "LQA_Status"] = status

            if status == "Edited":
                # Clear old errors and rationales
                for col in df.columns:
                    if col.startswith("Error_") or col.startswith("Rationale_") or col in ("Edited Target",):
                        df.loc[idx, col] = ""
                # Write new
                for i, err in enumerate(resp.get("errors", []), 1):
                    df.loc[idx, f"Error_{i}_Category"] = err.get("category", "")
                    df.loc[idx, f"Error_{i}_Severity"] = err.get("severity", "")
                    df.loc[idx, f"Rationale_{i}"] = err.get("rationale", "")  # Store individual rationale
                corr = resp.get("corrections", {})
                df.loc[idx, "Edited Target"] = corr.get("edited_target", "")

            elif status == "Rejected":
                # Clear any prior edits / errors
                for col in df.columns:
                    if col.startswith("Error_") or col.startswith("Rationale_") or col in ("Edited Target",):
                        df.loc[idx, col] = ""


    @classmethod
    async def _save_dataframe_results(cls, job: Job, df: pd.DataFrame, ai_pass: int):
        """Save DataFrame results back to database (only segments with errors)"""
        try:
            for _, row in df.iterrows():
                segment_order = row["Segment ID"]

                # Only save AI2 results (Accepted/Edited)
                if ai_pass == 1:
                    continue  # Skip AI1 results entirely

                # Get or create AI processing result
                ai_result, created = await sync_to_async(
                    lambda: AIProcessingResult.objects.get_or_create(
                        job=job,
                        segment_order=segment_order,
                        defaults={
                            "ai_provider": (
                                job.ai1_provider if ai_pass == 1 else job.ai2_provider
                            ),
                            "ai_model_name": (
                                job.ai1_model_name if ai_pass == 1 else job.ai2_model_name
                            ),
                            "processing_status": "pending",
                            "original_source": row["Source"],
                            "original_target": row["Target"],
                        },
                    )
                )()

                # Update with results
                ai_result.processing_status = "completed"

                if "Feedback Error" in row and pd.notna(row["Feedback Error"]):
                    ai_result.feedback_error = row["Feedback Error"]
                else:
                    # Process valid response
                    if ai_pass == 1:
                        ai_result.lqa_status = "Processed"
                        ai_result.edited_target = row.get("Edited Target", "")

                        # Process errors and their individual rationales
                        for i in range(1, 4):
                            category = row.get(f"Error_{i}_Category", "")
                            severity = row.get(f"Error_{i}_Severity", "")
                            rationale = row.get(f"Rationale_{i}", "")  # Get individual rationale
                            if pd.notna(category) and category:
                                setattr(ai_result, f"error_{i}_category", category)
                                setattr(ai_result, f"error_{i}_severity", severity)
                                setattr(ai_result, f"rationale_{i}", rationale)  # Save individual rationale

                    elif ai_pass == 2:
                        lqa_status = row.get("LQA_Status", "")
                        ai_result.lqa_status = lqa_status

                        # Only save if Accepted or Edited
                        if lqa_status in ["Accepted", "Edited"]:
                            if lqa_status == "Edited":
                                ai_result.edited_target = row.get("Edited Target", "")

                            # Process errors and their individual rationales
                            for i in range(1, 4):
                                category = row.get(f"Error_{i}_Category", "")
                                severity = row.get(f"Error_{i}_Severity", "")
                                rationale = row.get(f"Rationale_{i}", "")  # Get individual rationale
                                if pd.notna(category) and category:
                                    setattr(ai_result, f"error_{i}_category", category)
                                    setattr(ai_result, f"error_{i}_severity", severity)
                                    setattr(ai_result, f"rationale_{i}", rationale)  # Save individual rationale
                                    # Debug: show what's being saved
                                    logger.warning(f"  Saving error_{i}: category={category}, rationale={rationale[:50] if rationale else 'EMPTY'}...")
                        else:
                            # Skip Rejected segments
                            continue

                await sync_to_async(ai_result.save)()

        except Exception as e:
            logger.error(f"Error saving DataFrame results: {str(e)}")
            raise

    @classmethod
    async def _handle_processing_failure(cls, job: Job, ai_pass: int, error: str):
        """Handle AI processing failure"""
        try:
            job.status = "failed"
            # Keep stages as AI Processing since it failed during AI stage
            await sync_to_async(job.save)()

            logger.error(
                f"AI processing failed for job {job.id}, pass {ai_pass}: {error}"
            )

        except Exception as e:
            logger.error(f"Error handling processing failure: {str(e)}")

    @classmethod
    async def _complete_processing(cls, job: Job):
        """Complete AI processing"""
        try:
            ai_results_count = await sync_to_async(
                lambda: AIProcessingResult.objects.filter(
                    job=job, processing_status="completed"
                ).count()
            )()

            if ai_results_count == 0:
                # No errors found - set status to Done and keep stage as AI Processing
                job.status = "Done"
                job.stages = "AI Processing"
                job.ai_processing_status = "completed"
                logger.info(
                    f"AI processing completed with no errors for job {job.id} - status set to Done"
                )
            else:
                # Errors found - move to next stage
                job.status = "running"
                job.stages = "Reviewer 1"
                job.ai_processing_status = "completed"
                # Don't un-skip a deliberately AI-only job (M-Editor / ContentQuo
                # pin reviewer_1 to "skipped"). Overwriting it to "pending" here
                # would make complete_ai_processing_stage route the job to a
                # never-assigned Reviewer 1 and park it forever.
                if job.reviewer_1_status != "skipped":
                    job.reviewer_1_status = "pending"
                logger.info(
                    f"AI processing completed with {ai_results_count} errors for job {job.id} - moving to Reviewer 1"
                )

            await sync_to_async(job.save)()
            logger.info(f"AI processing completed successfully for job {job.id}")

        except Exception as e:
            logger.error(f"Error completing processing: {str(e)}")

    @classmethod
    def format_tb_matches(cls, matches: List[Dict[str, Any]]) -> str:
        """
        Format TB matches for DataFrame display (MosAIQ-LQA compatible)
        """
        if not isinstance(matches, (list, tuple)) or len(matches) == 0:
            return "No TB matches found"

        lines = ["TB matches:"]
        for match in matches:
            source = match.get("source_term", "")
            target = match.get("target_term", "")
            lines.append(f"  • Source term: {source}")
            lines.append(f"    Target term: {target}\n")
        return "\n".join(lines)

    @classmethod
    async def _build_task_config_ai1(
        cls,
        provider,
        model_name: str,
        source_lang: str,
        target_lang: str,
        style_guide: str = None,
        batch_size: int = 50,
        translation_memory_context: str = None,
        repeated_error_severity_policy: str = None,
    ) -> TaskConfig:
        """
        Build TaskConfig for AI1 (error detection) - always uses agent_1 prompts

        ``translation_memory_context`` is substituted into the ``$translation_memory``
        placeholder in the system prompt. Empty string when no TM is attached
        or no rows match the file's source segments.
        """
        try:
            if provider is None or not model_name:
                raise ValueError(
                    "AI1 provider and model are not assigned to this job. Please assign an AI provider and model before processing."
                )
            logger.info(
                f"Building TaskConfig for AI1 (error detection) model: {model_name}"
            )

            # AI1 always uses agent_1 prompts for error detection
            system_prompt_name = "system_agent_1"
            user_prompt_name = "user_agent_1"

            system_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                name=system_prompt_name, prompt_type="system", is_active=True
            )
            user_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                name=user_prompt_name, prompt_type="user", is_active=True
            )

            # Get the first active prompt
            system_prompt = await sync_to_async(lambda: system_prompt_obj.first())()
            user_prompt = await sync_to_async(lambda: user_prompt_obj.first())()

            if not system_prompt or not user_prompt:
                raise ValueError(
                    f"Missing AI1 prompts: system='{system_prompt_name}', user='{user_prompt_name}'"
                )

            logger.info(
                f"Found AI1 prompts: system='{system_prompt.name}', user='{user_prompt.name}'"
            )

            # Process system prompt with variables
            system_content = system_prompt.content
            system_content = system_content.replace("$source_lang", source_lang)
            system_content = system_content.replace("$target_lang", target_lang)
            system_content = system_content.replace(
                "$lang_specific_guidelines", style_guide or ""
            )
            system_content = system_content.replace(
                "$translation_memory", translation_memory_context or ""
            )
            system_content = cls._append_repeated_error_severity_instruction(
                system_content,
                repeated_error_severity_policy,
            )

            # Process user prompt template with variables
            user_content = user_prompt.content
            user_content = user_content.replace("$source_lang", source_lang)
            user_content = user_content.replace("$target_lang", target_lang)

            # Get API key for the model
            provider_cfg = {}
            api_key = await get_api_key(model_name, provider_cfg)

            logger.info(
                f"AI1 TaskConfig built successfully for model: {model_name}, batch_size={batch_size}"
            )

            return cls.TaskConfig(
                source_lang=source_lang,
                target_lang=target_lang,
                model=model_name,
                api_key=api_key,
                temp=0,
                prompt=user_content,
                system=system_content,
                batch_size=batch_size,
                wait_seconds=1,
            )

        except Exception as e:
            logger.error(
                f"Error building AI1 TaskConfig for model {model_name if 'model_name' in locals() else 'None'}: {str(e)}"
            )
            raise

    @classmethod
    async def _build_task_config_ai2(
        cls,
        provider,
        model_name: str,
        source_lang: str,
        target_lang: str,
        style_guide: str = None,
        batch_size: int = 50,
        translation_memory_context: str = None,
        repeated_error_severity_policy: str = None,
    ) -> TaskConfig:
        """
        Build TaskConfig for AI2 (review) - always uses agent_2 prompts

        ``translation_memory_context`` is substituted into the ``$translation_memory``
        placeholder in the system prompt. See ``_build_task_config_ai1``.
        """
        try:
            if provider is None or not model_name:
                raise ValueError(
                    "AI2 provider and model are not assigned to this job. Please assign an AI provider and model before processing."
                )
            logger.info(f"Building TaskConfig for AI2 (review) model: {model_name}")

            # AI2 always uses agent_2 prompts for review
            system_prompt_name = "system_agent_2"
            user_prompt_name = "user_agent_2"

            system_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                name=system_prompt_name, prompt_type="system", is_active=True
            )
            user_prompt_obj = await sync_to_async(Prompt.objects.filter)(
                name=user_prompt_name, prompt_type="user", is_active=True
            )

            # Get the first active prompt
            system_prompt = await sync_to_async(lambda: system_prompt_obj.first())()
            user_prompt = await sync_to_async(lambda: user_prompt_obj.first())()

            if not system_prompt or not user_prompt:
                raise ValueError(
                    f"Missing AI2 prompts: system='{system_prompt_name}', user='{user_prompt_name}'"
                )

            logger.info(
                f"Found AI2 prompts: system='{system_prompt.name}', user='{user_prompt.name}'"
            )

            # Process system prompt with variables
            system_content = system_prompt.content
            system_content = system_content.replace("$source_lang", source_lang)
            system_content = system_content.replace("$target_lang", target_lang)
            system_content = system_content.replace(
                "$lang_specific_guidelines", style_guide or ""
            )
            system_content = system_content.replace(
                "$translation_memory", translation_memory_context or ""
            )
            system_content = cls._append_repeated_error_severity_instruction(
                system_content,
                repeated_error_severity_policy,
            )

            # Process user prompt template with variables
            user_content = user_prompt.content
            user_content = user_content.replace("$source_lang", source_lang)
            user_content = user_content.replace("$target_lang", target_lang)

            # Get API key for the model
            provider_cfg = {}
            api_key = await get_api_key(model_name, provider_cfg)

            logger.info(
                f"AI2 TaskConfig built successfully for model: {model_name}, batch_size={batch_size}"
            )

            return cls.TaskConfig(
                source_lang=source_lang,
                target_lang=target_lang,
                model=model_name,
                api_key=api_key,
                temp=0,
                prompt=user_content,
                system=system_content,
                batch_size=batch_size,
                wait_seconds=1,
            )

        except Exception as e:
            logger.error(
                f"Error building AI2 TaskConfig for model {model_name if 'model_name' in locals() else 'None'}: {str(e)}"
            )
            raise

    @classmethod
    async def _segments_to_dataframe_simple(
        cls, segments_data: List[Dict[str, Any]], source_column: str, target_column: str
    ) -> pd.DataFrame:
        """
        Convert segments data to DataFrame using pre-fetched column names
        """
        try:
            logger.info(f"Converting {len(segments_data)} segments to DataFrame...")

            data = []
            for segment in segments_data:
                segment_order = segment.get("segment_order")

                row = {
                    "Segment ID": segment_order,
                    "Source": segment.get(
                        source_column, segment.get("source_text", "")
                    ),
                    "Target": segment.get(
                        target_column, segment.get("target_text", "")
                    ),
                    "TB Matches": [],  # Simplified for now
                }
                data.append(row)

            df = pd.DataFrame(data)
            logger.info(f"DataFrame created successfully with {len(df)} rows")

            return df

        except Exception as e:
            logger.error(f"Error converting segments to DataFrame: {str(e)}")
            import traceback

            logger.error(f"Full traceback: {traceback.format_exc()}")
            return pd.DataFrame()

    @classmethod
    async def _run_lqa_review_pass_async_with_immediate_save_simple(
        cls,
        job_id: int,
        df: pd.DataFrame,
        cfg: TaskConfig,
        batch_size: int,
        wait_seconds: int,
        provider,
        model_name: str,
    ):
        """
        Run review pass LQA with immediate saving using pre-fetched data
        """
        if len(df) == 0:
            logger.info("No rows to process")
            return df

        logger.info(
            f"Starting review pass processing: {len(df)} rows, batch_size={batch_size}"
        )
        start_time = time.time()

        # Get LLM runner
        runner = cls._llm_runner(cfg.model)
        logger.info(f"LLM runner loaded for model: {cfg.model}")

        # Process first row for warm-up
        logger.info("Processing first row for warm-up...")
        first_prompt = [cls._prompt_review(df.iloc[0], cfg)]

        first_start = time.time()
        resp = await runner(
            api_key=cfg.api_key,
            llm_model=cfg.model,
            temp=cfg.temp,
            prompt_parts_list=first_prompt,
        )
        first_time = time.time() - first_start
        logger.info(f"First row processed in {first_time:.2f}s")

        cls._apply_review(df, 0, resp[0])

        # Check if first row should be saved immediately
        if cls._should_save_segment(df.iloc[0]):
            save_start = time.time()
            await cls._save_single_segment_result_simple(
                job_id, df.iloc[0], 2, provider, model_name
            )
            save_time = time.time() - save_start
            logger.info(f"First row saved in {save_time:.2f}s")

        # Process remaining rows in batches
        if len(df) > 1:
            total_batches = (len(df) - 1 + batch_size - 1) // batch_size
            logger.info(
                f"Processing {len(df) - 1} remaining rows in {total_batches} batches..."
            )

            for batch_num, start in enumerate(range(1, len(df), batch_size), 1):
                batch_start_time = time.time()
                end = min(start + batch_size, len(df))
                batch_idx = list(range(start, end))
                batch_rows = df.iloc[start:end]

                logger.info(
                    f"Processing review batch {batch_num}/{total_batches}: rows {start}-{end-1} ({len(batch_rows)} rows)"
                )

                # Build prompts
                prompt_build_start = time.time()
                prompt_parts = [
                    cls._prompt_review(r, cfg) for _, r in batch_rows.iterrows()
                ]
                prompt_build_time = time.time() - prompt_build_start
                logger.info(f"  Review prompts built in {prompt_build_time:.2f}s")

                # Call AI provider
                ai_start = time.time()
                responses = await runner(
                    api_key=cfg.api_key,
                    llm_model=cfg.model,
                    temp=cfg.temp,
                    prompt_parts_list=prompt_parts,
                )
                ai_time = time.time() - ai_start
                logger.info(
                    f"  Review AI responses received in {ai_time:.2f}s ({len(responses)} responses)"
                )

                # Apply responses and save immediately
                apply_start = time.time()
                save_count = 0
                for idx, resp in zip(batch_idx, responses):
                    cls._apply_review(df, idx, resp)

                    # Save immediately if segment should be saved
                    if cls._should_save_segment(df.iloc[idx]):
                        save_segment_start = time.time()
                        await cls._save_single_segment_result_simple(
                            job_id, df.iloc[idx], 2, provider, model_name
                        )
                        save_count += 1

                apply_time = time.time() - apply_start
                logger.info(
                    f"  Review responses applied and {save_count} segments saved in {apply_time:.2f}s"
                )

                batch_total_time = time.time() - batch_start_time
                logger.info(
                    f"  Review batch {batch_num} completed in {batch_total_time:.2f}s (prompt: {prompt_build_time:.2f}s, AI: {ai_time:.2f}s, apply+save: {apply_time:.2f}s)"
                )

                if end < len(df):
                    await asyncio.sleep(wait_seconds)

        total_time = time.time() - start_time
        logger.info(
            f"Review pass processing completed in {total_time:.2f}s for {len(df)} rows"
        )

        # Log summary of saved segments
        saved_count = await sync_to_async(
            lambda: AIProcessingResult.objects.filter(
                job_id=job_id, processing_status="completed"
            ).count()
        )()
        logger.info(f"Total segments saved to DB after review pass: {saved_count}")

        return df

    @classmethod
    async def _save_single_segment_result_simple(
        cls, job_id: int, row: pd.Series, ai_pass: int, provider, model_name: str
    ):
        """Save a single segment result immediately using pre-fetched data"""
        try:
            segment_order = row["Segment ID"]

            ai_result, created = await sync_to_async(
                lambda: AIProcessingResult.objects.get_or_create(
                    job_id=job_id,
                    segment_order=segment_order,
                    defaults={
                        "ai_provider": provider,
                        "ai_model_name": model_name,
                        "processing_status": "pending",
                        "original_source": row["Source"],
                        "original_target": row["Target"],
                    },
                )
            )()

            # Update with results
            ai_result.processing_status = "completed"

            if "Feedback Error" in row and pd.notna(row["Feedback Error"]):
                ai_result.feedback_error = row["Feedback Error"]
            else:
                # Process valid response
                ai_result.lqa_status = row.get("LQA_Status", "")

                if row.get("LQA_Status") in ["Accepted", "Edited"]:
                    ai_result.edited_target = row.get("Edited Target", "")

                    # Process errors and their individual rationales
                    for i in range(1, 4):
                        category = row.get(f"Error_{i}_Category", "")
                        severity = row.get(f"Error_{i}_Severity", "")
                        rationale = row.get(f"Rationale_{i}", "")  # Get individual rationale
                        if pd.notna(category) and category:
                            setattr(ai_result, f"error_{i}_category", category)
                            setattr(ai_result, f"error_{i}_severity", severity)
                            setattr(ai_result, f"rationale_{i}", rationale)  # Save individual rationale

            await sync_to_async(ai_result.save)()

            # Log successful save
            logger.info(
                f"Segment {segment_order} saved to DB for job {job_id} (AI{ai_pass}) - Status: {ai_result.lqa_status}"
            )

        except Exception as e:
            logger.error(f"Error saving single segment result: {str(e)}")
            raise

    @classmethod
    async def _save_paused_state(cls, job_id: int, job, a1_checkpoint: int = 0, a2_checkpoint: int = 0, total_segments: int = 0):
        """
        Persist paused state to DB after a stop signal or soft time limit.
        The Redis checkpoint keys have already been updated by the caller.
        """
        try:
            from apps.lqa.models import AIProcessingQueue
            job.ai_processing_status = "paused"
            await sync_to_async(job.save)(update_fields=["ai_processing_status"])

            # Update DB fallback checkpoint every time we pause
            queue_entry = await sync_to_async(
                lambda: AIProcessingQueue.objects.filter(job_id=job_id).first()
            )()
            if queue_entry:
                update_fields = []
                if a1_checkpoint:
                    queue_entry.a1_checkpoint = a1_checkpoint
                    update_fields.append("a1_checkpoint")
                if a2_checkpoint:
                    queue_entry.a2_checkpoint = a2_checkpoint
                    update_fields.append("a2_checkpoint")
                if total_segments > 0:
                    queue_entry.total_segments_count = total_segments
                    update_fields.append("total_segments_count")
                if update_fields:
                    await sync_to_async(queue_entry.save)(update_fields=update_fields)

            logger.info("Job %d paused. a1_checkpoint=%d a2_checkpoint=%d", job_id, a1_checkpoint, a2_checkpoint)
        except Exception as e:
            logger.error("Failed to save paused state for job %d: %s", job_id, e)

    @classmethod
    async def _save_model_failed_state(cls, job_id: int, job, maf):
        """
        Persist model_failed state to DB so the frontend can show the failure
        reason and the user can call switch-model to resume.
        """
        try:
            job.ai_processing_status = "model_failed"
            job.ai_failure_reason = f"Agent-{maf.agent} model '{maf.model_name}' failed: {maf.error_msg}"
            job.ai_failure_model = maf.model_name
            await sync_to_async(job.save)(update_fields=["ai_processing_status", "ai_failure_reason", "ai_failure_model"])
            logger.error(
                "Job %d: model_failed — Agent-%d model '%s': %s",
                job_id, maf.agent, maf.model_name, maf.error_msg,
            )
        except Exception as e:
            logger.error("Failed to save model_failed state for job %d: %s", job_id, e)

    @classmethod
    async def _complete_processing_simple(cls, job_id: int):
        """Complete AI processing using job_id"""
        try:
            ai_results_count = await sync_to_async(
                lambda: AIProcessingResult.objects.filter(
                    job_id=job_id, processing_status="completed"
                ).count()
            )()

            if ai_results_count == 0:
                # No errors found - keep main status as running, update ai_processing_status
                await sync_to_async(
                    lambda: Job.objects.filter(id=job_id).update(
                        stages="AI Processing", ai_processing_status="completed"
                    )
                )()
                logger.info(
                    f"AI processing completed with no errors for job {job_id} - ai_processing_status set to completed"
                )
            else:
                # Errors found - keep main status as running, move to next stage.
                # Don't un-skip a deliberately AI-only job (M-Editor / ContentQuo
                # pin reviewer_1 to "skipped"). Overwriting it to "pending" here
                # would make complete_ai_processing_stage route to a never-assigned
                # Reviewer 1 and park the job forever (never completing / no webhook).
                update_fields = {"stages": "Reviewer 1", "ai_processing_status": "completed"}
                preserve_skip = await sync_to_async(
                    lambda: Job.objects.filter(id=job_id, reviewer_1_status="skipped").exists()
                )()
                if not preserve_skip:
                    update_fields["reviewer_1_status"] = "pending"
                await sync_to_async(
                    lambda: Job.objects.filter(id=job_id).update(**update_fields)
                )()
                logger.info(
                    f"AI processing completed with {ai_results_count} errors for job {job_id} - moving to Reviewer 1"
                )

            logger.info(f"AI processing completed successfully for job {job_id}")

        except Exception as e:
            logger.error(f"Error completing processing: {str(e)}")

    @classmethod
    async def _set_job_failed(cls, job_id: int):
        """Set job status to failed using job_id"""
        try:
            await sync_to_async(
                lambda: Job.objects.filter(id=job_id).update(
                    ai_processing_status="failed"
                )
            )()
            logger.info(f"Job {job_id} status set to failed")
        except Exception as e:
            logger.error(f"Error setting job failed status: {str(e)}")

    @classmethod
    def get_processing_status(cls, job_id: int) -> Dict[str, Any]:
        """
        Get AI processing status and progress for a job

        Args:
            job_id: Job ID to get status for

        Returns:
            Dict with processing status and progress information
        """
        try:

            # Get job
            job = Job.objects.get(id=job_id, is_deleted=False)

            # Initialize response structure
            response = {
                "success": True,
                "job_id": job_id,
                "job_name": job.name,
                "ai_processing_status": job.ai_processing_status,
                "current_stage": job.stages,
                # Include failure reason so frontend can show model name without
                # needing to parse Celery state separately
                "ai_failure_reason": job.ai_failure_reason if job.ai_processing_status == "model_failed" else None,
                "progress": {
                    "percentage": 0,
                    "current_step": "Not started",
                    "segments": {
                        "total": 0,
                        "processed": 0,
                        "remaining": 0,
                        "successful": 0,
                        "failed": 0,
                    },
                },
                "task_info": {
                    "task_id": job.ai_processing_task_id,
                    "task_status": "NO_TASK",
                },
            }

            # Get Celery task status if task exists
            if job.ai_processing_task_id:
                try:
                    task_result = AsyncResult(job.ai_processing_task_id)
                    response["task_info"]["task_status"] = task_result.status

                    # Get progress from Celery task if available
                    if task_result.status == "PROGRESS":
                        task_info = task_result.info
                        if isinstance(task_info, dict):
                            response["progress"].update(task_info)
                    elif task_result.status == "SUCCESS":
                        response["progress"]["percentage"] = 100
                        response["progress"]["current_step"] = "Completed"
                    elif task_result.status == "FAILURE":
                        response["progress"]["current_step"] = "Failed"
                        response["error"] = str(task_result.info)
                    elif task_result.status == "MODEL_FAILED":
                        task_info = task_result.info or {}
                        response["progress"]["current_step"] = "Model failure — switch model to resume"
                        response["model_failure"] = {
                            "agent": task_info.get("agent"),
                            "model": task_info.get("model"),
                            "error": task_info.get("error"),
                        }

                except Exception as e:
                    logger.warning(
                        f"Could not get Celery task status for job {job_id}: {e}"
                    )

            # Get AI processing progress from task result or current status
            try:
                # For completed jobs, get actual processing statistics from task result
                if job.ai_processing_status == "completed":
                    if job.ai_processing_task_id:
                        try:
                            from celery.result import AsyncResult

                            task_result = AsyncResult(job.ai_processing_task_id)
                            if task_result.status == "SUCCESS" and task_result.result:
                                task_data = task_result.result
                                if (
                                    isinstance(task_data, dict)
                                    and "result" in task_data
                                ):
                                    result_data = task_data["result"]
                                    if isinstance(result_data, dict):
                                        total_processed = result_data.get(
                                            "total_segments_processed", 0
                                        )

                                        # For completed jobs: all segments processed, none remaining
                                        response["progress"]["segments"] = {
                                            "total": total_processed,
                                            "processed": total_processed,
                                            "remaining": 0,
                                        }
                                        response["progress"]["percentage"] = 100
                                        response["progress"][
                                            "current_step"
                                        ] = "Completed"
                                        return response
                        except Exception as e:
                            logger.warning(
                                f"Could not get detailed task results for job {job_id}: {e}"
                            )

                # For in-progress jobs, get progress from Celery task state
                elif (
                    job.ai_processing_status == "in-progress"
                    and job.ai_processing_task_id
                ):
                    try:
                        from celery.result import AsyncResult

                        task_result = AsyncResult(job.ai_processing_task_id)
                        if task_result.status == "PROGRESS" and task_result.info:
                            task_info = task_result.info
                            if isinstance(task_info, dict) and "segments" in task_info:
                                segments_info = task_info["segments"]
                                response["progress"]["segments"] = {
                                    "total": segments_info.get("total", 0),
                                    "processed": segments_info.get("processed", 0),
                                    "remaining": segments_info.get("remaining", 0),
                                }
                                response["progress"]["percentage"] = task_info.get(
                                    "percentage", 0
                                )
                                response["progress"]["current_step"] = task_info.get(
                                    "current_step", "Processing"
                                )
                                return response
                    except Exception as e:
                        logger.warning(
                            f"Could not get task progress for job {job_id}: {e}"
                        )

                # For paused/model_failed jobs, show checkpoint progress
                elif job.ai_processing_status in ("paused", "model_failed"):
                    from apps.lqa.models import AIProcessingQueue
                    queue_entry = AIProcessingQueue.objects.filter(job_id=job_id).order_by("-id").first()
                    total_segments = queue_entry.total_segments_count if queue_entry else 0

                    # Redis is primary source for checkpoint counts
                    a1_done = len(cache.get(f"lqa:job:{job_id}:a1_done") or [])
                    a2_done = len(cache.get(f"lqa:job:{job_id}:a2_done") or [])

                    # Fall back to DB checkpoint if Redis expired
                    if a1_done == 0 and a2_done == 0 and queue_entry:
                        a1_done = queue_entry.a1_checkpoint or 0
                        a2_done = queue_entry.a2_checkpoint or 0

                    # Agent-1 processes ALL segments; Agent-2 reviews only
                    # the error subset.  They are NOT additive — if Agent-2
                    # has started, Agent-1 already finished all segments.
                    if a2_done > 0:
                        # Paused during Agent-2: all segments processed by Agent-1
                        processed = total_segments
                        pct = 50 + int(a2_done / max(total_segments, 1) * 45)
                        step_detail = f"Paused during Agent-2 review ({a2_done} error segments reviewed)"
                    elif a1_done > 0:
                        # Paused during Agent-1
                        processed = a1_done
                        pct = 10 + int(a1_done / max(total_segments, 1) * 40)
                        step_detail = f"Paused during Agent-1 ({a1_done}/{total_segments} segments)"
                    else:
                        processed = 0
                        pct = 0
                        step_detail = "Paused"

                    remaining = max(total_segments - processed, 0)

                    if job.ai_processing_status == "model_failed":
                        step_detail = "Model failure — switch model to resume"

                    response["progress"] = {
                        "percentage": min(pct, 95),
                        "current_step": step_detail,
                        "segments": {
                            "total": total_segments,
                            "processed": processed,
                            "remaining": remaining,
                            "successful": processed,
                            "failed": 0,
                        },
                    }
                    return response

                # For pending/queued jobs, try to get segment data from context or file
                elif job.ai_processing_status in ["pending", "queued"]:
                    # Try to get segment count from the job's file
                    try:
                        if job.file_upload:
                            file_path = job.file_upload.file_source.path
                            file_extension = file_path.lower().split(".")[-1]
                            file_ext = f".{file_extension}"

                            # Read different file types
                            if file_extension == "parquet":
                                df = pd.read_parquet(file_path)
                            elif file_extension in ["xlsx", "xls"]:
                                df = pd.read_excel(file_path)
                            elif file_extension == "csv":
                                df = pd.read_csv(file_path)
                            elif file_ext in [".xlf", ".xliff", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                                # Use FileParserService for XLIFF files
                                file_type_map = {
                                    ".xlf": "xliff",
                                    ".xliff": "xliff",
                                    ".mqxliff": "mqxliff",
                                    ".sdlxliff": "sdlxliff",
                                    ".mxliff": "mxliff",
                                    ".xtmxliff": "xtmxliff",
                                }
                                file_type = file_type_map.get(file_ext)
                                if file_type:
                                    parse_file, _, _ = FileParserService.get_file_processor(file_type)
                                    df = parse_file(file_path)
                                else:
                                    raise ValueError(
                                        f"Unsupported XLIFF extension: {file_ext}"
                                    )
                            else:
                                raise ValueError(
                                    f"Unsupported file type: {file_extension}"
                                )

                            total_segments = len(df)

                            response["progress"]["segments"] = {
                                "total": total_segments,
                                "processed": 0,
                                "remaining": total_segments,
                            }
                            response["progress"]["percentage"] = 0
                            response["progress"]["current_step"] = "Pending"
                            return response
                    except Exception as e:
                        logger.warning(
                            f"Could not get segment count for pending job {job_id}: {e}"
                        )

                    # Fallback if we can't get segment data
                    response["progress"]["segments"] = {
                        "total": 0,
                        "processed": 0,
                        "remaining": 0,
                    }
                    response["progress"]["percentage"] = 0
                    response["progress"]["current_step"] = "Pending"
                    return response

                # Fallback: assume no progress
                response["progress"]["segments"] = {
                    "total": 0,
                    "processed": 0,
                    "remaining": 0,
                }
                response["progress"]["percentage"] = 0

            except Exception as e:
                logger.warning(f"Could not get segment counts for job {job_id}: {e}")

            # Update current step based on AI processing status
            if job.ai_processing_status == "pending":
                response["progress"]["current_step"] = "Pending"
            elif job.ai_processing_status == "queued":
                response["progress"]["current_step"] = "Queued for processing"
            elif job.ai_processing_status == "in-progress":
                response["progress"]["current_step"] = "Processing segments"
            elif job.ai_processing_status == "completed":
                response["progress"]["current_step"] = "Completed"
                response["progress"]["percentage"] = 100
            elif job.ai_processing_status == "failed":
                response["progress"]["current_step"] = "Failed"

            # Get queue information if job is queued
            if job.ai_processing_status == "queued":
                try:
                    from apps.lqa.models import AIProcessingQueue

                    queue_entry = AIProcessingQueue.objects.filter(
                        job=job, status__in=["pending", "processing"]
                    ).first()

                    if queue_entry:
                        response["queue_info"] = {
                            "status": queue_entry.status,
                            "position": queue_entry.position,
                            "priority": queue_entry.priority,
                            "created_at": queue_entry.created_at,
                            "queue_entry_id": queue_entry.id,
                        }
                except Exception as e:
                    logger.warning(
                        f"Could not get queue information for job {job_id}: {e}"
                    )

            return response

        except Job.DoesNotExist:
            return {"success": False, "error": f"Job with ID {job_id} not found"}
        except Exception as e:
            logger.error(f"Error getting processing status for job {job_id}: {str(e)}")
            return {"success": False, "error": f"Internal error: {str(e)}"}

    # ────────────────────────────────────────────────────────────────────────
    #  New pipeline helpers
    # ────────────────────────────────────────────────────────────────────────

    @classmethod
    def _convert_row_from_errors(cls, row: pd.Series) -> str:
        """
        Build the lqa_results string for the Agent-2 prompt from the new
        Agent1_Errors list column (replaces the old _convert_row which read
        flat Error_N_Category / Error_N_Severity columns).
        """
        errors = row.get("Agent1_Errors") or []
        blocks = []
        for i, err in enumerate(errors, 1):
            cat = err.get("category", "") or ""
            sev = err.get("severity", "") or ""
            rat = err.get("rationale", "") or ""
            if not cat and not sev:
                continue
            block = f"Error {i}:\nError Category: {cat}\nSeverity: {sev}"
            if rat:
                block += f"\nRationale: {rat}"
            blocks.append(block)

        edited_target = row.get("Agent1_Edited_Target", "") or ""
        return "\n".join(blocks) + f"\n\nEdited Target: {edited_target}"

    @classmethod
    def _prompt_review_v2(cls, row: pd.Series, cfg) -> Dict[str, str]:
        """
        Build the Agent-2 review prompt using the new pipeline column structure
        (Agent1_Errors list + Agent1_Edited_Target).
        """
        tb = cls.format_tb_matches(row.get("TB Matches") or [])
        return {
            "system": cls._render_tmpl(cfg.system),
            "prompt": cls._render_tmpl(
                cfg.prompt,
                source_lang=cfg.source_lang,
                target_lang=cfg.target_lang,
                source=row["Source"],
                target=row["Target"],
                lqa_results=cls._convert_row_from_errors(row),
                tb_matches=tb,
            ),
        }

    @classmethod
    def _persisted_segment_orders(cls, job_id: int) -> set:
        """Segment orders that already have a durably-saved
        ``AIProcessingResult`` row for this job.

        This is the SOURCE OF TRUTH for resume. A segment is "done" only
        when its result is persisted — never merely because the Redis
        checkpoint (``_A1_DONE_KEY`` / ``_A2_DONE_KEY``) marked it
        Agent-1-detected. The checkpoint advances (every 50 completions)
        *before* rows are saved, so resuming against it silently drops
        segments whose results were never persisted (e.g. a crash between
        detection and the end-of-run save, then the DB-error auto-resume in
        ``ai_processing_task``). Resuming against this set instead
        reprocesses anything without a row — self-healing.
        """
        return set(
            AIProcessingResult.objects.filter(job_id=job_id)
            .values_list("segment_order", flat=True)
        )

    @classmethod
    async def _save_pipeline_results(
        cls,
        job_id: int,
        df: pd.DataFrame,
        provider,
        model_name: str,
    ) -> int:
        """
        Persist Agent-2 results to AIProcessingResult.

        Only rows where Agent2_Status is "Accepted" or "Edited" are written.
        Rejected and Error rows are silently skipped (no DB record created).

        Maps:
            Agent2_Status   → lqa_status
            Final_Target    → edited_target
            Source          → original_source
            Target          → original_target
            Final_Errors[0] → error_1_category / error_1_severity / rationale_1
            Final_Errors[1] → error_2_category / error_2_severity / rationale_2
            Final_Errors[2] → error_3_category / error_3_severity / rationale_3

        Returns the number of rows saved.
        """
        saved = 0
        for _, row in df.iterrows():
            status = row.get("Agent2_Status", "") or ""
            if status not in ("Accepted", "Edited"):
                continue

            segment_order = row["Segment ID"]
            try:
                ai_result, _ = await sync_to_async(
                    lambda seg=segment_order, src=row["Source"], tgt=row["Target"]: (
                        AIProcessingResult.objects.get_or_create(
                            job_id=job_id,
                            segment_order=seg,
                            defaults={
                                "ai_provider": provider,
                                "ai_model_name": model_name,
                                "processing_status": "pending",
                                "original_source": src,
                                "original_target": tgt,
                            },
                        )
                    )
                )()

                ai_result.processing_status = "completed"
                ai_result.lqa_status = status
                ai_result.edited_target = row.get("Final_Target", "") or ""

                final_errors = row.get("Final_Errors") or []
                for i, err in enumerate(final_errors[:3], 1):
                    setattr(ai_result, f"error_{i}_category", err.get("category", "") or "")
                    setattr(ai_result, f"error_{i}_severity", err.get("severity", "") or "")
                    setattr(ai_result, f"rationale_{i}", err.get("rationale", "") or "")

                await sync_to_async(ai_result.save)()
                saved += 1
                logger.info(
                    "Saved segment %s for job %s — status: %s",
                    segment_order, job_id, status,
                )
            except Exception as exc:
                logger.error(
                    "Failed to save segment %s for job %s: %s",
                    segment_order, job_id, exc,
                )

        return saved

    @classmethod
    async def _ensure_all_segments_have_results(
        cls,
        job_id: int,
        df: pd.DataFrame,
        provider,
        model_name: str,
    ) -> int:
        """
        Backstop pass: ensure every segment in the input ``df`` has an
        ``AIProcessingResult`` row, creating clean placeholders for the ones
        the main pipeline didn't write.

        The main path (``_save_pipeline_results``) only writes rows where
        Agent-2 returned Accepted or Edited. Two groups of segments never get
        a row from that path:

          1. Segments where Agent-1 found no errors at all — they never go to
             Agent-2.
          2. Segments where Agent-2 rejected Agent-1's flag — silently skipped.

        Both are legitimate "clean by AI" outcomes from a vendor's point of
        view: there's no error to review. Without a row, downstream views
        (R1 / Translator / R2 / Arbitrator lists) can't surface them at all,
        even with ``error_filter=all``.

        This method uses ``get_or_create`` so it's safe to run after the main
        save: rows already written by ``_save_pipeline_results`` stay
        untouched (the ``defaults={...}`` block only applies on creation).

        Returns the number of NEW rows created (existing rows are not
        counted).
        """
        created_count = 0
        for _, row in df.iterrows():
            segment_order = row.get("Segment ID")
            if segment_order is None:
                continue
            source_text = row.get("Source", "") or ""
            target_text = row.get("Target", "") or ""
            try:
                _ai_result, was_created = await sync_to_async(
                    lambda seg=segment_order, src=source_text, tgt=target_text: (
                        AIProcessingResult.objects.get_or_create(
                            job_id=job_id,
                            segment_order=seg,
                            defaults={
                                "ai_provider": provider,
                                "ai_model_name": model_name,
                                "processing_status": "completed",
                                "lqa_status": "Clean",
                                "original_source": src,
                                "original_target": tgt,
                            },
                        )
                    )
                )()
                if was_created:
                    created_count += 1
            except Exception as exc:
                logger.error(
                    "Failed to seed clean placeholder for segment %s on job %s: %s",
                    segment_order, job_id, exc,
                )
        return created_count

    @staticmethod
    def _has_meaningful_text(raw: Any) -> bool:
        if raw is None:
            return False
        text_only = re.sub(r"<[^>]+>", "", str(raw))
        return bool(text_only.strip())

    @classmethod
    async def _save_untranslated_skipped_results(
        cls,
        job_id: int,
        df_skipped: pd.DataFrame,
        provider,
        model_name: str,
    ) -> int:
        """
        Persist non-AI untranslated rows so they appear in AI scorecard.
        """
        saved = 0
        rationale = (
            "Target text is missing in both <target> and <alt-trans>; "
            "segment was skipped from AI evaluation."
        )

        for _, row in df_skipped.iterrows():
            segment_order = row.get("Segment ID")
            if segment_order is None:
                continue

            try:
                seg_int = int(segment_order)
            except (TypeError, ValueError):
                logger.warning(
                    "Skipping untranslated marker for non-numeric segment id '%s' in job %s",
                    segment_order, job_id,
                )
                continue

            src = row.get("Source", "") or ""
            tgt = row.get("Target", "") or ""

            try:
                ai_result, _ = await sync_to_async(
                    lambda: AIProcessingResult.objects.get_or_create(
                        job_id=job_id,
                        segment_order=seg_int,
                        defaults={
                            "ai_provider": provider,
                            "ai_model_name": model_name,
                            "processing_status": "pending",
                            "original_source": src,
                            "original_target": tgt,
                        },
                    )
                )()

                ai_result.ai_provider = provider
                ai_result.ai_model_name = model_name
                ai_result.processing_status = "completed"
                ai_result.lqa_status = "Rejected"
                ai_result.original_source = src
                ai_result.original_target = tgt
                ai_result.edited_target = tgt
                ai_result.error_1_category = "Untranslated Error"
                ai_result.error_1_severity = "Major"
                ai_result.rationale_1 = rationale
                ai_result.error_2_category = ""
                ai_result.error_2_severity = ""
                ai_result.rationale_2 = ""
                ai_result.error_3_category = ""
                ai_result.error_3_severity = ""
                ai_result.rationale_3 = ""
                await sync_to_async(ai_result.save)()
                saved += 1
            except Exception as exc:
                logger.error(
                    "Failed to save untranslated marker for segment %s in job %s: %s",
                    seg_int, job_id, exc,
                )

        return saved

    @classmethod
    async def _process_job_async_with_context_and_progress(
        cls, job_id: int, context_data: dict, progress_callback=None, resume: bool = False
    ):
        """
        Process job with AI and progress tracking.

        Uses the new async pipeline (run_agent1_async / run_agent2_async) with
        asyncio.gather + Semaphore for true concurrent LLM calls.

        Args:
            job_id:            Job ID to process.
            context_data:      Dict with keys: segments_data, style_guide,
                               source_language, target_language.
            progress_callback: Optional callable(dict) for Celery progress updates.
            resume:            If True, load Redis checkpoint and skip already-done segments.

        Returns:
            Dict with processing summary. Key "status" is one of:
            "completed" | "paused" | "model_failed"
        """
        from django.core.cache import cache
        from apps.lqa.pipeline import StopRequested, ModelAuthFailure

        # Redis key constants for this job
        _A1_DONE_KEY  = f"lqa:job:{job_id}:a1_done"
        _A2_DONE_KEY  = f"lqa:job:{job_id}:a2_done"
        _STOP_KEY     = f"lqa:job:{job_id}:stop"
        _CANCEL_KEY   = f"lqa:job:{job_id}:cancel"

        # Shared state for checkpoint tracking (mutated in callbacks below)
        a1_completed_ids: list = []
        a2_completed_ids: list = []

        try:
            action = "Resuming" if resume else "Starting"
            logger.info("=== %s MosAIQ-LQA async processing for job %d ===", action, job_id)

            from django.db import close_old_connections, connections
            from apps.lqa.utils.db_utils import db_retry

            def _log_event(step, message, level="INFO", details=None, agent_id=""):
                try:
                    from apps.jobs.models import JobLog
                    JobLog.objects.create(
                        job_id=job_id, level=level, step=step,
                        message=message, details=details or {},
                        agent_identifier=agent_id,
                    )
                except Exception:
                    pass

            _log_event_async = sync_to_async(_log_event, thread_sensitive=False)

            # ── 1. Load job using db_retry ────────────────────────────────
            # db_retry wraps the sync function internally and calls
            # close_old_connections() INSIDE the worker thread, which is
            # required because Django connections are thread-local. Calling
            # close_old_connections() in the event loop thread (as before)
            # had no effect on the sync_to_async worker threads, causing
            # "connection already closed" errors when threads were reused
            # across asyncio.run() calls (i.e. between consecutive jobs).
            job = await db_retry(
                lambda: Job.objects.select_related(
                    "ai1_provider", "ai2_provider"
                ).get(id=job_id, is_deleted=False)
            )

            ai1_provider    = job.ai1_provider
            ai1_model_name  = job.ai1_model_name
            ai2_provider    = job.ai2_provider
            ai2_model_name  = job.ai2_model_name
            source_column   = job.source_column
            target_column   = job.target_column
            concurrency     = getattr(job, "ai_batch_size", 300)

            segments_data    = context_data.get("segments_data", [])
            style_guide      = context_data.get("style_guide")
            source_language  = context_data.get("source_language", "en")
            target_language  = context_data.get("target_language", "en")
            total_segments   = len(segments_data) if segments_data else 0
            untranslated_skipped = 0

            logger.info(
                "Job %d: AI1=%s AI2=%s concurrency=%d segments=%d resume=%s",
                job_id, ai1_model_name, ai2_model_name, concurrency, total_segments, resume,
            )

            # ── 2. Emit initial progress ───────────────────────────────────
            if progress_callback:
                progress_callback({
                    "percentage": 5,
                    "current_step": f"Loaded {total_segments} segments for processing",
                    "segments": {"total": total_segments, "processed": 0, "remaining": total_segments},
                })

            # ── 3. Update job status + cache total_segments on queue entry ──
            close_old_connections()
            job.status = "running"
            job.stages = "ai1_processing"
            job.ai_processing_status = "in-progress"
            await sync_to_async(job.save)()

            # Persist total_segments to the queue entry so the status API
            # can always report it accurately (even after pause/resume).
            try:
                from apps.lqa.models import AIProcessingQueue as _APQ
                _qe = await sync_to_async(
                    lambda: _APQ.objects.filter(job_id=job_id).order_by("-id").first()
                )()
                if _qe and _qe.total_segments_count != total_segments and total_segments > 0:
                    _qe.total_segments_count = total_segments
                    await sync_to_async(_qe.save)(update_fields=["total_segments_count"])
            except Exception:
                pass  # non-critical, don't block processing

            # ── 4. Build TaskConfigs ───────────────────────────────────────
            # Pre-filter the job's Translation Memory by source-overlap with
            # the file segments. Empty string when no TM attached or no
            # matches; the prompt's $translation_memory placeholder will be
            # blank in that case.
            try:
                from apps.translation_memory.services import (
                    TranslationMemoryMatchingService,
                )
                tm_segment_sources = [
                    (s.get("Source") or s.get("source") or "")
                    for s in (segments_data or [])
                ]
                tm_context = await sync_to_async(
                    TranslationMemoryMatchingService.build_prompt_context
                )(job, tm_segment_sources)
            except Exception as tm_exc:
                logger.warning(
                    "TM context build failed for job %d (non-fatal): %s",
                    job_id,
                    tm_exc,
                )
                tm_context = ""

            repeated_error_severity_policy = (
                await cls._get_job_repeated_error_severity_policy(job)
            )

            agent1_cfg = await cls._build_task_config_ai1(
                ai1_provider, ai1_model_name,
                source_language, target_language,
                style_guide, concurrency,
                translation_memory_context=tm_context,
                repeated_error_severity_policy=repeated_error_severity_policy,
            )
            df = await cls._segments_to_dataframe_simple(
                segments_data, source_column, target_column
            )

            # Remove segments that still have no target text after parser fallback
            # (<target> and <alt-trans> both empty) and store them as untranslated.
            if not df.empty:
                missing_target_mask = ~df["Target"].apply(cls._has_meaningful_text)
                df_untranslated = df[missing_target_mask].copy().reset_index(drop=True)
                untranslated_skipped = len(df_untranslated)
                if untranslated_skipped > 0:
                    await cls._save_untranslated_skipped_results(
                        job_id, df_untranslated, ai1_provider, ai1_model_name
                    )
                    df = df[~missing_target_mask].copy().reset_index(drop=True)
                    logger.info(
                        "Job %d: skipped %d untranslated segments before AI",
                        job_id, untranslated_skipped,
                    )

            # If everything is untranslated, finish without calling AI models.
            if df.empty:
                cache.delete(_A1_DONE_KEY)
                cache.delete(_A2_DONE_KEY)
                cache.delete(_STOP_KEY)
                await cls._complete_processing_simple(job_id)
                if progress_callback:
                    progress_callback({
                        "percentage": 100,
                        "current_step": "No translatable target segments found; marked as untranslated",
                        "segments": {"total": total_segments, "processed": total_segments, "remaining": 0},
                    })
                return {
                    "total_segments_processed": total_segments,
                    "segments_with_errors": 0,
                    "results_saved_to_db": untranslated_skipped,
                    "ai2_accepted": 0,
                    "ai2_rejected": 0,
                    "ai2_edited": 0,
                    "untranslated_skipped": untranslated_skipped,
                    "status": "completed",
                }

            # ── 4b. Resume: skip only segments that are ALREADY PERSISTED ──
            # The DB (AIProcessingResult rows) is the source of truth — NOT
            # the Redis checkpoint. The checkpoint records Agent-1 detection
            # and advances (every 50) before any row is saved; trusting it to
            # skip work silently drops segments whose results were never
            # persisted (the "first 100 missing" bug, triggered by the
            # DB-error auto-resume in ai_processing_task). Skipping only
            # persisted segments makes resume self-healing — anything without
            # a row is reprocessed, so no segment is ever dropped.
            if resume:
                a1_done_set = await sync_to_async(cls._persisted_segment_orders)(job_id)
                a1_completed_ids.extend(sorted(a1_done_set))
                if a1_done_set:
                    before = len(df)
                    df = df[~df["Segment ID"].isin(a1_done_set)].copy().reset_index(drop=True)
                    logger.info("Resume: skipping %d already-persisted segments, %d remaining",
                                before - len(df), len(df))
            else:
                a1_done_set = set()

            # ── 4c. Stop event + background Redis poller ───────────────────
            stop_event = asyncio.Event()

            async def _stop_poller():
                """Poll Redis every 1s and set stop_event when the stop flag appears."""
                from asgiref.sync import sync_to_async
                _cache_get = sync_to_async(cache.get)
                while not stop_event.is_set():
                    await asyncio.sleep(1)
                    try:
                        if await _cache_get(_STOP_KEY) == "1":
                            stop_event.set()
                            logger.info("Job %d: stop signal detected — setting stop_event", job_id)
                            return
                    except Exception:
                        pass  # never let poller crash the pipeline

            def _a1_done_callback(segment_order: int):
                a1_completed_ids.append(segment_order)
                count = len(a1_completed_ids)
                # Write checkpoint to Redis every 50 completions
                if count % 50 == 0:
                    cache.set(_A1_DONE_KEY, a1_completed_ids, timeout=86400)

            # ── 5. Agent 1 — concurrent error detection ────────────────────
            if progress_callback:
                progress_callback({
                    "percentage": 10,
                    "current_step": "Starting Agent-1 (error detection)",
                    "segments": {"total": total_segments, "processed": 0, "remaining": total_segments},
                    "agent1": {"completed": 0, "total": total_segments},
                    "agent2": {"completed": 0, "total": 0},
                })

            runner1 = cls._llm_runner(agent1_cfg.model)
            await _log_event_async(
                "agent1", f"Agent 1 started — model: {ai1_model_name}, segments: {len(df)}",
                details={"model": ai1_model_name, "total_segments": len(df), "concurrency": concurrency},
                agent_id="agent1",
            )

            # a1_already_done carries the checkpoint offset so progress is cumulative
            a1_already_done = len(a1_done_set)

            def _a1_progress(done, total):
                if progress_callback and total > 0:
                    # total = remaining segments in this run; add checkpoint offset for
                    # true cumulative counts
                    total_run = total + a1_already_done
                    cumulative_done = done + a1_already_done
                    pct = int(cumulative_done / total_segments * 50) if total_segments > 0 else 0
                    pct = max(10, min(50, pct))  # clamp to Agent-1 range 10–50%
                    progress_callback({
                        "percentage": pct,
                        "current_step": f"Agent-1 processing {cumulative_done}/{total_segments} segments",
                        "segments": {
                            "total": total_segments,
                            "processed": cumulative_done,
                            "remaining": total_segments - cumulative_done,
                        },
                        "agent1": {"completed": cumulative_done, "total": total_segments},
                        "agent2": {"completed": 0, "total": 0},
                    })

            poller_task = asyncio.create_task(_stop_poller())
            try:
                df = await run_agent1_async(
                    df,
                    agent1_cfg,
                    runner1,
                    build_prompt=cls._prompt_first,
                    concurrency=concurrency,
                    progress_callback=_a1_progress,
                    stop_event=stop_event,
                    done_callback=_a1_done_callback,
                )
            except StopRequested:
                # Check if this is a cancel (not just a pause)
                is_cancel = cache.get(_CANCEL_KEY)
                if is_cancel:
                    logger.info("Job %d: cancelled by user — skipping paused state", job_id)
                    cache.delete(_CANCEL_KEY)
                    cache.delete(_STOP_KEY)
                    cache.delete(_A1_DONE_KEY)
                    return {"status": "cancelled"}
                # User paused — save final checkpoint
                cache.set(_A1_DONE_KEY, a1_completed_ids, timeout=86400)
                await cls._save_paused_state(job_id, job, a1_checkpoint=len(a1_completed_ids), total_segments=total_segments)
                return {"status": "paused", "pct": 10 + int(len(a1_completed_ids) / max(total_segments, 1) * 40)}
            except ModelAuthFailure as maf:
                cache.set(_A1_DONE_KEY, a1_completed_ids, timeout=86400)
                await cls._save_model_failed_state(job_id, job, maf)
                return {"status": "model_failed", "agent": maf.agent, "model": maf.model_name, "error": maf.error_msg}
            finally:
                poller_task.cancel()

            # ── 6. Filter rows that have errors for Agent 2 ────────────────
            has_error = df["Agent1_Errors"].apply(lambda x: bool(x and len(x) > 0))
            df_errors = df[has_error].copy().reset_index(drop=True)
            logger.info("Rows forwarded to Agent-2: %d", len(df_errors))

            a1_success = int((df["Agent1_Status"] == "Success").sum())
            a1_errors = int((df["Agent1_Status"] == "Error").sum())
            await _log_event_async(
                "agent1", f"Agent 1 completed — success: {a1_success}, errors: {a1_errors}, forwarded to Agent 2: {len(df_errors)}",
                details={"success": a1_success, "errors": a1_errors, "forwarded_to_agent2": len(df_errors)},
                agent_id="agent1",
            )

            error_count = len(df_errors)

            if progress_callback:
                progress_callback({
                    "percentage": 50,
                    "current_step": f"Agent-1 done. {error_count} errors found. Starting Agent-2 review",
                    "segments": {
                        "total": total_segments,
                        "processed": total_segments,
                        "remaining": 0,
                    },
                    "agent1": {"completed": total_segments, "total": total_segments},
                    "agent2": {"completed": 0, "total": error_count},
                })

            # ── 7. Agent 2 — concurrent review ────────────────────────────
            # Save a2_total to queue entry so paused status can show it
            try:
                from apps.lqa.models import AIProcessingQueue as _APQ2
                _qe2 = await sync_to_async(
                    lambda: _APQ2.objects.filter(job_id=job_id).order_by("-id").first()
                )()
                if _qe2 and error_count > 0:
                    _qe2.a2_total = error_count
                    await sync_to_async(_qe2.save)(update_fields=["a2_total"])
            except Exception:
                pass

            if len(df_errors) > 0:
                logger.info("=== Starting Agent-2 (review pass) for job %d ===", job_id)
                await _log_event_async(
                    "agent2", f"Agent 2 started — model: {ai2_model_name}, reviewing: {len(df_errors)} error segments",
                    details={"model": ai2_model_name, "total_segments": len(df_errors)},
                    agent_id="agent2",
                )
                close_old_connections()
                agent2_cfg = await cls._build_task_config_ai2(
                    ai2_provider, ai2_model_name,
                    source_language, target_language,
                    style_guide, concurrency,
                    translation_memory_context=tm_context,
                    repeated_error_severity_policy=repeated_error_severity_policy,
                )
                runner2 = cls._llm_runner(agent2_cfg.model)

                # Resume: skip Agent-2 segments that are ALREADY PERSISTED
                # (DB source of truth — same rationale as the Agent-1 resume
                # block above). A persisted row means the segment's result is
                # durable; anything without one is re-reviewed rather than
                # skipped-and-lost.
                if resume:
                    a2_done_set = await sync_to_async(cls._persisted_segment_orders)(job_id)
                    a2_completed_ids.extend(sorted(a2_done_set))
                    if a2_done_set:
                        before2 = len(df_errors)
                        df_errors = df_errors[~df_errors["Segment ID"].isin(a2_done_set)].copy().reset_index(drop=True)
                        logger.info("Resume: skipping %d already-persisted segments, %d remaining",
                                    before2 - len(df_errors), len(df_errors))

                def _a2_done_callback(segment_order: int):
                    a2_completed_ids.append(segment_order)
                    count = len(a2_completed_ids)
                    if count % 50 == 0:
                        cache.set(_A2_DONE_KEY, a2_completed_ids, timeout=86400)

                a2_already_done = len(a2_completed_ids)  # checkpoint offset

                def _a2_progress(done, total):
                    if progress_callback and total > 0:
                        cumulative_done = done + a2_already_done
                        pct = 50 + int((cumulative_done / max(error_count, 1)) * 45)
                        pct = max(50, min(95, pct))
                        progress_callback({
                            "percentage": pct,
                            "current_step": f"Agent-2 reviewing {cumulative_done}/{error_count} error segments",
                            "segments": {
                                "total": total_segments,
                                "processed": total_segments,
                                "remaining": 0,
                            },
                            "agent1": {"completed": total_segments, "total": total_segments},
                            "agent2": {"completed": cumulative_done, "total": error_count},
                        })

                poller_task2 = asyncio.create_task(_stop_poller())
                try:
                    df_errors = await run_agent2_async(
                        df_errors,
                        agent2_cfg,
                        runner2,
                        build_prompt=cls._prompt_review_v2,
                        concurrency=concurrency,
                        progress_callback=_a2_progress,
                        stop_event=stop_event,
                        done_callback=_a2_done_callback,
                    )
                except StopRequested:
                    # Check if this is a cancel (not just a pause)
                    is_cancel = cache.get(_CANCEL_KEY)
                    if is_cancel:
                        logger.info("Job %d: cancelled by user during Agent-2 — skipping paused state", job_id)
                        cache.delete(_CANCEL_KEY)
                        cache.delete(_STOP_KEY)
                        cache.delete(_A1_DONE_KEY)
                        cache.delete(_A2_DONE_KEY)
                        return {"status": "cancelled"}
                    cache.set(_A2_DONE_KEY, a2_completed_ids, timeout=86400)
                    await cls._save_paused_state(job_id, job, a2_checkpoint=len(a2_completed_ids), total_segments=total_segments)
                    return {"status": "paused", "pct": 50 + int(len(a2_completed_ids) / max(error_count, 1) * 45)}
                except ModelAuthFailure as maf:
                    cache.set(_A2_DONE_KEY, a2_completed_ids, timeout=86400)
                    await cls._save_model_failed_state(job_id, job, maf)
                    return {"status": "model_failed", "agent": maf.agent, "model": maf.model_name, "error": maf.error_msg}
                finally:
                    poller_task2.cancel()

                # ── 8. Persist Agent-2 results ─────────────────────────────
                final_saved_count = await cls._save_pipeline_results(
                    job_id, df_errors, ai2_provider, ai2_model_name
                )
                logger.info("Agent-2 complete — %d results saved to DB", final_saved_count)
                a2_accepted = int((df_errors["Agent2_Status"] == "Accepted").sum())
                a2_edited_count = int((df_errors["Agent2_Status"] == "Edited").sum())
                a2_rejected_count = int((df_errors["Agent2_Status"] == "Rejected").sum())
                await _log_event_async(
                    "agent2",
                    f"Agent 2 completed — accepted: {a2_accepted}, edited: {a2_edited_count}, rejected: {a2_rejected_count}",
                    details={
                        "accepted": a2_accepted, "edited": a2_edited_count,
                        "rejected": a2_rejected_count, "results_saved": final_saved_count,
                    },
                    agent_id="agent2",
                )
            else:
                logger.info("No error segments — skipping Agent-2")
                final_saved_count = 0

            # ── 8b. Backstop: ensure every segment has a row ──────────────
            # Run regardless of whether Agent-2 ran. Idempotent via
            # get_or_create — never disturbs rows the main pipeline wrote.
            placeholder_count = await cls._ensure_all_segments_have_results(
                job_id, df, ai2_provider, ai2_model_name
            )
            if placeholder_count:
                logger.info(
                    "Seeded %d clean-segment placeholders for job %s",
                    placeholder_count, job_id,
                )

            # ── 9. Clean up Redis checkpoint keys (job completed fully) ───
            cache.delete(_A1_DONE_KEY)
            cache.delete(_A2_DONE_KEY)
            cache.delete(_STOP_KEY)

            # ── 10. Complete processing & advance job stage ────────────────
            await cls._complete_processing_simple(job_id)

            # ── 11. Compute stats from new columns ─────────────────────────
            ai2_accepted = int((df_errors["Agent2_Status"] == "Accepted").sum()) if len(df_errors) > 0 else 0
            ai2_edited   = int((df_errors["Agent2_Status"] == "Edited").sum())   if len(df_errors) > 0 else 0
            ai2_rejected = int((df_errors["Agent2_Status"] == "Rejected").sum()) if len(df_errors) > 0 else 0

            if progress_callback:
                progress_callback({
                    "percentage": 100,
                    "current_step": "AI processing completed successfully",
                    "segments": {"total": total_segments, "processed": total_segments, "remaining": 0},
                })

            logger.info("=== AI Processing Summary for Job %d ===", job_id)
            logger.info("  Total segments processed : %d", total_segments)
            logger.info("  Segments with errors     : %d", len(df_errors))
            logger.info("  Results saved to DB      : %d", final_saved_count)
            logger.info(
                "  Agent-2 — Accepted: %d  Edited: %d  Rejected: %d",
                ai2_accepted, ai2_edited, ai2_rejected,
            )

            return {
                "total_segments_processed": total_segments,
                "segments_with_errors": len(df_errors),
                "results_saved_to_db": final_saved_count,
                "ai2_accepted": ai2_accepted,
                "ai2_rejected": ai2_rejected,
                "ai2_edited": ai2_edited,
                "untranslated_skipped": untranslated_skipped,
                "status": "completed",
            }

        except (StopRequested, ModelAuthFailure):
            # Already handled above and returned — this should not fire,
            # but guard against any re-raise path
            raise

        except Exception as e:
            logger.error("Error in _process_job_async_with_context_and_progress: %s", e)
            import traceback
            logger.error(traceback.format_exc())

            if progress_callback:
                progress_callback({
                    "percentage": 0,
                    "current_step": "Processing failed",
                    "segments": {"total": 0, "processed": 0, "remaining": 0},
                })

            raise
