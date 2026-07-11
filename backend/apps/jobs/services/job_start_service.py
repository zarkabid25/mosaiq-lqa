
import os
import pandas as pd
import uuid
import time
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from django.core.files.storage import default_storage
from django.utils import timezone

logger = logging.getLogger(__name__)

from apps.jobs.models import Job
from apps.lqa.services.file_parser_service import FileParserService
from apps.lqa.models import FileUpload


class JobStartService:


    @classmethod
    def start_job(cls, job_id: int) -> Dict[str, Any]:

        start_time = time.time()

        try:
            # Step 1: Look up the job
            step1_start = time.time()
            job = cls._get_job(job_id)
            step1_time = time.time() - step1_start

            if not job:
                return {"success": False, "error": "Job not found"}

            # Step 2: Validate job status
            step2_start = time.time()
            if not cls._validate_job_status(job):
                step2_time = time.time() - step2_start
                return {
                    "success": False,
                    "error": f"AI processing cannot be started. Current AI processing status: {job.ai_processing_status}",
                }
            step2_time = time.time() - step2_start

            # Step 3: Get file upload associated with the job
            step3_start = time.time()
            file_upload = cls._get_job_file_upload(job)
            step3_time = time.time() - step3_start

            if not file_upload:
                return {"success": False, "error": "No file upload found for this job"}

            # Determine row range (if configured)
            try:
                row_range = cls._prepare_row_range(job)
            except ValueError as range_error:
                return {"success": False, "error": str(range_error)}

            # Step 4: Load file into DataFrame
            step4_start = time.time()
            logger.info(f"Loading file for job {job.id}: {file_upload.file_name if hasattr(file_upload, 'file_name') else 'unknown'}")
            df_result = cls._load_file_to_dataframe(file_upload)
            step4_time = time.time() - step4_start

            if not df_result["success"]:
                logger.error(f"Failed to load file for job {job.id}: {df_result.get('error', 'Unknown error')}")
                return df_result

            df = df_result["dataframe"]
            logger.info(f"Loaded DataFrame with {len(df)} rows and columns: {list(df.columns) if not df.empty else '(empty)'}")

            # Step 5: Add segment_order column
            step5_start = time.time()
            df_with_segments = cls._add_segment_order(df)
            try:
                df_for_processing = cls._filter_dataframe_by_row_range(
                    df_with_segments, row_range
                )
            except ValueError as range_error:
                return {"success": False, "error": str(range_error)}
            step5_time = time.time() - step5_start

            # Step 6: Perform term base matching if enabled
            step6_start = time.time()
            tb_matches_count = 0
            if job.term_base_id:
                tb_result = cls._perform_term_base_matching(job, df_for_processing)
                if tb_result["success"]:
                    tb_matches_count = tb_result["matches_count"]

            step6_time = time.time() - step6_start

            # Step 7: Update the existing file with segment IDs
            step7_start = time.time()
            updated_file_path = cls._update_existing_file(df_with_segments, file_upload)
            step7_time = time.time() - step7_start

            # Step 8: Update job status to running and set initial stage
            step8_start = time.time()
            cls._update_job_status(job, "running")
            cls._update_job_stage(job, "ai1_processing")
            step8_time = time.time() - step8_start

            # Step 9: Create job processing record
            step9_start = time.time()
            processing_record = cls._create_processing_record(
                job, df_for_processing, updated_file_path
            )
            step9_time = time.time() - step9_start

            # Step 10: Start AI processing if AI configuration is available
            step10_start = time.time()
            ai_processing_started = False
            if (
                job.ai1_provider
                and job.ai1_model_name
                and job.ai2_provider
                and job.ai2_model_name
            ):
                try:
                    from apps.lqa.services.queue_service import QueueService

                    # Add job to AI processing queue instead of starting immediately
                    queue_result = QueueService.add_job_to_queue(job.id, priority=2)
                    ai_processing_started = queue_result["success"]

                    if ai_processing_started:
                        # Store the queue entry info for response
                        queue_entry_info = queue_result.get("queue_entry", {})
                        logger.info(
                            f"Job {job.id} added to AI processing queue with position {queue_entry_info.get('position', 'N/A')}"
                        )
                    else:
                        logger.error(
                            f"Failed to add job {job.id} to queue: {queue_result.get('error', 'Unknown error')}"
                        )

                except Exception as e:
                    logger.error(f"Error adding job {job.id} to queue: {str(e)}")
                    ai_processing_started = False

            step10_time = time.time() - step10_start

            total_time = time.time() - start_time

            # Get queue entry info if available
            queue_entry_info = None
            if ai_processing_started and "queue_entry_info" in locals():
                queue_entry_info = queue_entry_info

            return {
                "success": True,
                "job_id": job.id,
                "job_name": job.name,
                "status": job.status,
                "stages": job.stages,
                "total_segments": len(df_for_processing),
                "file_path": updated_file_path,
                "processing_record_id": (
                    processing_record.id if processing_record else None
                ),
                "term_base_matches": tb_matches_count,
                "term_base_enabled": job.term_base_id is not None,
                "ai_processing_started": ai_processing_started,
                "ai_processing_enabled": job.ai1_provider is not None
                and job.ai2_provider is not None,
                "queue_entry": queue_entry_info,
                "row_range": {
                    "initial_row_number": job.initial_row_number,
                    "final_row_number": job.final_row_number,
                    "applied": row_range is not None,
                },
                "message": f"Job {job.name} started successfully with {len(df_for_processing)} segments",
                "performance_metrics": {
                    "total_service_time": f"{total_time:.3f}s",
                    "step1_job_lookup": f"{step1_time:.3f}s",
                    "step2_validation": f"{step2_time:.3f}s",
                    "step3_file_upload": f"{step3_time:.3f}s",
                    "step4_file_loading": f"{step4_time:.3f}s",
                    "step5_segments": f"{step5_time:.3f}s",
                    "step6_term_base": f"{step6_time:.3f}s",
                    "step7_file_update": f"{step7_time:.3f}s",
                    "step8_job_status": f"{step8_time:.3f}s",
                    "step9_processing_record": f"{step9_time:.3f}s",
                    "step10_ai_setup": f"{step10_time:.3f}s",
                },
            }

        except Exception as e:
            total_time = time.time() - start_time
            return {
                "success": False,
                "error": f"Failed to start job: {str(e)}",
                "performance_metrics": {"total_service_time": f"{total_time:.3f}s"},
            }

    @classmethod
    def _get_job(cls, job_id: int) -> Optional[Job]:
        try:
            return Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return None

    @classmethod
    def _validate_job_status(cls, job: Job) -> bool:

        allowed_ai_statuses = ["pending", "failed", None]
        return job.ai_processing_status in allowed_ai_statuses

    @classmethod
    def _get_job_file_upload(cls, job: Job) -> Optional[FileUpload]:
        """Get file upload associated with the job"""
        # First try to get from job's file_upload field
        if job.file_upload:
            return job.file_upload

        # If not found, try to get from LQA translation uploads
        lqa_upload = job.lqa_translation_uploads.first()
        if lqa_upload and lqa_upload.uploaded_file:
            # Create a FileUpload-like object for compatibility
            return lqa_upload.uploaded_file

        return None

    @classmethod
    def _load_file_to_dataframe(cls, file_upload) -> Dict[str, Any]:

        try:
            # Get file path
            if hasattr(file_upload, "file_source"):
                # FileUpload object
                file_path = default_storage.path(file_upload.file_source.name)
                file_name = file_upload.file_name
            elif hasattr(file_upload, "file"):
                # Document object
                file_path = default_storage.path(file_upload.file.name)
                file_name = file_upload.file.name
            else:
                return {"success": False, "error": "Invalid file upload object"}

            # Check if file exists and log diagnostics if missing
            if not Path(file_path).exists():
                parent_dir = Path(file_path).parent
                if parent_dir.exists():
                    existing_files = sorted(f.name for f in parent_dir.iterdir())
                    logger.error(
                        f"File NOT found: {file_path} | "
                        f"Directory {parent_dir} has {len(existing_files)} files: "
                        f"{existing_files[:20]}"  # Log first 20 to avoid huge logs
                    )
                else:
                    logger.error(
                        f"File NOT found: {file_path} | "
                        f"Parent directory {parent_dir} does NOT exist either!"
                    )
                return {
                    "success": False,
                    "error": f"File not found on disk: {file_path}",
                }

            # Determine file type
            file_ext = Path(file_name).suffix.lower()

            # Load DataFrame based on file type
            if file_ext in [".xlsx", ".xls"]:
                df_result = cls._load_excel_file(file_path)
            elif file_ext in [".csv", ".tsv"]:
                df_result = cls._load_csv_file(file_path, file_ext)
            elif file_ext == ".parquet":
                df_result = cls._load_parquet_file(file_path)
            elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                df_result = cls._load_xliff_file(file_path, file_ext)
            elif file_ext == ".json":
                # M-Editor InputBatchFile — parse via the canonical v2
                # GenericFileParser (same code path used by the upload
                # endpoint). The v2 parser preserves `segmentSig` /
                # `targetId` as the `Segment ID` / `Target ID` columns
                # so the round-trip into OutputBatchResultFile works.
                df_result = cls._load_json_file(file_path)
            else:
                return {
                    "success": False,
                    "error": f"Unsupported file type: {file_ext}",
                }

            if df_result is None or df_result.empty:
                return {
                    "success": False,
                    "error": "File is empty or could not be loaded",
                }

            return {
                "success": True,
                "dataframe": df_result,
                "file_type": file_ext,
                "file_path": file_path,
            }

        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            logger.error(f"Exception in _load_file_to_dataframe: {str(e)}\n{error_details}")
            return {"success": False, "error": f"Failed to load file: {str(e)}"}

    @classmethod
    def _load_excel_file(cls, file_path: str) -> pd.DataFrame:
        """Load Excel file into DataFrame"""
        load_start = time.time()

        try:
            # Read Excel file
            read_start = time.time()
            df = pd.read_excel(file_path, sheet_name=0)
            read_time = time.time() - read_start

            # Clean up the DataFrame
            clean_start = time.time()
            df = cls._clean_dataframe(df)
            clean_time = time.time() - clean_start

            total_time = time.time() - load_start

            return df

        except Exception as e:
            total_time = time.time() - load_start
            raise

    @classmethod
    def _load_csv_file(cls, file_path: str, file_type: str) -> pd.DataFrame:
        """Load CSV/TSV file into DataFrame"""
        load_start = time.time()

        try:
            # Determine separator
            separator = "\t" if file_type == ".tsv" else ","

            # Read CSV file
            read_start = time.time()
            df = pd.read_csv(file_path, sep=separator)
            read_time = time.time() - read_start

            # Clean up the DataFrame
            clean_start = time.time()
            df = cls._clean_dataframe(df)
            clean_time = time.time() - clean_start

            total_time = time.time() - load_start

            return df

        except Exception as e:
            total_time = time.time() - load_start
            raise

    @classmethod
    def _load_parquet_file(cls, file_path: str) -> pd.DataFrame:
        """Load Parquet file into DataFrame"""
        load_start = time.time()

        try:
            # Read Parquet file
            read_start = time.time()
            df = pd.read_parquet(file_path)
            read_time = time.time() - read_start

            # Clean up the DataFrame
            clean_start = time.time()
            df = cls._clean_dataframe(df)
            clean_time = time.time() - clean_start

            total_time = time.time() - load_start

            return df

        except Exception as e:
            total_time = time.time() - load_start
            raise

    @classmethod
    def _load_json_file(cls, file_path: str) -> pd.DataFrame:
        """Load M-Editor InputBatchFile JSON via the canonical v2 parser.

        The v2 `GenericFileParser` is the single source of truth for JSON
        parsing (same code path the upload endpoint uses). It preserves
        `segmentSig` -> `Segment ID` and `targetId` -> `Target ID` so the
        OutputBatchResultFile round-trip works.
        """
        load_start = time.time()
        try:
            from apps.lqa.processors.v2.generic_parser import GenericFileParser
            parser = GenericFileParser(file_path, file_type="json")
            df = parser.parse()
            logger.info(
                "JSON file parsed via v2 GenericFileParser: %s rows, columns: %s",
                len(df), list(df.columns),
            )
            return df
        except Exception as exc:
            logger.exception("Error loading JSON file %s", file_path)
            raise
        finally:
            logger.info("JSON load completed in %.3fs", time.time() - load_start)

    @classmethod
    def _load_xliff_file(cls, file_path: str, file_ext: str) -> pd.DataFrame:
        """Load XLIFF file into DataFrame"""
        load_start = time.time()

        try:
            logger.info(f"Starting XLIFF file load: {file_path} (extension: {file_ext})")
            
            # Map file extension to file type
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
                raise ValueError(f"Unsupported XLIFF extension: {file_ext}")

            logger.info(f"File type mapped to: {file_type}")

            # Get the appropriate parser
            logger.info(f"Getting file processor for type: {file_type}")
            parse_file, _, _ = FileParserService.get_file_processor(file_type)
            logger.info(f"File processor retrieved successfully")

            # Parse XLIFF file
            read_start = time.time()
            logger.info(f"Starting file parsing...")
            df = parse_file(file_path)
            read_time = time.time() - read_start
            logger.info(f"File parsed: {len(df)} rows, columns: {list(df.columns)}")

            # Clean up the DataFrame
            clean_start = time.time()
            df = cls._clean_dataframe(df)
            clean_time = time.time() - clean_start

            total_time = time.time() - load_start

            logger.info(
                f"Loaded XLIFF file ({file_ext}) in {total_time:.3f}s "
                f"(parse: {read_time:.3f}s, clean: {clean_time:.3f}s), "
                f"final rows: {len(df)}"
            )

            return df

        except Exception as e:
            total_time = time.time() - load_start
            import traceback
            error_details = traceback.format_exc()
            logger.error(f"Error loading XLIFF file {file_path}: {str(e)}\n{error_details}")
            raise

    @classmethod
    def _clean_dataframe(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and prepare DataFrame"""
        try:
            # Remove completely empty rows
            df = df.dropna(how="all")

            # Remove completely empty columns
            df = df.dropna(axis=1, how="all")

            # Reset index
            df = df.reset_index(drop=True)

            # Clean column names
            df.columns = df.columns.str.strip()

            return df

        except Exception as e:
            raise

    @classmethod
    def _add_segment_order(cls, df: pd.DataFrame) -> pd.DataFrame:
        try:
            # Create a copy to avoid modifying original
            df_with_order = df.copy()

            # Check if segment_order column already exists
            if "segment_order" in df_with_order.columns:
                return df_with_order

            # Add segment_order column at the beginning (1-based indexing)
            df_with_order.insert(0, "segment_order", range(1, len(df_with_order) + 1))

            return df_with_order

        except Exception as e:
            raise

    @classmethod
    def _prepare_row_range(cls, job: Job) -> Optional[Dict]:
        """
        Prepare normalized filter configuration from job settings.
        Returns None if no filtering is configured (all_segment or no filter set).

        Supports three mutually exclusive modes (checked in priority order):
        1. Row range: initial_row_number / final_row_number
        2. Percentage: percentage of total segments
        3. Word count: number_of_words limit
        """
        start = job.initial_row_number or 0
        end = job.final_row_number or 0
        percentage = getattr(job, 'percentage', 0) or 0
        number_of_words = getattr(job, 'number_of_words', 0) or 0

        # Priority 1: Row range filtering
        if start > 0 or end > 0:
            if start < 0 or end < 0:
                raise ValueError("Row numbers must be zero or positive integers.")

            if start and end and end > 0 and end < start:
                raise ValueError(
                    "final_row_number must be greater than or equal to initial_row_number."
                )

            start_index = start - 1 if start > 0 else 0
            end_index = end - 1 if end > 0 else None

            return {
                "filter_type": "row_range",
                "start_index": start_index,
                "end_index": end_index,
                "start_display": start if start > 0 else 1,
                "end_display": end if end > 0 else None,
            }

        # Priority 2: Percentage filtering
        if percentage > 0:
            if percentage > 100:
                raise ValueError("Percentage must be between 0.1 and 100.")
            return {
                "filter_type": "percentage",
                "percentage": percentage,
            }

        # Priority 3: Word count filtering
        if number_of_words > 0:
            return {
                "filter_type": "number_of_words",
                "number_of_words": number_of_words,
                "source_column": job.source_column,
            }

        return None

    @classmethod
    def _filter_dataframe_by_row_range(
        cls, df: pd.DataFrame, row_range: Optional[Dict]
    ) -> pd.DataFrame:
        if not row_range:
            return df

        filter_type = row_range.get("filter_type", "row_range")

        if filter_type == "row_range":
            return cls._apply_row_range_filter(df, row_range)
        elif filter_type == "percentage":
            return cls._apply_percentage_filter(df, row_range)
        elif filter_type == "number_of_words":
            return cls._apply_word_count_filter(df, row_range)
        else:
            return df

    @classmethod
    def _apply_row_range_filter(
        cls, df: pd.DataFrame, row_range: Dict
    ) -> pd.DataFrame:
        start_index = row_range.get("start_index", 0)
        end_index = row_range.get("end_index")
        slice_end = end_index + 1 if end_index is not None else None

        filtered_df = df.iloc[start_index:slice_end]
        if filtered_df.empty:
            start_display = row_range.get("start_display", start_index + 1)
            end_display = row_range.get("end_display")
            end_label = str(end_display) if end_display else "the end of the file"
            raise ValueError(
                f"No rows found within the selected range ({start_display} - {end_label})."
            )

        return filtered_df.reset_index(drop=True)

    @classmethod
    def _apply_percentage_filter(
        cls, df: pd.DataFrame, row_range: Dict
    ) -> pd.DataFrame:
        percentage = row_range.get("percentage", 100)
        total_rows = len(df)
        num_rows = max(1, int(round(total_rows * percentage / 100)))

        filtered_df = df.iloc[:num_rows]
        if filtered_df.empty:
            raise ValueError(
                f"No rows found after applying {percentage}% filter on {total_rows} total rows."
            )

        logger.info(
            f"Percentage filter: {percentage}% of {total_rows} rows = {num_rows} rows"
        )
        return filtered_df.reset_index(drop=True)

    @classmethod
    def _apply_word_count_filter(
        cls, df: pd.DataFrame, row_range: Dict
    ) -> pd.DataFrame:
        max_words = row_range.get("number_of_words", 0)
        source_column = row_range.get("source_column")

        if not source_column or source_column not in df.columns:
            # Try common source column names as fallback
            source_candidates = ["Source", "source", "source_text", "Source Text"]
            source_column = next(
                (col for col in source_candidates if col in df.columns), None
            )

        if not source_column:
            logger.warning(
                "Could not find source column for word count filtering, returning all rows"
            )
            return df

        cumulative_words = 0
        cutoff_index = len(df)

        for idx, row in df.iterrows():
            cell_value = row[source_column]
            word_count = len(str(cell_value).split()) if pd.notna(cell_value) else 0
            cumulative_words += word_count
            if cumulative_words >= max_words:
                cutoff_index = idx + 1  # include this row
                break

        filtered_df = df.iloc[:cutoff_index]
        if filtered_df.empty:
            raise ValueError(
                f"No rows found when applying word count limit of {max_words} words."
            )

        logger.info(
            f"Word count filter: limit {max_words} words, selected {len(filtered_df)} of {len(df)} rows "
            f"(~{cumulative_words} words)"
        )
        return filtered_df.reset_index(drop=True)

    @classmethod
    def _update_existing_file(cls, df: pd.DataFrame, file_upload) -> str:

        try:
            # Get the original file path
            if hasattr(file_upload, "file_source"):
                original_path = default_storage.path(file_upload.file_source.name)
            elif hasattr(file_upload, "file"):
                original_path = default_storage.path(file_upload.file.name)
            else:
                raise ValueError("Invalid file upload object")

            # Determine file type and save accordingly
            file_extension = Path(original_path).suffix.lower()

            if file_extension in [".xlsx", ".xls"]:
                # Save as Excel
                df.to_excel(original_path, index=False)
            elif file_extension in [".csv", ".tsv"]:
                # Save as CSV
                separator = "\t" if file_extension == ".tsv" else ","
                df.to_csv(original_path, index=False, sep=separator)
            elif file_extension == ".parquet":
                # Save as Parquet
                df.to_parquet(original_path, index=False)
            elif file_extension == ".json":
                # M-Editor InputBatchFile — don't rewrite. AI reads segments
                # from in-memory context_data["segments_data"] (per CLAUDE.md
                # rule #16); persisting segment_order back to disk would
                # corrupt the original JSON structure (segmentSig, targetId,
                # nested term[], etc.) into a flat CSV. Output goes via
                # OutputBatchResultFile from the file-download endpoint.
                pass
            else:
                # Default to CSV
                df.to_csv(original_path, index=False)

            return original_path

        except Exception as e:
            raise

    @classmethod
    def _save_dataframe_to_parquet(cls, df: pd.DataFrame, job: Job) -> str:
        try:
            # Create directory for job processing files
            job_dir = f"job_processing/{job.id}"

            # Create the directory if it doesn't exist
            os.makedirs(job_dir, exist_ok=True)

            # Generate filename with timestamp
            timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")

            # Try to save as Parquet first
            try:
                parquet_filename = f"processed_segments_{timestamp}.parquet"
                parquet_path = f"{job_dir}/{parquet_filename}"

                # Save DataFrame to Parquet
                df.to_parquet(parquet_path, index=False)

                return parquet_path

            except Exception as parquet_error:
                # Fallback to CSV
                csv_filename = f"processed_segments_{timestamp}.csv"
                csv_path = f"{job_dir}/{csv_filename}"

                # Save DataFrame to CSV
                df.to_csv(csv_path, index=False)

                return csv_path

        except Exception as e:
            raise

    @classmethod
    def _update_job_status(cls, job: Job, new_status: str) -> None:
        """Update job status"""
        try:
            job.status = new_status
            job.updated_at = timezone.now()
            job.save()

        except Exception as e:
            raise

    @classmethod
    def _update_job_stage(cls, job: Job, new_stage: str) -> None:
        """Update job stage"""
        try:
            job.stages = new_stage
            job.updated_at = timezone.now()
            job.save()

        except Exception as e:
            raise

    @classmethod
    def get_available_stages(cls) -> list:
        """Get list of available stages"""
        return [
            "ai1_processing",
            "ai2_processing",
            "reviewer",
            "translator",
            "arbitrator",
        ]

    @classmethod
    def get_next_stage(cls, current_stage: str) -> str:
        """Get the next stage in the workflow"""
        stages = cls.get_available_stages()
        try:
            current_index = stages.index(current_stage)
            if current_index < len(stages) - 1:
                return stages[current_index + 1]
            return current_stage
        except ValueError:
            return "ai1_processing"

    @classmethod
    def _create_processing_record(
        cls, job: Job, df: pd.DataFrame, updated_file_path: str
    ):

        try:
            processing_info = {
                "job_id": job.id,
                "total_segments": len(df),
                "updated_file_path": updated_file_path,
                "processed_at": timezone.now().isoformat(),
                "columns": df.columns.tolist(),
                "file_size_mb": df.memory_usage(deep=True).sum() / 1024 / 1024,
            }

            # TODO: Create a JobProcessingRecord model if needed
            # return JobProcessingRecord.objects.create(**processing_info)

            return None

        except Exception as e:
            return None

    @classmethod
    def _perform_term_base_matching(cls, job: Job, df: pd.DataFrame) -> Dict[str, Any]:

        tb_start_time = time.time()

        try:
            from apps.jobs.services.term_base_matching_service import (
                TermBaseMatchingService,
            )

            # Step 1: Convert DataFrame to segments format
            step1_start = time.time()
            segments_data = []
            for index, row in df.iterrows():
                segment = {"segment_order": row.get("segment_order", index + 1)}

                # Add source and target columns
                if job.source_column in df.columns:
                    segment[job.source_column] = str(row[job.source_column])
                if job.target_column in df.columns:
                    segment[job.target_column] = str(row[job.target_column])

                segments_data.append(segment)

            step1_time = time.time() - step1_start

            # Step 2: Perform term base matching
            step2_start = time.time()

            result = TermBaseMatchingService.match_job_segments(
                job_id=job.id, segments_data=segments_data
            )

            step2_time = time.time() - step2_start

            total_tb_time = time.time() - tb_start_time

            return result

        except Exception as e:
            total_tb_time = time.time() - tb_start_time
            return {"success": False, "error": str(e)}

    @classmethod
    def get_job_processing_info(cls, job_id: int) -> Dict[str, Any]:

        try:
            job = cls._get_job(job_id)
            if not job:
                return {"success": False, "error": "Job not found"}

            # Get the latest processing file
            job_dir = f"job_processing/{job_id}"

            # TODO: Implement logic to find the latest processing file
            # For now, return basic job info

            return {
                "success": True,
                "job_id": job.id,
                "job_name": job.name,
                "status": job.status,
                "created_at": job.created_at,
                "updated_at": job.updated_at,
                "file_upload": job.file_upload.file_name if job.file_upload else None,
                "source_column": job.source_column,
                "target_column": job.target_column,
            }

        except Exception as e:
            return {
                "success": False,
                "error": f"Failed to get processing info: {str(e)}",
            }

    @classmethod
    def prepare_ai_processing_context(
        cls, job: Job, df: pd.DataFrame = None, tb_matches_count: int = 0
    ) -> Dict[str, Any]:

        try:
            try:
                row_range = cls._prepare_row_range(job)
            except ValueError as range_error:
                logger.warning(
                    f"Invalid row range configuration for job {job.id}: {range_error}"
                )
                row_range = None

            # If DataFrame is not provided, try to load from file
            if df is None:
                file_upload = cls._get_job_file_upload(job)
                if file_upload:
                    df_result = cls._load_file_to_dataframe(file_upload)
                    if df_result["success"]:
                        df = cls._add_segment_order(df_result["dataframe"])
                        try:
                            df = cls._filter_dataframe_by_row_range(df, row_range)
                        except ValueError as range_error:
                            logger.warning(
                                f"No data found for configured row range while preparing AI context for job {job.id}: {range_error}"
                            )
                            df = pd.DataFrame()
                    else:
                        logger.error(
                            f"Failed to load file for job {job.id}: {df_result.get('error', 'unknown error')}"
                        )
                        df = pd.DataFrame()
                else:
                    logger.error(f"No file upload found for job {job.id}")
                    df = pd.DataFrame()

            # Prepare segments data
            segments_data = []
            if not df.empty:
                # Exclude non-serializable columns (like Tag Maps from XLIFF files)
                # These are only needed for file reconstruction, not AI processing
                df_for_serialization = df.copy()
                columns_to_exclude = ['Source Tag Map', 'Target Tag Map']
                for col in columns_to_exclude:
                    if col in df_for_serialization.columns:
                        df_for_serialization = df_for_serialization.drop(columns=[col])
                
                segments_data = df_for_serialization.to_dict("records")

            # Get term base matches count if not provided
            if tb_matches_count == 0 and job.term_base_id:
                from apps.term_base.models import TermBaseMatch

                tb_matches_count = TermBaseMatch.objects.filter(
                    job=job, is_deleted=False
                ).count()

            return {
                "job_id": job.id,
                "segments_data": segments_data,
                "term_base_matches": tb_matches_count,
                "style_guide": (
                    job.style_guide.content_backup if job.style_guide else None
                ),
                "source_language": (
                    job.source_language.name if job.source_language else "English"
                ),
                "target_language": (
                    job.target_language.name if job.target_language else "English"
                ),
            }

        except Exception as e:
            return {
                "job_id": job.id,
                "segments_data": [],
                "term_base_matches": 0,
                "style_guide": None,
                "source_language": "English",
                "target_language": "English",
            }
