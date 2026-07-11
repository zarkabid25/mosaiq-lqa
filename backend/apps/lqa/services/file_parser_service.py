"""
File Parser Service
Integrates the original MosAIQ-LQA file parsers with Django models
"""

import os
import logging
import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction

from apps.lqa.models import LQAFileProcessing, LQASegment
from apps.jobs.models import Job
from apps.documents.models import Document

logger = logging.getLogger(__name__)


class FileParserService:
    """
    Service for parsing translation files using the original MosAIQ-LQA parsers
    """

    # Supported file extensions and their corresponding parser modules
    SUPPORTED_EXTENSIONS = {
        ".xlsx": "xlsx",
        ".xls": "xlsx",  # Use xlsx parser for legacy Excel files
        ".csv": "csv",
        ".tsv": "csv",  # Use CSV parser for TSV files
        ".mqxliff": "mqxliff",
        ".sdlxliff": "sdlxliff",
        ".mxliff": "mxliff",
        ".xtmxliff": "xtmxliff",  # XTM International XLIFF
        ".xliff": "xliff",  # Standard XLIFF format (1.2 and 2.0)
        ".xlf": "xliff",  # Standard XLIFF format (short extension)
        ".txt": "txt",
    }

    @classmethod
    def get_file_processor(cls, file_type: str) -> Tuple[Any, Any, Any]:
        """
        Get the file processor functions for a given file type

        Args:
            file_type: File type identifier (e.g., 'xlsx', 'mqxliff')

        Returns:
            Tuple of (parse_file, create_original_target, insert_updated_targets) functions
        """
        try:
            # Import the appropriate processor module
            if file_type in ["xlsx", "xls"]:
                from apps.lqa.processors.xlsx import (
                    parse_file,
                    create_original_target,
                    insert_updated_targets,
                )
            elif file_type in ["csv", "tsv"]:
                from apps.lqa.processors.csv import (
                    parse_file,
                    create_original_target,
                    insert_updated_targets,
                )
            elif file_type in ["mqxliff", "mxliff"]:
                from apps.lqa.processors.mqxliff import (
                    parse_file,
                    create_original_target,
                    insert_updated_targets,
                )
            elif file_type == "sdlxliff":
                # SDL uses per-trans-unit <mrk mtype="seg" mid="N"> blocks; the
                # MQXLIFF parser doesn't understand these and would simplify
                # them to placeholder tags like "⟦mrk:0⟧" that leak into the
                # AI pipeline + scorecard. Route to the dedicated SDL parser.
                from apps.lqa.processors.sdlxliff import (
                    parse_file,
                    create_original_target,
                    insert_updated_targets,
                )
            elif file_type == "xtmxliff":
                from apps.lqa.processors.xtmxliff import (
                    parse_file,
                    create_original_target,
                    insert_updated_targets,
                )
            elif file_type == "xliff":
                from apps.lqa.processors.xliff import (
                    parse_file,
                    create_original_target,
                    insert_updated_targets,
                )
            else:
                raise ValueError(f"Unsupported file type: {file_type}")

            return parse_file, create_original_target, insert_updated_targets

        except ImportError as e:
            logger.error(f"Failed to import processor for {file_type}: {e}")
            raise ValueError(f"Processor not available for file type: {file_type}")

    @classmethod
    def validate_file_upload(cls, file_obj) -> Tuple[bool, str]:
        """
        Validate uploaded file

        Args:
            file_obj: Uploaded file object

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            # Check file size (max 1GB)
            max_size = 1 * 1024 * 1024 * 1024  # 1GB
            if file_obj.size > max_size:
                return (
                    False,
                    f"File size ({file_obj.size / 1024 / 1024:.1f}MB) exceeds maximum allowed size (1GB)",
                )

            # Check file extension
            file_name = file_obj.name.lower()
            file_ext = Path(file_name).suffix

            if file_ext not in cls.SUPPORTED_EXTENSIONS:
                supported = ", ".join(cls.SUPPORTED_EXTENSIONS.keys())
                return False, f"Unsupported file type. Supported types: {supported}"

            return True, "File is valid"

        except Exception as e:
            return False, f"Error validating file: {str(e)}"

    @classmethod
    def parse_file_for_job(cls, job: Job, file_processing: LQAFileProcessing) -> bool:
        """
        Parse file for a specific job and create segments

        Args:
            job: Job instance
            file_processing: File processing instance

        Returns:
            bool: True if parsing was successful
        """
        try:
            # Update parsing status
            file_processing.parsing_status = "processing"
            file_processing.save()

            # Get file path
            file_path = file_processing.original_file.file.path

            # Determine file type
            file_ext = Path(file_processing.original_file.name).suffix.lower()
            file_type = cls.SUPPORTED_EXTENSIONS.get(file_ext)

            if not file_type:
                raise ValueError(f"Unsupported file extension: {file_ext}")

            # Update file type in database
            file_processing.file_type = file_type
            file_processing.save()

            # Get processor functions
            parse_file, create_original_target, insert_updated_targets = (
                cls.get_file_processor(file_type)
            )

            # Parse file based on type
            if file_type in ["xlsx", "xls", "csv", "tsv"]:
                df = cls._parse_excel_csv(file_processing, parse_file)
            elif file_type in ["mqxliff", "sdlxliff", "mxliff", "xtmxliff", "xliff"]:
                df = cls._parse_xliff(file_processing, parse_file)
            else:
                raise ValueError(f"Unsupported file type: {file_type}")

            # Create segments from DataFrame
            cls._create_segments_from_dataframe(job, df, file_processing)

            # Update file processing status
            file_processing.is_parsed = True
            file_processing.parsing_status = "completed"
            file_processing.total_segments = len(df)
            file_processing.save()

            logger.info(f"Successfully parsed {len(df)} segments for job {job.name}")
            return True

        except Exception as e:
            logger.error(f"Error parsing file for job {job.name}: {str(e)}")
            file_processing.parsing_status = "error"
            file_processing.parsing_error = str(e)
            file_processing.save()
            return False

    @classmethod
    def _parse_excel_csv(
        cls, file_processing: LQAFileProcessing, parse_file_func
    ) -> pd.DataFrame:
        """Parse Excel/CSV files"""
        try:
            file_path = file_processing.original_file.file.path

            # Prepare parsing parameters
            kwargs = {}
            if file_processing.src_column:
                kwargs["source_column"] = file_processing.src_column
            if file_processing.trg_column:
                kwargs["target_column"] = file_processing.trg_column
            if Path(file_path).suffix.lower() == ".tsv":
                kwargs["delimiter"] = "\t"
            if file_processing.sheet_name:
                kwargs["sheet_name"] = file_processing.sheet_name
            if hasattr(file_processing, "include_hidden_rows"):
                kwargs["include_hidden"] = file_processing.include_hidden_rows

            # Parse file
            df = parse_file_func(file_path, **kwargs)

            return df

        except Exception as e:
            logger.error(f"Error parsing Excel/CSV file: {str(e)}")
            raise

    @classmethod
    def _parse_xliff(
        cls, file_processing: LQAFileProcessing, parse_file_func
    ) -> pd.DataFrame:
        """Parse XLIFF files"""
        try:
            file_path = file_processing.original_file.file.path

            # Parse XLIFF file
            df = parse_file_func(file_path)

            return df

        except Exception as e:
            logger.error(f"Error parsing XLIFF file: {str(e)}")
            raise

    @classmethod
    def _create_segments_from_dataframe(
        cls, job: Job, df: pd.DataFrame, file_processing: LQAFileProcessing
    ):
        """Create LQASegment objects from parsed DataFrame"""
        try:
            segments_to_create = []

            for index, row in df.iterrows():
                # Extract segment data
                segment_id = str(row.get("Segment ID", index + 1))
                source_text = str(row.get("Source", ""))
                target_text = str(row.get("Target", ""))

                # Extract additional data if available
                original_source = str(row.get("Original Source", source_text))
                original_target = str(row.get("Original Target", target_text))

                # Extract tag maps if available; serialize MqTagMapEntry objects to dicts
                source_tag_map = row.get("Source Tag Map", [])
                target_tag_map = row.get("Target Tag Map", [])

                def _serialize_tag_map(tag_map):
                    if not isinstance(tag_map, list):
                        return []
                    result = []
                    for entry in tag_map:
                        if hasattr(entry, 'to_dict'):
                            result.append(entry.to_dict())
                        elif isinstance(entry, dict):
                            result.append(entry)
                    return result

                source_tag_map = _serialize_tag_map(source_tag_map)
                target_tag_map = _serialize_tag_map(target_tag_map)

                # Extract metadata if available
                locked_status = str(row.get("Locked Status", ""))
                tm_percent = row.get("TM Percent", None)

                # Create segment object
                segment = LQASegment(
                    job=job,
                    segment_id=segment_id,
                    segment_order=index + 1,
                    source_text=source_text,
                    target_text=target_text,
                    original_source=original_source,
                    original_target=original_target,
                    source_tag_map=(
                        source_tag_map if isinstance(source_tag_map, list) else []
                    ),
                    target_tag_map=(
                        target_tag_map if isinstance(target_tag_map, list) else []
                    ),
                    locked_status=locked_status,
                    tm_percent=float(tm_percent) if tm_percent is not None else None,
                    is_processed=False,
                    processing_status="pending",
                )

                segments_to_create.append(segment)

            # Bulk create segments
            if segments_to_create:
                LQASegment.objects.bulk_create(segments_to_create, batch_size=1000)
                logger.info(
                    f"Created {len(segments_to_create)} segments for job {job.name}"
                )

        except Exception as e:
            logger.error(f"Error creating segments from DataFrame: {str(e)}")
            raise

    @classmethod
    def get_download_url(cls, file_processing: LQAFileProcessing) -> Optional[str]:
        """Get download URL for the original file"""
        try:
            if file_processing.original_file and file_processing.original_file.file:
                return file_processing.original_file.file.url
            return None
        except Exception as e:
            logger.error(f"Error getting download URL: {str(e)}")
            return None

    @classmethod
    def get_parsing_status(cls, file_processing: LQAFileProcessing) -> Dict[str, Any]:
        """Get comprehensive parsing status"""
        try:
            segments = file_processing.job.segments.all()

            return {
                "file_processing_id": file_processing.id,
                "file_name": (
                    file_processing.original_file.name
                    if file_processing.original_file
                    else None
                ),
                "file_type": file_processing.file_type,
                "is_parsed": file_processing.is_parsed,
                "parsing_status": file_processing.parsing_status,
                "parsing_error": file_processing.parsing_error,
                "total_segments": file_processing.total_segments,
                "processed_segments": segments.filter(is_processed=True).count(),
                "pending_segments": segments.filter(
                    processing_status="pending"
                ).count(),
                "error_segments": segments.filter(processing_status="error").count(),
                "download_url": cls.get_download_url(file_processing),
            }

        except Exception as e:
            logger.error(f"Error getting parsing status: {str(e)}")
            return {}
