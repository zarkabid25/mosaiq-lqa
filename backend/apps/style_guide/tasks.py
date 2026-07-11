"""
Background tasks for Style Guide processing
"""

import logging
import os
from celery import shared_task
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.db import transaction
from datetime import datetime, timedelta
from django.utils import timezone
from apps.style_guide.models import StyleGuideConfig, StyleGuideEntry

from apps.style_guide.models import StyleGuideConfig, StyleGuideEntry
from apps.style_guide.services.style_guide_manager import StyleGuideManager
from apps.clients.models import ClientProfile
from apps.languages.models import Language

logger = logging.getLogger(__name__)


@shared_task(bind=True)
def process_style_guide_ai_task(self, style_guide_id: int):
    """
    Background task to process style guide content with AI

    Parameters:
    -----------
    style_guide_id : int
        ID of the StyleGuideConfig record to process
    """
    try:
        logger.info(f"Starting AI processing for style guide ID: {style_guide_id}")

        # Get the style guide record
        style_guide = StyleGuideConfig.objects.get(id=style_guide_id)

        # Get raw content from the temporary field
        raw_content = style_guide.raw_content

        if not raw_content:
            logger.error(f"No raw content found for style guide ID: {style_guide_id}")
            return {
                "success": False,
                "style_guide_id": style_guide_id,
                "error": "No raw content found for processing",
            }

        processed_content = None
        try:
            # Import and initialize Gemini AI service with error handling
            try:
                from apps.style_guide.services.gemini_ai_service import GeminiAIService

                gemini_service = GeminiAIService()
                processed_content = (
                    gemini_service.process_style_guide_content_with_retry(raw_content)
                )

                if processed_content:
                    logger.info(
                        f"Successfully processed content with Gemini AI for style guide ID: {style_guide_id}"
                    )
                else:
                    logger.warning(
                        f"Gemini AI processing failed after all retries, storing raw content for style guide ID: {style_guide_id}"
                    )
                    processed_content = raw_content

            except Exception as ai_error:
                logger.error(
                    f"Error in Gemini AI processing for style guide ID {style_guide_id}: {str(ai_error)}"
                )
                logger.error(f"Falling back to raw content storage")
                # Fallback to raw content if AI processing fails
                processed_content = raw_content

        except Exception as ai_error:
            logger.error(
                f"Error in AI processing for style guide ID {style_guide_id}: {str(ai_error)}"
            )
            # Fallback to raw content if AI processing fails
            processed_content = raw_content

        # Update the style guide record
        with transaction.atomic():
            style_guide.content_backup = processed_content
            style_guide.is_processed = True
            style_guide.processing_error = None
            style_guide.save()

            # Create style guide entries from processed content
            manager = StyleGuideManager()
            entries_created = manager.create_entries_from_processed_content(
                style_guide, processed_content
            )

            logger.info(
                f"Style guide AI processing completed. ID: {style_guide_id}, Entries created: {entries_created}"
            )

        return {
            "success": True,
            "style_guide_id": style_guide_id,
            "entries_created": entries_created,
            "processed_content_length": (
                len(processed_content) if processed_content else 0
            ),
        }

    except StyleGuideConfig.DoesNotExist:
        logger.error(f"Style guide with ID {style_guide_id} not found")
        return {
            "success": False,
            "style_guide_id": style_guide_id,
            "error": "Style guide not found",
        }
    except Exception as e:
        logger.error(
            f"Error in AI processing task for style guide ID {style_guide_id}: {str(e)}"
        )

        # Update the style guide record with error
        try:
            style_guide = StyleGuideConfig.objects.get(id=style_guide_id)
            style_guide.processing_error = str(e)
            style_guide.save()
        except StyleGuideConfig.DoesNotExist:
            pass

        return {"success": False, "style_guide_id": style_guide_id, "error": str(e)}


