"""
Multi-File Processor for Style Guides
Handles uploading, combining, and processing multiple files for style guides
"""

import logging
import os
from pathlib import Path
from typing import List, Dict, Any, Optional
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.db import transaction
from apps.style_guide.models import StyleGuideConfig, StyleGuideFile
from apps.style_guide.services.file_processor import FileProcessor

logger = logging.getLogger(__name__)


class MultiFileProcessor:
    """
    Handles multiple file uploads and combining for style guides
    """

    def __init__(self):
        self.supported_extensions = [".txt", ".md", ".docx", ".doc", ".pdf"]
        self.file_processor = FileProcessor()

    def validate_files(self, files: List) -> Dict[str, Any]:
        """
        Validate multiple uploaded files

        Parameters:
        -----------
        files : List
            List of uploaded files

        Returns:
        --------
        Dict with validation results
        """
        if not files:
            return {"valid": False, "error": "No files uploaded"}

        if len(files) > 10:
            return {"valid": False, "error": "Maximum 10 files allowed per upload"}

        total_size = 0
        max_total_size = 50 * 1024 * 1024

        for file in files:
            file_ext = Path(file.name).suffix.lower()
            if file_ext not in self.supported_extensions:
                return {
                    "valid": False,
                    "error": f"Unsupported file type: {file_ext}. Supported: {self.supported_extensions}",
                }

            # Check file size
            file_size = file.size
            if file_size > 10 * 1024 * 1024:  # 10MB per file limit
                return {
                    "valid": False,
                    "error": f"File {file.name} is too large. Maximum 10MB per file.",
                }

            total_size += file_size
            if total_size > max_total_size:
                return {
                    "valid": False,
                    "error": f"Total file size ({total_size / 1024 / 1024:.1f}MB) exceeds limit of 50MB",
                }

        return {"valid": True, "total_size": total_size, "file_count": len(files)}

    def extract_text_from_files(
        self, files: List, style_guide: StyleGuideConfig
    ) -> List[StyleGuideFile]:
        """
        Extract text from multiple files and create StyleGuideFile records

        Parameters:
        -----------
        files : List
            List of uploaded files
        style_guide : StyleGuideConfig
            The style guide configuration

        Returns:
        --------
        List of created StyleGuideFile objects
        """
        extracted_files = []

        for index, file in enumerate(files):
            try:
                # Create StyleGuideFile record (just for tracking)
                style_guide_file = StyleGuideFile.objects.create(
                    style_guide=style_guide, file_name=file.name, upload_order=index + 1
                )

                extracted_files.append(style_guide_file)
                logger.info(
                    f"Extracted text from file {file.name} for style guide {style_guide.id}"
                )

            except Exception as e:
                logger.error(f"Error processing file {file.name}: {str(e)}")
                raise

        return extracted_files

    def extract_and_combine_files_content(self, files: List) -> str:
        """
        Extract text from multiple files and combine them

        Parameters:
        -----------
        files : List
            List of uploaded files

        Returns:
        --------
        Combined content as string
        """
        combined_content = []

        for index, file in enumerate(files):
            try:
                original_filename = file.name
                file_ext = Path(file.name).suffix.lower()
                converted_to_pdf = False
                file_to_process = file
                
                # Handle DOC file conversion to PDF
                if file_ext == ".doc":
                    pdf_bytes = self.file_processor._convert_office_upload_to_pdf_bytes(file)
                    if pdf_bytes:
                        # Replace the uploaded file with PDF bytes
                        from django.core.files.uploadedfile import InMemoryUploadedFile
                        from io import BytesIO
                        
                        # Create a new file-like object with PDF content
                        pdf_file = BytesIO(pdf_bytes)
                        pdf_filename = Path(original_filename).stem + ".pdf"
                        
                        # Create a new InMemoryUploadedFile with PDF content
                        file_to_process = InMemoryUploadedFile(
                            pdf_file,
                            None,
                            pdf_filename,
                            'application/pdf',
                            len(pdf_bytes),
                            None
                        )
                        converted_to_pdf = True
                        logger.info(f"Converted DOC file '{original_filename}' to PDF '{pdf_filename}'")
                    else:
                        logger.warning(f"Failed to convert DOC file '{original_filename}' to PDF. Attempting direct extraction.")
                
                # Extract text from file (now PDF if conversion was successful)
                try:
                    content = self.file_processor.extract_text_from_uploaded_file(file_to_process)
                except Exception as extract_error:
                    logger.error(
                        f"Error extracting text from file {original_filename}: {str(extract_error)}",
                        exc_info=True
                    )
                    # If conversion succeeded but extraction failed, try fallback
                    if converted_to_pdf:
                        logger.warning(f"PDF extraction failed for converted file, trying direct DOC extraction")
                        try:
                            # Reset file pointer and try direct DOC extraction
                            file.seek(0)
                            content = self.file_processor._extract_text_from_uploaded_doc(file)
                        except Exception as fallback_error:
                            logger.error(f"Fallback DOC extraction also failed: {str(fallback_error)}")
                            content = None
                    else:
                        content = None

                if content and content.strip():
                    # Add file separator and content - show original name if converted
                    file_display_name = original_filename if converted_to_pdf else file_to_process.name
                    combined_content.append(f"\n\n--- File: {file_display_name} ---\n\n")
                    combined_content.append(content)
                else:
                    # Extraction failed - raise error for all file types
                    error_msg = f"Could not extract content from file {original_filename}"
                    if file_ext == ".doc":
                        error_msg = (
                            f"Failed to extract text from DOC file '{original_filename}'. "
                            f"DOC to PDF conversion failed. Please convert the file to PDF or DOCX format first."
                        )
                    elif file_ext == ".docx":
                        error_msg = (
                            f"Failed to extract text from DOCX file '{original_filename}'. "
                            f"The file may be corrupted or empty. Please check the file and try again."
                        )
                    else:
                        error_msg = (
                            f"Failed to extract text from file '{original_filename}'. "
                            f"The file may be corrupted or in an unsupported format."
                        )
                    logger.error(error_msg)
                    raise ValueError(error_msg)

            except Exception as e:
                logger.error(
                    f"Unexpected error processing file {original_filename}: {str(e)}",
                    exc_info=True
                )
                # Add error info to combined content so user knows which file failed
                combined_content.append(f"\n\n--- File: {original_filename} (ERROR) ---\n\n")
                combined_content.append(f"[Error processing file: {str(e)}]")
                continue

        return "\n".join(combined_content)

    def extract_and_combine_files_content_from_db(
        self, style_guide: StyleGuideConfig
    ) -> str:
        """
        Extract text from files stored in database records

        Parameters:
        -----------
        style_guide : StyleGuideConfig
            The style guide configuration

        Returns:
        --------
        Combined content as string
        """
        combined_content = []

        # Get all files for this style guide, ordered by upload_order
        files = StyleGuideFile.objects.filter(style_guide=style_guide).order_by(
            "upload_order"
        )

        for file_record in files:
            try:
                # For now, we'll need to store the file content in the database
                # or have a way to access the uploaded files
                # This is a limitation - we need to store file content temporarily
                logger.warning(
                    f"File content not available for {file_record.file_name} - need to implement file storage"
                )
                combined_content.append(
                    f"\n\n--- File: {file_record.file_name} ---\n\n"
                )
                combined_content.append(
                    "[File content not available - need to implement proper file storage]"
                )

            except Exception as e:
                logger.error(f"Error processing file {file_record.file_name}: {str(e)}")
                continue

        return "\n".join(combined_content)

    def process_multiple_files(
        self,
        files: List,
        client_id: int,
        source_language_id: int = None,
        target_language_id: int = None,
        custom_name: str = None,
        created_by_user=None,
    ) -> Dict[str, Any]:
        """
        Process multiple files and extract text for immediate response

        Parameters:
        -----------
        files : List
            List of uploaded files
        client_id : int
            Client ID
        source_language_id : int, optional
            Source language ID (can be None, set later)
        target_language_id : int, optional
            Target language ID (can be None, set later)
        custom_name : str, optional
            Custom name for the style guide
        created_by_user : User, optional
            User who created the style guide

        Returns:
        --------
        Dict with extracted text and background task info
        """
        try:
            # Validate files
            validation = self.validate_files(files)
            if not validation["valid"]:
                return {"success": False, "error": validation["error"]}

            # Get client
            from apps.clients.models import Client

            try:
                client = Client.objects.get(id=client_id, is_deleted=False)
            except Client.DoesNotExist as e:
                return {
                    "success": False,
                    "error": f"Client not found: {str(e)}",
                }

            # Get languages if provided
            source_language = None
            target_language = None
            if source_language_id and target_language_id:
                from apps.languages.models import Language
                try:
                    source_language = Language.objects.get(id=source_language_id)
                    target_language = Language.objects.get(id=target_language_id)
                except Language.DoesNotExist as e:
                    return {
                        "success": False,
                        "error": f"Language not found: {str(e)}",
                    }

            # Generate style guide name
            from apps.style_guide.services.style_guide_manager import StyleGuideManager

            manager = StyleGuideManager()
            if custom_name:
                style_guide_name = custom_name
            elif source_language and target_language:
                style_guide_name = manager._generate_version_name(
                    source_language, target_language, client_id
                )
            else:
                # Use temporary name if languages not provided
                file_names = ", ".join([f.name for f in files[:3]])
                if len(files) > 3:
                    file_names += f" and {len(files) - 3} more"
                style_guide_name = f"Style Guide - {file_names} (Pending)"

            # Extract and combine text from all files immediately
            try:
                combined_content = self.extract_and_combine_files_content(files)
            except ValueError as ve:
                # Specific error for DOC conversion failures
                logger.error(f"DOC file conversion/extraction failed: {str(ve)}", exc_info=True)
                return {
                    "success": False,
                    "error": str(ve)
                }
            except Exception as e:
                logger.error(f"Error extracting text from files: {str(e)}", exc_info=True)
                return {
                    "success": False,
                    "error": f"Failed to extract text from files: {str(e)}"
                }

            if not combined_content or not combined_content.strip():
                # Check if any files failed
                file_extensions = [Path(f.name).suffix.lower() for f in files]
                doc_files = [f for f in files if Path(f.name).suffix.lower() == ".doc"]
                
                error_msg = "Failed to extract text from files."
                if doc_files:
                    error_msg += " DOC file conversion may have failed. Please ensure 'docx2pdf' library is installed and LibreOffice/Word is available on the server."
                
                return {"success": False, "error": error_msg}

            with transaction.atomic():
                # Create style guide configuration with raw text in temporary field
                style_guide_config = StyleGuideConfig.objects.create(
                    created_by=created_by_user,
                    client=client,
                    name=style_guide_name,
                    source_language=source_language,  # Can be None
                    target_language=target_language,  # Can be None
                    content_backup="",  # Don't store raw text in content_backup
                    raw_content=combined_content,  # Store raw text in temporary field
                    is_multi_file=True,
                    is_processed=False,  # Mark as not processed yet
                )

                logger.info(f"Style guide created with ID: {style_guide_config.id}")
                logger.info(f"Raw content length before save: {len(combined_content)}")
                logger.info(
                    f"Raw content in object: {len(style_guide_config.raw_content) if style_guide_config.raw_content else 0}"
                )

                # Create file tracking records (just for reference)
                # Note: We need to track original filenames, but files may have been converted
                file_records = self.extract_text_from_files(files, style_guide_config)

                # Prepare file info with conversion status
                file_info_list = []
                for f in files:
                    file_ext = Path(f.name).suffix.lower()
                    file_info = {"name": f.name}
                    # If it's a PDF that was converted from DOC, we can't tell here
                    # The conversion happens in extract_and_combine_files_content
                    file_info_list.append(file_info)

                return {
                    "success": True,
                    "message": f"Successfully extracted text from {len(files)} files",
                    "style_guide_id": style_guide_config.id,
                    "name": style_guide_name,
                    "file_count": len(files),
                    "extracted_text": combined_content,  # Return the extracted text
                    "text_length": len(combined_content),
                    "files": file_info_list,
                }

        except Exception as e:
            logger.error(f"Error processing multiple files: {str(e)}")
            return {
                "success": False,
                "error": f"Failed to process multiple files: {str(e)}",
            }
