import logging
from typing import Dict, List, Optional, Tuple, Any

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction

from apps.documents.models import Document
from apps.jobs.models import Job, JobLog
from apps.lqa.models import LQAFileProcessing
from apps.lqa.services.file_parser_service import FileParserService

User = get_user_model()
logger = logging.getLogger(__name__)


class JobService:


    @classmethod
    def _filter_by_row_range(cls, df, job: Job):
        import pandas as pd

        initial_row = getattr(job, 'initial_row_number', 0) or 0
        final_row = getattr(job, 'final_row_number', 0) or 0
        percentage = getattr(job, 'percentage', 0) or 0
        number_of_words = getattr(job, 'number_of_words', 0) or 0

        # Priority 1: Row range filtering
        if initial_row > 0 and final_row > 0 and final_row >= initial_row:
            start_idx = initial_row - 1
            end_idx = final_row

            start_idx = max(0, start_idx)
            end_idx = min(len(df), end_idx)

            logger.info(
                f"Job {job.id}: Filtering rows {initial_row} to {final_row} (indices {start_idx} to {end_idx}) for word count"
            )
            return df.iloc[start_idx:end_idx]

        # Priority 2: Percentage filtering
        if percentage > 0:
            total_rows = len(df)
            num_rows = max(1, int(round(total_rows * percentage / 100)))
            logger.info(
                f"Job {job.id}: Filtering by {percentage}% = {num_rows} of {total_rows} rows"
            )
            return df.iloc[:num_rows]

        # Priority 3: Word count filtering
        if number_of_words > 0:
            source_column = getattr(job, 'source_column', None)
            if not source_column or source_column not in df.columns:
                source_candidates = ["Source", "source", "source_text", "Source Text"]
                source_column = next(
                    (col for col in source_candidates if col in df.columns), None
                )
            if source_column:
                # Vectorized cumulative-word-count cutoff: ~100x faster than the
                # previous per-row Python loop with .iloc on a 37k-row file.
                counts = (
                    df[source_column]
                    .fillna("")
                    .astype(str)
                    .str.split()
                    .str.len()
                    .to_numpy()
                )
                cumulative = counts.cumsum()
                hits = cumulative >= number_of_words
                if hits.any():
                    cutoff_index = int(hits.argmax()) + 1
                else:
                    cutoff_index = len(df)
                logger.info(
                    f"Job {job.id}: Filtering by word count limit {number_of_words}, selected {cutoff_index} rows"
                )
                return df.iloc[:cutoff_index]

        # Return all rows if no filter specified
        return df

    @classmethod
    def calculate_word_count_from_source_column(cls, job: Job) -> int | None:

        import logging
        import pandas as pd
        from django.core.files.storage import default_storage
        from pathlib import Path

        logger = logging.getLogger(__name__)

        try:
            # Check prerequisites
            if not job.file_upload:
                logger.warning(f"Job {job.id} has no file_upload")
                return None

            if not job.source_column:
                logger.warning(f"Job {job.id} has no source_column configured")
                return None

            if not job.file_upload.file_source:
                logger.warning(f"File upload has no file_source for job {job.id}")
                return None

            # Get the file path
            file_path = default_storage.path(job.file_upload.file_source.name)

            # Check if file exists on disk
            if not Path(file_path).exists():
                logger.warning(f"File does not exist on disk: {file_path}")
                return None

            file_ext = Path(job.file_upload.file_name).suffix.lower()

            # Calculate word count based on file type
            if file_ext in [".xlsx", ".xls"]:
                try:
                    df_raw = pd.read_excel(file_path, dtype=str)
                    col_map = {c.strip(): c for c in df_raw.columns}
                    try:
                        src_col = col_map[job.source_column.strip()]
                    except KeyError:
                        logger.warning(
                            f"Source column '{job.source_column}' not found in Excel file for job {job.id}"
                        )
                        return None

                    # Filter by row range if initial_row_number and final_row_number are set
                    df_filtered = cls._filter_by_row_range(df_raw, job)

                    # Calculate word count from the source column
                    word_count = (
                        df_filtered[src_col]
                        .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                        .sum()
                    )
                    return int(word_count)
                except Exception as e:
                    logger.error(f"Error reading Excel file for job {job.id}: {str(e)}")
                    return None

            elif file_ext in [".csv", ".tsv"]:
                try:
                    delimiter = "\t" if file_ext == ".tsv" else ","
                    df_raw = pd.read_csv(file_path, delimiter=delimiter, dtype=str)
                    col_map = {c.strip(): c for c in df_raw.columns}
                    try:
                        src_col = col_map[job.source_column.strip()]
                    except KeyError:
                        logger.warning(
                            f"Source column '{job.source_column}' not found in CSV file for job {job.id}"
                        )
                        return None

                    # Filter by row range if initial_row_number and final_row_number are set
                    df_filtered = cls._filter_by_row_range(df_raw, job)

                    # Calculate word count from the source column
                    word_count = (
                        df_filtered[src_col]
                        .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                        .sum()
                    )
                    return int(word_count)
                except Exception as e:
                    logger.error(f"Error reading CSV file for job {job.id}: {str(e)}")
                    return None

            elif file_ext == ".parquet":
                try:
                    df_raw = pd.read_parquet(file_path)
                    col_map = {c.strip(): c for c in df_raw.columns}
                    try:
                        src_col = col_map[job.source_column.strip()]
                    except KeyError:
                        logger.warning(
                            f"Source column '{job.source_column}' not found in Parquet file for job {job.id}"
                        )
                        return None

                    # Filter by row range if initial_row_number and final_row_number are set
                    df_filtered = cls._filter_by_row_range(df_raw, job)

                    # Calculate word count from the source column
                    word_count = (
                        df_filtered[src_col]
                        .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                        .sum()
                    )
                    return int(word_count)
                except Exception as e:
                    logger.error(
                        f"Error reading Parquet file for job {job.id}: {str(e)}"
                    )
                    return None

            elif file_ext == ".json":
                # M-Editor InputBatchFile — use the canonical v2 parser
                # which extracts `Source` and `Target` columns from the
                # nested JSON structure. Same code path used by the
                # upload endpoint.
                try:
                    from apps.lqa.processors.v2.generic_parser import GenericFileParser
                    df_raw = GenericFileParser(file_path, file_type="json").parse()
                    if "Source" not in df_raw.columns:
                        logger.warning(
                            f"`Source` column missing from parsed JSON for job {job.id}"
                        )
                        return None
                    df_filtered = cls._filter_by_row_range(df_raw, job)
                    word_count = (
                        df_filtered["Source"]
                        .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                        .sum()
                    )
                    return int(word_count)
                except Exception as e:
                    logger.error(f"Error reading JSON file for job {job.id}: {str(e)}")
                    return None

            elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                try:
                    # Use FileParserService for XLIFF files
                    file_type_map = {
                        ".xliff": "xliff",
                        ".xlf": "xliff",
                        ".mqxliff": "mqxliff",
                        ".sdlxliff": "sdlxliff",
                        ".mxliff": "mxliff",
                        ".xtmxliff": "xtmxliff",
                    }
                    file_type = file_type_map.get(file_ext)
                    if not file_type:
                        logger.warning(
                            f"Unsupported XLIFF file type '{file_ext}' for word count calculation"
                        )
                        return None
                    
                    parse_file, _, _ = FileParserService.get_file_processor(file_type)
                    df_raw = parse_file(file_path)
                    
                    # Filter by row range if initial_row_number and final_row_number are set
                    df_filtered = cls._filter_by_row_range(df_raw, job)
                    
                    # Calculate word count from the Source column (XLIFF files use "Source" column)
                    if "Source" in df_filtered.columns:
                        word_count = (
                            df_filtered["Source"]
                            .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                            .sum()
                        )
                        return int(word_count)
                    else:
                        logger.warning(
                            f"Source column not found in XLIFF file for job {job.id}"
                        )
                        return None
                except Exception as e:
                    logger.error(f"Error reading XLIFF file for job {job.id}: {str(e)}")
                    return None

            else:
                logger.warning(
                    f"Unsupported file type for word count: {file_ext} for job {job.id}"
                )
                return None

        except Exception as e:
            logger.error(f"Error calculating word count for job {job.id}: {str(e)}")
            return None

    @classmethod
    def can_create_job(cls, user: User) -> bool:
        """Check if user can create jobs (Project Managers only)"""
        return user.is_project_manager() or user.is_admin() or user.is_staff

    @classmethod
    def can_view_job(cls, user: User, job: Job) -> bool:
        """Check if user can view a specific job"""
        # Project Managers and Admins can view all jobs
        if user.is_project_manager() or user.is_admin() or user.is_staff:
            return True

        # Job creator can view their own jobs
        if job.user == user:
            return True

        # Users assigned to the project can view jobs
        if hasattr(job, "project") and job.project:
            if user in job.project.assigned_users.all():
                return True

        # Client users can view jobs from their client's projects
        if (
            hasattr(user, "client_profiles")
            and user.client_profiles.filter(is_deleted=False).exists()
        ):
            client_profiles = user.client_profiles.filter(is_deleted=False)
            if hasattr(job, "project") and job.project and job.project.client:
                if any(job.project.client == cp.client for cp in client_profiles):
                    return True

        return False

    @classmethod
    def create_job(
        cls, user: User, job_data: Dict[str, Any]
    ) -> Tuple[bool, str, Optional[Job]]:
        try:
            if not cls.can_create_job(user):
                raise PermissionDenied("Only Project Managers can create jobs")

            with transaction.atomic():
                # Ensure unique job name (use all_objects to include soft-deleted)
                job_name = job_data["name"]
                if Job.all_objects.filter(name=job_name).exists():
                    suffix = 1
                    while Job.all_objects.filter(name=f"{job_name} {suffix}").exists():
                        suffix += 1
                    job_name = f"{job_name} {suffix}"

                # Create job
                job = Job.objects.create(
                    name=job_name,
                    description=job_data.get("description", ""),
                    user=user,
                    project_id=job_data.get("project_id"),
                    source_language_id=job_data.get("source_language_id"),
                    target_language_id=job_data.get("target_language_id"),
                    custom_settings=job_data.get("custom_settings", {}),
                    status="inactive",
                )

                # Log job creation
                JobLog.objects.create(
                    job=job,
                    level="INFO",
                    message=f"Job '{job.name}' created by {user.email}",
                    step="job_creation",
                    created_by=user,
                )

                logger.info(f"Created job '{job.name}' for user {user.email}")
                return True, "Job created successfully", job

        except PermissionDenied as e:
            return False, str(e), None
        except Exception as e:
            logger.error(f"Error creating job: {str(e)}")
            return False, f"Error creating job: {str(e)}", None

    @classmethod
    def upload_file_for_job(
        cls, user: User, job: Job, file_obj, parsing_config: Dict = None
    ) -> Tuple[bool, str]:

        try:
            if not cls.can_view_job(user, job):
                raise PermissionDenied(
                    "You don't have permission to upload files for this job"
                )

            # Validate file
            is_valid, error_msg = FileParserService.validate_file_upload(file_obj)
            if not is_valid:
                return False, error_msg

            with transaction.atomic():
                # Create document record
                document = Document.objects.create(
                    file=file_obj, name=file_obj.name, created_by=user
                )

                # Create or update file processing record
                file_processing, created = LQAFileProcessing.objects.get_or_create(
                    job=job,
                    defaults={"original_file": document, "parsing_status": "pending"},
                )

                if not created:
                    # Update existing file processing
                    file_processing.original_file = document
                    file_processing.parsing_status = "pending"
                    file_processing.parsing_error = ""
                    file_processing.save()

                # Apply parsing configuration if provided
                if parsing_config:
                    file_processing.src_column = parsing_config.get("src_column")
                    file_processing.trg_column = parsing_config.get("trg_column")
                    file_processing.include_hidden_rows = parsing_config.get(
                        "include_hidden_rows", False
                    )
                    file_processing.sheet_name = parsing_config.get("sheet_name")
                    file_processing.save()

                # Parse the file
                success = FileParserService.parse_file_for_job(job, file_processing)

                if success:
                    # Update job status
                    job.status = "active"
                    job.current_step = "file_step"
                    if "file_step" not in job.completed_steps:
                        job.completed_steps.append("file_step")
                    job.save()

                    # Log success
                    JobLog.objects.create(
                        job=job,
                        level="INFO",
                        message=f"File '{file_obj.name}' uploaded and parsed successfully",
                        step="file_upload",
                        created_by=user,
                    )

                    return True, "File uploaded and parsed successfully"
                else:
                    return False, "Failed to parse file"

        except PermissionDenied as e:
            return False, str(e)
        except Exception as e:
            logger.error(f"Error uploading file for job {job.name}: {str(e)}")
            return False, f"Error uploading file: {str(e)}"

    @classmethod
    def get_job_segments(
        cls, job: Job, limit: int = None, offset: int = 0
    ) -> List[Dict]:
        """Get segments for a job"""
        try:
            segments = job.segments.all().order_by("segment_order")

            if limit:
                segments = segments[offset : offset + limit]

            return [
                {
                    "id": segment.id,
                    "segment_id": segment.segment_id,
                    "segment_order": segment.segment_order,
                    "source_text": segment.source_text,
                    "target_text": segment.target_text,
                    "original_source": segment.original_source,
                    "original_target": segment.original_target,
                    "locked_status": segment.locked_status,
                    "tm_percent": segment.tm_percent,
                    "is_processed": segment.is_processed,
                    "processing_status": segment.processing_status,
                    "created_at": (
                        segment.created_at.isoformat() if segment.created_at else None
                    ),
                }
                for segment in segments
            ]

        except Exception as e:
            logger.error(f"Error getting segments for job {job.name}: {str(e)}")
            return []

    @classmethod
    def get_job_download_url(cls, job: Job) -> Optional[str]:
        """Get download URL for job's original file"""
        try:
            file_processing = getattr(job, "file_processing", None)
            if file_processing:
                return FileParserService.get_download_url(file_processing)
            return None
        except Exception as e:
            logger.error(f"Error getting download URL for job {job.name}: {str(e)}")
            return None

    @classmethod
    def update_job_configuration(
        cls, user: User, job: Job, config_data: Dict
    ) -> Tuple[bool, str]:
        """Update job configuration"""
        try:
            if not cls.can_view_job(user, job):
                raise PermissionDenied("You don't have permission to update this job")

            with transaction.atomic():
                # Update other fields
                for field in [
                    "source_language_id",
                    "target_language_id",
                    "description",
                ]:
                    if field in config_data:
                        setattr(job, field, config_data[field])

                job.save()

                # Log configuration update
                JobLog.objects.create(
                    job=job,
                    level="INFO",
                    message=f"Job configuration updated by {user.email}",
                    step="configuration",
                    created_by=user,
                )

                return True, "Job configuration updated successfully"

        except PermissionDenied as e:
            return False, str(e)
        except Exception as e:
            logger.error(f"Error updating job configuration for {job.name}: {str(e)}")
            return False, f"Error updating configuration: {str(e)}"

    @classmethod
    def get_job_processing_status(cls, job: Job) -> Dict[str, Any]:
        """Get comprehensive job processing status"""
        try:
            file_processing = getattr(job, "file_processing", None)
            segments = job.segments.all()

            return {
                "job_id": job.id,
                "job_name": job.name,
                "job_status": job.status,
                "current_step": job.current_step,
                "completed_steps": job.completed_steps,
                "file_uploaded": file_processing is not None,
                "file_parsed": file_processing.is_parsed if file_processing else False,
                "total_segments": segments.count(),
                "processed_segments": segments.filter(is_processed=True).count(),
                "pending_segments": segments.filter(
                    processing_status="pending"
                ).count(),
                "error_segments": segments.filter(processing_status="error").count(),
                "download_url": cls.get_job_download_url(job),
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            }

        except Exception as e:
            logger.error(
                f"Error getting processing status for job {job.name}: {str(e)}"
            )
            return {}

    @classmethod
    def start_lqa_processing(cls, user: User, job: Job) -> Tuple[bool, str]:
        """Start LQA processing for a job"""
        try:
            if not cls.can_view_job(user, job):
                raise PermissionDenied(
                    "You don't have permission to start processing for this job"
                )

            # Check if job is ready for processing
            # Basic validation - check if required fields are present
            if not job.name or not job.source_language or not job.target_language:
                return False, "Job is missing required basic information"

            if job.status != "active":
                return (
                    False,
                    f"Job status '{job.status}' is not suitable for processing",
                )

            # Check if file is uploaded and parsed
            file_processing = getattr(job, "file_processing", None)
            if not file_processing or not file_processing.is_parsed:
                return False, "No parsed file available for processing"

            # TODO: Start LQA processing
            # This would integrate with the LQA processing service

            # Log processing start
            JobLog.objects.create(
                job=job,
                level="INFO",
                message=f"LQA processing started by {user.email}",
                step="lqa_processing",
                created_by=user,
            )

            return True, "LQA processing started successfully"

        except PermissionDenied as e:
            return False, str(e)
        except Exception as e:
            logger.error(f"Error starting LQA processing for job {job.name}: {str(e)}")
            return False, f"Error starting processing: {str(e)}"