# Legacy task - kept for backward compatibility but renamed
@shared_task(bind=True)
def process_style_guide_file_task(self, style_guide_id: int, file_path: str = None):
    """
    Background task to process style guide file and update the database record

    Parameters:
    -----------
    style_guide_id : int
        ID of the pre-created StyleGuideConfig record
    file_path : str, optional
        Path to the uploaded file (None for multi-file processing)
    """
    try:
        logger.info(f"Starting style guide file processing for ID: {style_guide_id}")

        # Get the pre-created style guide record
        style_guide = StyleGuideConfig.objects.get(id=style_guide_id)

        # Process the file using the manager
        manager = StyleGuideManager()

        # Get raw content from the temporary field
        raw_content = style_guide.raw_content

        if not raw_content:
            logger.error(f"No raw content found for style guide ID: {style_guide_id}")
            return {
                "success": False,
                "style_guide_id": style_guide_id,
                "error": "No raw content found for processing",
            }

        if raw_content:
            processed_content = None
            try:
                # Import and initialize Gemini AI service with error handling
                try:
                    from apps.style_guide.services.gemini_ai_service import (
                        GeminiAIService,
                    )

                    gemini_service = GeminiAIService()
                    processed_content = (
                        gemini_service.process_style_guide_content_with_retry(
                            raw_content
                        )
                    )

                    if processed_content:
                        logger.info(
                            f"Successfully processed content with Gemini AI for style guide ID: {style_guide_id}"
                        )
                    else:
                        logger.warning(
                            f"Gemini AI processing failed after all retries, storing raw content for style guide ID: {style_guide_id}"
                        )
                        processed_content = raw_content

                except Exception as ai_error:
                    logger.error(
                        f"Error in Gemini AI processing for style guide ID {style_guide_id}: {str(ai_error)}"
                    )
                    logger.error(f"Falling back to raw content storage")
                    # Fallback to raw content if AI processing fails
                    processed_content = raw_content

            except Exception as ai_error:
                logger.error(
                    f"Critical error in Gemini AI service initialization for style guide ID {style_guide_id}: {str(ai_error)}"
                )
                # Fallback to raw content if AI service fails completely
                processed_content = raw_content

            # Update the style guide with processed content (store AI output)
            with transaction.atomic():
                style_guide.content_backup = (
                    processed_content  # Store AI-processed content
                )
                # Keep raw_content for reference - don't clear it
                style_guide.is_processed = True
                style_guide.processing_error = None
                style_guide.save()

            # Create style guide entries from processed content (outside transaction to handle duplicates)
            if processed_content:
                entries_created = manager._create_style_guide_entries_from_raw_content(
                    style_guide,
                    processed_content,
                    style_guide.source_language,
                    style_guide.target_language,
                )
                logger.info(
                    f"Created {entries_created} style guide entries for ID: {style_guide_id}"
                )

            logger.info(
                f"Style guide processing completed. ID: {style_guide_id}, Content stored: {len(raw_content)} characters"
            )

            # Clean up the temporary file (only for single file uploads)
            # For multi-file uploads, files are not saved to disk, so no cleanup needed
            if (
                not style_guide.is_multi_file
                and file_path
                and os.path.exists(file_path)
            ):
                os.remove(file_path)

            return {
                "success": True,
                "style_guide_id": style_guide_id,
                "content_length": len(processed_content) if processed_content else 0,
                "message": "Style guide processing completed successfully",
            }
        else:
            logger.error(f"Failed to read style guide file for ID: {style_guide_id}")
            return {
                "success": False,
                "style_guide_id": style_guide_id,
                "error": "Failed to read file content",
            }

    except Exception as e:
        logger.error(
            f"Error processing style guide file for ID {style_guide_id}: {str(e)}"
        )

        # Update the style guide record with error status
        try:
            style_guide = StyleGuideConfig.objects.get(id=style_guide_id)
            style_guide.content_backup = (
                f"Error (Attempt {self.request.retries + 1}): {str(e)}"
            )
            style_guide.is_processed = False
            style_guide.processing_error = str(e)
            style_guide.save()
        except:
            pass

        # Clean up the temporary file (only for single file uploads)
        if file_path and os.path.exists(file_path):
            os.remove(file_path)

        return {"success": False, "style_guide_id": style_guide_id, "error": str(e)}


@shared_task(bind=True)
def cleanup_old_style_guides_task(self, days_old: int = 30):
    """
    Background task to cleanup old style guide files and entries.

    Parameters
    ----------
    days_old : int
        Number of days after which to consider style guides as old

    Returns
    -------
    Dict containing cleanup results
    """
    try:
        logger.info(f"Starting cleanup of style guides older than {days_old} days")

        # Calculate cutoff date
        cutoff_date = timezone.now() - timedelta(days=days_old)

        # Find old style guides
        old_style_guides = StyleGuideConfig.objects.filter(created_at__lt=cutoff_date)

        deleted_count = 0
        for style_guide in old_style_guides:
            try:
                # Delete associated entries first
                StyleGuideEntry.objects.filter(style_guide=style_guide).delete()

                # Delete the style guide
                style_guide.delete()
                deleted_count += 1

                logger.info(f"Deleted old style guide: {style_guide.name}")

            except Exception as e:
                logger.error(f"Error deleting style guide {style_guide.name}: {str(e)}")
                continue

        logger.info(
            f"Style guide cleanup completed. Deleted {deleted_count} style guides"
        )
        return {
            "success": True,
            "deleted_count": deleted_count,
            "message": f"Successfully deleted {deleted_count} old style guides",
        }

    except Exception as e:
        logger.error(f"Error in cleanup task: {str(e)}")
        return {"success": False, "error": str(e)}
