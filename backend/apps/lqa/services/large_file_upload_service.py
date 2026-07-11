"""
Large File Upload Service
Handles large translation file uploads with progress tracking and background processing
Supports configurable storage backends (local filesystem, Azure S3, etc.)
"""

import os
import logging
import mimetypes
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.utils import timezone
from django.db import transaction
from django.conf import settings
from celery import shared_task

from apps.lqa.models import LQATranslationFileUpload
from apps.documents.models import Document
from apps.projects.models import Project
from apps.jobs.models import Job
from apps.languages.models import Language
from apps.lqa.storage_config import StorageConfig

logger = logging.getLogger(__name__)


class StorageBackend:
    """Abstract storage backend interface"""

    def save_file(self, file_obj, file_path: str) -> str:
        """Save file and return the storage path/URL"""
        raise NotImplementedError

    def get_file_path(self, storage_path: str) -> str:
        """Get full file path for processing"""
        raise NotImplementedError

    def delete_file(self, storage_path: str) -> bool:
        """Delete file from storage"""
        raise NotImplementedError


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage backend"""

    def save_file(self, file_obj, file_path: str) -> str:
        """Save file to local filesystem"""
        # Reset file pointer to beginning
        file_obj.seek(0)
        return default_storage.save(file_path, ContentFile(file_obj.read()))

    def get_file_path(self, storage_path: str) -> str:
        """Get full local file path"""
        return default_storage.path(storage_path)

    def delete_file(self, storage_path: str) -> bool:
        """Delete file from local filesystem"""
        try:
            default_storage.delete(storage_path)
            return True
        except Exception as e:
            logger.error(f"Failed to delete file {storage_path}: {e}")
            return False


class AzureS3StorageBackend(StorageBackend):
    """Azure S3 storage backend (for future implementation)"""

    def __init__(self):
        # Azure S3 configuration will be loaded from settings
        self.connection_string = getattr(
            settings, "AZURE_STORAGE_CONNECTION_STRING", None
        )
        self.container_name = getattr(
            settings, "AZURE_STORAGE_CONTAINER", "lqa-uploads"
        )
        self.account_name = getattr(settings, "AZURE_STORAGE_ACCOUNT_NAME", None)
        self.account_key = getattr(settings, "AZURE_STORAGE_ACCOUNT_KEY", None)

    def save_file(self, file_obj, file_path: str) -> str:
        """Save file to Azure S3"""
        # TODO: Implement Azure S3 upload
        # This is a placeholder for future implementation
        logger.info(
            f"Azure S3 upload not yet implemented. Would upload to: {file_path}"
        )
        raise NotImplementedError("Azure S3 storage not yet implemented")

    def get_file_path(self, storage_path: str) -> str:
        """Get Azure S3 file URL for processing"""
        # TODO: Implement Azure S3 URL generation
        # This would return a temporary download URL or use Azure SDK
        raise NotImplementedError("Azure S3 storage not yet implemented")

    def delete_file(self, storage_path: str) -> bool:
        """Delete file from Azure S3"""
        # TODO: Implement Azure S3 deletion
        raise NotImplementedError("Azure S3 storage not yet implemented")


def get_storage_backend() -> StorageBackend:
    """Get the configured storage backend"""
    from apps.lqa.storage_config import StorageConfig

    storage_type = StorageConfig.get_storage_type()

    if storage_type == StorageConfig.AZURE_S3:
        if StorageConfig.is_azure_enabled():
            return AzureS3StorageBackend()
        else:
            logger.warning(
                "Azure S3 storage requested but not properly configured. Falling back to local storage."
            )
            return LocalStorageBackend()
    else:
        return LocalStorageBackend()


class TranslationFileUploadService:
    """Service for handling large file uploads"""

    ALLOWED_EXTENSIONS = {
        ".mqxliff": "mqxliff",
        ".mxliff": "mxliff",
        ".sdlxliff": "sdlxliff",
        ".xtmxliff": "xtmxliff",
        ".xliff": "xliff",  # Standard XLIFF format
        ".xlf": "xliff",  # Standard XLIFF format (short extension)
        ".xlsx": "xlsx",
        ".csv": "csv",
        ".tsv": "tsv",
    }

    MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # 2GB

    @classmethod
    def validate_file(cls, file_obj, original_filename: str) -> Tuple[bool, str]:
        """Validate uploaded file"""
        # Check file extension
        file_ext = Path(original_filename).suffix.lower()
        if file_ext not in cls.ALLOWED_EXTENSIONS:
            return (
                False,
                f"Unsupported file type: {file_ext}. Allowed: {', '.join(cls.ALLOWED_EXTENSIONS.keys())}",
            )

        # Check file size
        if hasattr(file_obj, "size") and file_obj.size > cls.MAX_FILE_SIZE:
            return (
                False,
                f"File too large: {file_obj.size} bytes. Maximum: {cls.MAX_FILE_SIZE} bytes",
            )

        return True, "File is valid"

    @classmethod
    def extract_file_metadata(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """Extract file metadata without full parsing"""
        metadata = {
            "file_type": file_type,
            "file_size": os.path.getsize(file_path),
            "extracted_at": timezone.now().isoformat(),
        }

        try:
            if file_type in ["xlsx", "csv", "tsv"]:
                metadata.update(cls._extract_spreadsheet_metadata(file_path, file_type))
            elif file_type in ["mqxliff", "mxliff", "sdlxliff", "xliff", "xtmxliff"]:
                metadata.update(cls._extract_xliff_metadata(file_path, file_type))
        except Exception as e:
            logger.warning(f"Failed to extract metadata for {file_path}: {e}")
            metadata["extraction_error"] = str(e)

        return metadata

    @classmethod
    def extract_parsed_headers(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """Extract parsed headers for frontend display"""
        headers = {"file_type": file_type, "extracted_at": timezone.now().isoformat()}

        try:
            if file_type in ["xlsx", "csv", "tsv"]:
                headers.update(cls._extract_spreadsheet_headers(file_path, file_type))
            elif file_type in ["mqxliff", "mxliff", "sdlxliff", "xtmxliff"]:
                headers.update(cls._extract_xliff_headers(file_path, file_type))
        except Exception as e:
            logger.warning(f"Failed to extract headers for {file_path}: {e}")
            headers["extraction_error"] = str(e)

        return headers

    @classmethod
    def _extract_spreadsheet_metadata(
        cls, file_path: str, file_type: str
    ) -> Dict[str, Any]:
        """Extract metadata from spreadsheet files"""
        import pandas as pd

        metadata = {}

        try:
            if file_type == "xlsx":
                # Read Excel file metadata
                excel_file = pd.ExcelFile(file_path)
                metadata["sheets"] = excel_file.sheet_names
                metadata["sheet_count"] = len(excel_file.sheet_names)

                # Get first sheet info
                if excel_file.sheet_names:
                    first_sheet = excel_file.sheet_names[0]
                    df = pd.read_excel(file_path, sheet_name=first_sheet, nrows=5)
                    metadata["columns"] = df.columns.tolist()
                    metadata["column_count"] = len(df.columns)
                    metadata["sample_rows"] = len(df)

            elif file_type in ["csv", "tsv"]:
                # Read CSV/TSV file metadata
                delimiter = "," if file_type == "csv" else "\t"
                df = pd.read_csv(file_path, delimiter=delimiter, nrows=5)
                metadata["columns"] = df.columns.tolist()
                metadata["column_count"] = len(df.columns)
                metadata["sample_rows"] = len(df)

        except Exception as e:
            metadata["error"] = f"Failed to read {file_type} file: {str(e)}"

        return metadata

    @classmethod
    def _extract_spreadsheet_headers(
        cls, file_path: str, file_type: str
    ) -> Dict[str, Any]:
        """Extract headers from spreadsheet files for frontend display"""
        import pandas as pd

        headers = {}

        try:
            if file_type == "xlsx":
                # Read Excel file headers
                excel_file = pd.ExcelFile(file_path)
                headers["sheets"] = excel_file.sheet_names
                headers["sheet_count"] = len(excel_file.sheet_names)

                # Get first sheet headers
                if excel_file.sheet_names:
                    first_sheet = excel_file.sheet_names[0]
                    df = pd.read_excel(file_path, sheet_name=first_sheet, nrows=1)
                    headers["columns"] = df.columns.tolist()
                    headers["column_count"] = len(df.columns)
                    headers["first_sheet"] = first_sheet

            elif file_type in ["csv", "tsv"]:
                # Read CSV/TSV file headers
                delimiter = "," if file_type == "csv" else "\t"
                df = pd.read_csv(file_path, delimiter=delimiter, nrows=1)
                headers["columns"] = df.columns.tolist()
                headers["column_count"] = len(df.columns)

        except Exception as e:
            headers["error"] = f"Failed to read {file_type} headers: {str(e)}"

        return headers

    @classmethod
    def _extract_xliff_metadata(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """Extract metadata from XLIFF files"""
        import xml.etree.ElementTree as ET

        metadata = {}

        try:
            # Parse XLIFF file to extract basic metadata
            tree = ET.parse(file_path)
            root = tree.getroot()

            # Extract namespace
            namespaces = {
                "xliff": "urn:oasis:names:tc:xliff:document:2.0",
                "mqxliff": "http://www.memoq.com/xliff",
                "sdlxliff": "http://www.sdl.com/xliff",
            }

            # Count translation units
            tu_elements = root.findall(".//xliff:unit", namespaces) or root.findall(
                ".//unit"
            )
            metadata["translation_units"] = len(tu_elements)

            # Extract source and target languages
            source_lang = root.get("srcLang") or root.get("source-language")
            target_lang = root.get("trgLang") or root.get("target-language")

            if source_lang:
                metadata["source_language"] = source_lang
            if target_lang:
                metadata["target_language"] = target_lang

            # Extract file information
            file_elements = root.findall(".//xliff:file", namespaces) or root.findall(
                ".//file"
            )
            if file_elements:
                metadata["files"] = [
                    file_elem.get("name", "") for file_elem in file_elements
                ]
                metadata["file_count"] = len(file_elements)

        except Exception as e:
            metadata["error"] = f"Failed to read {file_type} file: {str(e)}"

        return metadata

    @classmethod
    def _extract_xliff_headers(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """Extract headers from XLIFF files for frontend display"""
        import xml.etree.ElementTree as ET

        headers = {}

        try:
            # Parse XLIFF file to extract headers
            tree = ET.parse(file_path)
            root = tree.getroot()

            # Extract namespace
            namespaces = {
                "xliff": "urn:oasis:names:tc:xliff:document:2.0",
                "mqxliff": "http://www.memoq.com/xliff",
                "sdlxliff": "http://www.sdl.com/xliff",
            }

            # Extract source and target languages
            source_lang = root.get("srcLang") or root.get("source-language")
            target_lang = root.get("trgLang") or root.get("target-language")

            headers["source_language"] = source_lang
            headers["target_language"] = target_lang
            headers["xliff_version"] = root.get("version", "unknown")

            # Extract file information
            file_elements = root.findall(".//xliff:file", namespaces) or root.findall(
                ".//file"
            )
            if file_elements:
                headers["files"] = [
                    file_elem.get("name", "") for file_elem in file_elements
                ]
                headers["file_count"] = len(file_elements)

            # Count translation units
            tu_elements = root.findall(".//xliff:unit", namespaces) or root.findall(
                ".//unit"
            )
            headers["translation_units"] = len(tu_elements)

        except Exception as e:
            headers["error"] = f"Failed to read {file_type} headers: {str(e)}"

        return headers

    @classmethod
    def create_upload_record(
        cls,
        original_filename: str,
        file_type: str,
        user,
        project_id: int,
        job_id: Optional[int] = None,
    ) -> LQATranslationFileUpload:
        """Create a new upload record"""
        with transaction.atomic():
            upload = LQATranslationFileUpload.objects.create(
                original_filename=original_filename,
                file_type=file_type,
                created_by=user,
                project_id=project_id,
                job_id=job_id,
                upload_status="uploading",
                upload_progress=0,
            )
            logger.info(f"Created upload record: {upload.id} for {original_filename}")
            return upload

    @classmethod
    def update_upload_progress(cls, upload_id: int, progress: int) -> bool:
        """Update upload progress"""
        try:
            upload = LQATranslationFileUpload.objects.get(id=upload_id)
            upload.upload_progress = min(100, max(0, progress))

            if progress >= 100:
                upload.upload_status = "uploaded"
                upload.uploaded_at = timezone.now()

            upload.save()
            return True
        except LQATranslationFileUpload.DoesNotExist:
            logger.error(f"Upload record not found: {upload_id}")
            return False
        except Exception as e:
            logger.error(f"Failed to update upload progress: {e}")
            return False

    @classmethod
    def save_uploaded_file(
        cls, upload_id: int, file_obj, original_filename: str
    ) -> bool:
        """Save the uploaded file and extract metadata"""
        try:
            upload = LQATranslationFileUpload.objects.get(id=upload_id)
            storage_backend = get_storage_backend()

            # Create document record
            content_type, _ = mimetypes.guess_type(original_filename)
            if not content_type:
                content_type = "application/octet-stream"

            document = Document.objects.create(
                name=original_filename, content_type=content_type
            )

            # Save file using configured storage backend
            storage_config = StorageConfig.get_current_config()
            upload_dir = storage_config.get("upload_dir", "lqa_uploads/").rstrip("/")
            file_path = f"{upload_dir}/{original_filename}"
            storage_path = storage_backend.save_file(file_obj, file_path)

            # Django's default_storage.save() returns the actual saved filename (with unique suffix)
            # We need to use this exact path for storage operations
            logger.info(f"File saved with path: {storage_path}")

            # Store the storage path/URL in the document
            document.file.name = storage_path
            document.save()

            # Update upload record
            upload.uploaded_file = document
            upload.upload_status = "uploaded"
            upload.upload_progress = 100
            upload.uploaded_at = timezone.now()

            # Extract metadata and headers using the storage backend's file path
            processing_file_path = storage_backend.get_file_path(storage_path)
            metadata = cls.extract_file_metadata(processing_file_path, upload.file_type)
            headers = cls.extract_parsed_headers(processing_file_path, upload.file_type)

            upload.file_metadata = metadata
            upload.parsed_headers = headers
            upload.save()

            # Link Document directly to job if upload is linked to a job
            if upload.job:
                try:
                    # Link Document directly to the job
                    job = Job.objects.get(id=upload.job.id)
                    job.src_file = document
                    job.save()

                    logger.info(f"Linked Document {document.id} to job {job.id}")
                except Exception as e:
                    logger.error(f"Failed to link Document to job {upload.job.id}: {e}")

            logger.info(f"File saved successfully: {upload.id} -> {storage_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to save uploaded file: {e}")
            return False

    @classmethod
    def start_background_processing(cls, upload_id: int) -> bool:
        """Start background processing of the uploaded file"""
        try:
            upload = LQATranslationFileUpload.objects.get(id=upload_id)

            if not upload.can_start_processing:
                logger.error(f"Upload {upload_id} cannot start processing")
                return False

            # Start background task
            task = process_translation_file_task.delay(upload_id)
            upload.processing_task_id = task.id
            upload.upload_status = "processing"
            upload.save()

            logger.info(f"Started background processing for upload {upload_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to start background processing: {e}")
            return False


@shared_task(bind=True)
def process_translation_file_task(self, upload_id: int):
    """Background task to process translation uploaded files"""
    try:
        upload = LQATranslationFileUpload.objects.get(id=upload_id)
        logger.info(f"Starting processing for upload {upload_id}")

        # Update task ID
        upload.processing_task_id = self.request.id
        upload.save()

        # Get storage backend
        storage_backend = get_storage_backend()

        # Process the file using existing LQA processors
        from apps.lqa.processors import get_file_helpers

        storage_path = upload.uploaded_file.file.name
        file_path = storage_backend.get_file_path(storage_path)
        file_type = upload.file_type

        # Get the appropriate processor
        parse_file, create_original_target, insert_updated_targets = get_file_helpers(
            file_path, file_type=file_type
        )

        # Parse the file
        df = parse_file(file_path)

        # Update processing status
        upload.processing_progress = 100
        upload.upload_status = "completed"
        upload.processed_at = timezone.now()
        upload.save()

        logger.info(f"Completed processing for upload {upload_id}")
        return {
            "success": True,
            "upload_id": upload_id,
            "rows_processed": len(df) if df is not None else 0,
        }

    except Exception as e:
        logger.error(f"Error processing upload {upload_id}: {e}")

        try:
            upload = LQATranslationFileUpload.objects.get(id=upload_id)
            upload.upload_status = "failed"
            upload.processing_error = str(e)
            upload.save()
        except:
            pass

        return {"success": False, "upload_id": upload_id, "error": str(e)}
