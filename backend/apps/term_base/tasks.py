"""
Background tasks for Term Base processing
"""

import logging
import os
from celery import shared_task
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.db import transaction

from apps.term_base.models import TermBaseConfig, TermBaseEntry
from apps.term_base.services.term_base_manager import TermBaseManager
from apps.clients.models import ClientProfile
from apps.languages.models import Language

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def process_term_base_file_task(self, term_base_id: int, file_path: str):
    """
    Background task to process term base file and update the database record

    Parameters:
    -----------
    term_base_id : int
        ID of the pre-created TermBaseConfig record
    file_path : str
        Path to the uploaded file
    """
    try:
        logger.info(
            f"Starting term base file processing for ID: {term_base_id} (Attempt {self.request.retries + 1})"
        )

        # Get the pre-created term base record
        term_base = TermBaseConfig.objects.get(id=term_base_id)

        # Note: File processing is now handled in the update API when user provides source and target columns
        # This task is kept for backward compatibility but doesn't process the file anymore

        logger.info(
            f"Term base file uploaded successfully. ID: {term_base_id}, File: {file_path}"
        )
        logger.info(
            f"File processing will be done via update API when source and target columns are provided"
        )

        # Keep the file on disk (do not delete) - file retention as requested
        logger.info(f"File retained on disk: {file_path}")

        return {
            "success": True,
            "term_base_id": term_base_id,
            "message": "Term base file uploaded successfully. Use update API to process with source and target columns.",
            "file_path": file_path,
        }

    except Exception as e:
        logger.error(
            f"Error processing term base file for ID {term_base_id} (Attempt {self.request.retries + 1}): {str(e)}"
        )

        # Update the term base record with error status
        try:
            term_base = TermBaseConfig.objects.get(id=term_base_id)
            term_base.dataframe_backup = {
                "error": f"Error (Attempt {self.request.retries + 1}): {str(e)}",
                "status": "failed",
            }
            term_base.is_processed = False
            term_base.processing_error = str(e)
            term_base.save()
        except:
            pass

        # Check if we should retry
        if self.request.retries < self.max_retries:
            logger.info(
                f"Retrying term base processing for ID {term_base_id} (Attempt {self.request.retries + 1}/{self.max_retries})"
            )
            raise self.retry(
                exc=e, countdown=60 * (self.request.retries + 1)
            )  # Exponential backoff
        else:
            logger.error(
                f"Max retries reached for term base ID {term_base_id}. File kept for debugging: {file_path}"
            )
            # Keep the file for debugging on final failure
            return {
                "success": False,
                "term_base_id": term_base_id,
                "error": f"Max retries reached. Final error: {str(e)}",
                "file_kept_for_debugging": file_path,
            }
