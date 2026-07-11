"""
Automated Style Guide Service
Handles automated style guide file processing, parsing, and storage
"""

import logging
import os
from pathlib import Path
from typing import Dict, Any, Optional
from django.db import transaction
from django.core.files import File
from apps.style_guide.models import StyleGuideConfig
from apps.documents.models import Document
from apps.jobs.models import Job
from apps.languages.models import Language

logger = logging.getLogger(__name__)


class AutomatedStyleGuideService:
    """Service for automated style guide processing"""

    def __init__(self):
        self.supported_extensions = [".pdf", ".docx", ".txt", ".md"]

    def process_style_guide_file(
        self,
        file_path: str,
        job_id: int,
        source_language_code: str,
        target_language_code: str,
        style_guide_name: str,
        description: str = "",
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Process a style guide file and store in database

        Parameters
        ----------
        file_path : str
            Path to the style guide file
        job_id : int
            ID of the job this style guide belongs to
        source_language_code : str
            Source language code (e.g., 'en', 'fr')
        target_language_code : str
            Target language code (e.g., 'en', 'fr')
        style_guide_name : str
            Name for the style guide
        description : str
            Description of the style guide
        **kwargs
            Additional parameters

        Returns
        -------
        Dict containing processing results
        """
        try:
            # Validate file exists
            if not os.path.exists(file_path):
                return {"success": False, "error": f"File not found: {file_path}"}

            # Validate file extension
            file_ext = Path(file_path).suffix.lower()
            if file_ext not in self.supported_extensions:
                return {
                    "success": False,
                    "error": f"Unsupported file type: {file_ext}. Supported: {self.supported_extensions}",
                }

            # Get job
            try:
                job = Job.objects.get(id=job_id)
            except Job.DoesNotExist:
                return {"success": False, "error": f"Job with ID {job_id} not found"}

            # Get languages
            try:
                source_language = Language.objects.get(code=source_language_code)
                target_language = Language.objects.get(code=target_language_code)
            except Language.DoesNotExist as e:
                return {"success": False, "error": f"Language not found: {str(e)}"}

            # Create document record
            document = self._create_document_record(file_path, style_guide_name)

            # Create style guide config
            style_guide_config = self._create_style_guide_config(
                document=document,
                job=job,
                source_language=source_language,
                target_language=target_language,
                name=style_guide_name,
                description=description,
                **kwargs,
            )

            return {
                "success": True,
                "style_guide_id": style_guide_config.id,
                "document_id": document.id,
                "message": f"Successfully processed style guide: {style_guide_name}",
            }

        except Exception as e:
            logger.error(f"Error processing style guide file: {str(e)}")
            return {"success": False, "error": str(e)}

    def _create_document_record(self, file_path: str, name: str) -> Document:
        """Create a document record for the uploaded file"""
        with open(file_path, "rb") as f:
            document = Document(
                name=name, content_type=self._get_content_type(file_path)
            )
            document.file.save(os.path.basename(file_path), File(f), save=True)
        return document

    def _get_content_type(self, file_path: str) -> str:
        """Get MIME content type for file"""
        ext = Path(file_path).suffix.lower()
        content_types = {
            ".pdf": "application/pdf",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".txt": "text/plain",
            ".md": "text/markdown",
        }
        return content_types.get(ext, "application/octet-stream")

    def _create_style_guide_config(
        self,
        document: Document,
        job: Job,
        source_language: Language,
        target_language: Language,
        name: str,
        description: str = "",
        **kwargs,
    ) -> StyleGuideConfig:
        """Create style guide configuration"""
        return StyleGuideConfig.objects.create(
            name=name,
            client=job.project.client,
            source_language=source_language,
            target_language=target_language,
            created_by=job.user,
        )

    def get_style_guides_for_job(
        self, job_id: int, source_language_code: str, target_language_code: str
    ) -> Dict[str, Any]:
        """
        Get style guides for a specific job and language pair

        Parameters
        ----------
        job_id : int
            Job ID
        source_language_code : str
            Source language code
        target_language_code : str
            Target language code

        Returns
        -------
        Dict containing style guides
        """
        try:
            # Get style guides for the job
            job = Job.objects.get(id=job_id)
            style_guides = StyleGuideConfig.objects.filter(
                client=job.project.client,
                source_language__code=source_language_code,
                target_language__code=target_language_code,
            ).values("id", "name", "created_at", "is_processed")

            return {
                "success": True,
                "style_guides": list(style_guides),
                "total_style_guides": len(style_guides),
            }

        except Exception as e:
            logger.error(f"Error getting style guides: {str(e)}")
            return {"success": False, "error": str(e)}
