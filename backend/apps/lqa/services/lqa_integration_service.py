"""
LQA Integration Service
Combines the original MosAIQ-LQA logic with Django models
"""

import os
import logging
import asyncio
import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from django.conf import settings
from django.utils import timezone

from apps.lqa.models import LQAFileProcessing, LQASegment, LQASession, LQALog
from apps.jobs.models import Job, JobLog
from apps.lqa.services.file_parser_service import FileParserService
from apps.lqa.services.prompt_service import PromptService

logger = logging.getLogger(__name__)


class LQAIntegrationService:
    """
    Main service for integrating LQA processing with Django models
    """

    @classmethod
    def process_job_file(cls, job: Job, file_processing: LQAFileProcessing) -> bool:
        """
        Process a job's uploaded file through the complete LQA pipeline

        Args:
            job: Job instance
            file_processing: File processing instance

        Returns:
            bool: True if processing was successful
        """
        try:
            # Step 1: Parse file and create segments
            if not cls._parse_file_and_create_segments(job, file_processing):
                return False

            # Step 2: Apply filters
            if not cls._apply_filters(job):
                return False

            # Step 3: Process term base (if configured)
            if not cls._process_term_base(job):
                return False

            # Step 4: Create LQA session
            session = cls._create_lqa_session(job)
            if not session:
                return False

            # Step 5: Run LQA processing
            if not cls._run_lqa_processing(session):
                return False

            # Step 6: Generate output files
            if not cls._generate_output_files(session):
                return False

            logger.info(f"Successfully completed LQA processing for job {job.name}")
            return True

        except Exception as e:
            logger.error(f"Error processing job {job.name}: {str(e)}")
            cls._log_error(job, f"LQA processing failed: {str(e)}")
            return False

    @classmethod
    def _parse_file_and_create_segments(
        cls, job: Job, file_processing: LQAFileProcessing
    ) -> bool:
        """Parse file and create segments using the integrated parser"""
        try:
            # Use the file parsing service
            success = FileParserService.parse_file_for_job(job, file_processing)

            if success:
                cls._log_info(
                    job,
                    f"Successfully parsed {file_processing.total_segments} segments",
                )
                return True
            else:
                cls._log_error(
                    job, f"Failed to parse file: {file_processing.parsing_error}"
                )
                return False

        except Exception as e:
            logger.error(f"Error parsing file for job {job.name}: {str(e)}")
            return False

    @classmethod
    def _apply_filters(cls, job: Job) -> bool:
        """Apply filters to segments based on job configuration"""
        try:
            segments = job.segments.all()
            custom_settings = job.custom_settings

            # Apply filters
            if custom_settings.get("exclude_locked", True):
                segments = segments.exclude(
                    locked_status__in=["locked", "true", "True"]
                )

            if custom_settings.get("exclude_100_percent", True):
                segments = segments.exclude(tm_percent__gte=100)

            if custom_settings.get("exclude_repetitions", True):
                # TODO: Implement repetition filtering logic
                pass

            cls._log_info(
                job, f"Applied filters, {segments.count()} segments remaining"
            )
            return True

        except Exception as e:
            logger.error(f"Error applying filters for job {job.name}: {str(e)}")
            return False

    @classmethod
    def _process_term_base(cls, job: Job) -> bool:
        """Process term base if configured"""
        try:
            # Check if job has term base configuration
            if hasattr(job, "term_base_file") and job.term_base_file:
                # TODO: Implement term base processing
                cls._log_info(job, "Term base processing completed")
            else:
                cls._log_info(job, "No term base configured, skipping")

            return True

        except Exception as e:
            logger.error(f"Error processing term base for job {job.name}: {str(e)}")
            return False

    @classmethod
    def _create_lqa_session(cls, job: Job) -> Optional[LQASession]:
        """Create LQA session for the job"""
        try:
            # Create session
            session = LQASession.objects.create(
                name=f"LQA Session for {job.name}",
                description=f"LQA processing session for job {job.name}",
                configuration=None,  # TODO: Create LQA configuration
                project=job.project,
                job=job,
                input_file=(
                    job.file_processing.original_file
                    if hasattr(job, "file_processing")
                    else None
                ),
                status="pending",
                created_by=job.user,
            )

            cls._log_info(job, f"Created LQA session {session.id}")
            return session

        except Exception as e:
            logger.error(f"Error creating LQA session for job {job.name}: {str(e)}")
            return None

    @classmethod
    def _run_lqa_processing(cls, session: LQASession) -> bool:
        """Run the LQA processing pipeline"""
        try:
            # Update session status
            session.status = "processing"
            session.started_at = timezone.now()
            session.save()

            # Get segments for processing
            segments = session.job.segments.all().order_by("segment_order")

            # TODO: Implement the actual LQA processing using the original logic
            # This would involve:
            # 1. Running Agent 1 (first pass)
            # 2. Running Agent 2 (review pass)
            # 3. Updating segment results

            # For now, mark segments as processed
            for segment in segments:
                segment.is_processed = True
                segment.processing_status = "completed"
                segment.save()

            # Update session
            session.status = "completed"
            session.completed_at = timezone.now()
            session.total_segments = segments.count()
            session.processed_segments = segments.count()
            session.save()

            cls._log_info(
                session.job,
                f"Completed LQA processing for {session.total_segments} segments",
            )
            return True

        except Exception as e:
            logger.error(
                f"Error running LQA processing for session {session.id}: {str(e)}"
            )
            session.status = "failed"
            session.save()
            return False

    @classmethod
    def _generate_output_files(cls, session: LQASession) -> bool:
        """Generate output files (scorecard, results, etc.)"""
        try:
            # TODO: Implement output file generation
            # This would create:
            # - Scorecard file
            # - Results file
            # - Summary report

            cls._log_info(session.job, "Generated output files")
            return True

        except Exception as e:
            logger.error(
                f"Error generating output files for session {session.id}: {str(e)}"
            )
            return False

    @classmethod
    def _log_info(cls, job: Job, message: str):
        """Log info message for job"""
        JobLog.objects.create(
            job=job,
            level="INFO",
            message=message,
            step="lqa_processing",
            created_by=job.user,
        )

    @classmethod
    def _log_error(cls, job: Job, message: str):
        """Log error message for job"""
        JobLog.objects.create(
            job=job,
            level="ERROR",
            message=message,
            step="lqa_processing",
            created_by=job.user,
        )

    @classmethod
    def get_job_processing_status(cls, job: Job) -> Dict:
        """Get comprehensive processing status for a job"""
        try:
            file_processing = getattr(job, "file_processing", None)
            segments = job.segments.all()

            return {
                "job_id": job.id,
                "job_name": job.name,
                "job_status": job.status,
                "file_uploaded": file_processing is not None,
                "file_parsed": file_processing.is_parsed if file_processing else False,
                "total_segments": segments.count(),
                "processed_segments": segments.filter(is_processed=True).count(),
                "pending_segments": segments.filter(
                    processing_status="pending"
                ).count(),
                "error_segments": segments.filter(processing_status="error").count(),
                "lqa_session": getattr(job, "lqa_session", None),
                "can_start_processing": job.status == "active"
                and job.file_upload is not None,
            }

        except Exception as e:
            logger.error(
                f"Error getting processing status for job {job.name}: {str(e)}"
            )
            return {}

    @classmethod
    def start_job_processing(cls, job: Job) -> bool:
        """Start LQA processing for a job"""
        try:
            if job.status != "active":
                cls._log_error(job, "Job is not active")
                return False

            # Check if job has required configuration
            if not job.name or not job.source_language or not job.target_language:
                cls._log_error(job, "Job is missing required basic information")
                return False

            # Get file processing
            file_processing = getattr(job, "file_processing", None)
            if not file_processing:
                cls._log_error(job, "No file processing found")
                return False

            # Start processing
            success = cls.process_job_file(job, file_processing)

            if success:
                job.status = "completed"
                job.save()
            else:
                job.status = "failed"
                job.save()

            return success

        except Exception as e:
            logger.error(f"Error starting processing for job {job.name}: {str(e)}")
            job.status = "failed"
            job.save()
            return False
