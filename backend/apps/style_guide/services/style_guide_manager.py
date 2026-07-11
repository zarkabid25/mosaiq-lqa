"""
Style Guide Manager
Handles storing, retrieving, and versioning style guides for specific language pairs
"""

import logging
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from django.db import transaction
from django.core.files import File
from apps.style_guide.services.file_processor import FileProcessor
from apps.style_guide.models import StyleGuideConfig, StyleGuideEntry
from apps.documents.models import Document
from apps.jobs.models import Job
from apps.languages.models import Language

logger = logging.getLogger(__name__)


class StyleGuideManager:
    """
    Manages style guides for specific language pairs with versioning support.
    Allows users to:
    1. Store style guides for language pairs
    2. Retrieve existing style guides
    3. Choose between stored or upload new
    4. Parse style guide content into structured entries
    5. Display data on frontend
    """

    def __init__(self):
        self.supported_extensions = [".txt", ".md", ".docx", ".doc", ".pdf"]

    def get_available_style_guides(
        self, client_id: int, source_language_id: int, target_language_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get all available style guides for a client and language pair.
        Returns list of style guides with version info.
        """
        try:
            # Get language objects
            source_language = Language.objects.get(id=source_language_id)
            target_language = Language.objects.get(id=target_language_id)

            style_guides = StyleGuideConfig.objects.filter(
                client_id=client_id,
                source_language=source_language,
                target_language=target_language,
                is_saved=True,
            ).order_by("-created_at")

            available_guides = []
            for sg in style_guides:
                entry_count = StyleGuideEntry.objects.filter(
                    style_guide=sg, is_active=True
                ).count()

                available_guides.append(
                    {
                        "id": sg.id,
                        "name": sg.name,
                        "version": self._extract_version_from_name(sg.name),
                        "entry_count": entry_count,
                        "created_at": sg.created_at,
                        "created_by": sg.created_by.email if sg.created_by else None,
                        "is_default": sg.is_default,
                    }
                )

            return available_guides

        except Exception as e:
            logger.error(f"Error getting available style guides: {str(e)}")
            return []

    def _extract_version_from_name(self, name: str) -> str:
        """Extract version from style guide name (e.g., 'en_fr_v2' -> 'v2')"""
        if "_" in name:
            parts = name.split("_")
            if len(parts) >= 3 and parts[-1].startswith("v"):
                return parts[-1]
        return "v1"  # Default version

    def _generate_version_name(
        self,
        source_language: Language,
        target_language: Language,
        client_id: int,
        custom_name: str = None,
    ) -> str:
        """Generate versioned name for style guide with client-specific versioning"""
        base_name = f"{source_language.code}_{target_language.code}"

        if custom_name:
            return f"{base_name}_{custom_name}"

        # Find next version number for this specific client and language pair
        existing_guides = StyleGuideConfig.objects.filter(
            client_id=client_id,
            source_language=source_language,
            target_language=target_language,
            name__startswith=base_name,
        ).count()

        version_number = existing_guides + 1
        return f"{base_name}_v{version_number}"

    def store_style_guide_from_file(
        self,
        file_path: str,
        client_id: int,
        source_language_id: int,
        target_language_id: int,
        custom_name: str = None,
        created_by_user=None,
    ) -> Dict[str, Any]:
        """
        Store a new style guide from uploaded file.

        Parameters
        ----------
        file_path : str
            Path to the style guide file
        client_id : int
            Client ID
        source_language_id : int
            Source language ID
        target_language_id : int
            Target language ID
        custom_name : str, optional
            Custom name for the style guide
        created_by_user : User, optional
            User who created the style guide

        Returns
        -------
        Dict containing processing results
        """
        try:
            # Validate file exists
            if not Path(file_path).exists():
                return {"success": False, "error": f"File not found: {file_path}"}

            # Validate file extension
            file_ext = Path(file_path).suffix.lower()
            if file_ext not in self.supported_extensions:
                return {
                    "success": False,
                    "error": f"Unsupported file type: {file_ext}. Supported: {self.supported_extensions}",
                }

            # Get languages and client
            try:
                source_language = Language.objects.get(id=source_language_id)
                target_language = Language.objects.get(id=target_language_id)
                from apps.clients.models import ClientProfile

                client = ClientProfile.objects.get(id=client_id)
            except (Language.DoesNotExist, ClientProfile.DoesNotExist) as e:
                return {
                    "success": False,
                    "error": f"Language or Client not found: {str(e)}",
                }

            # Generate name
            style_guide_name = self._generate_version_name(
                source_language, target_language, client_id, custom_name
            )

            # Read raw content from file
            raw_content = self._read_file_content(file_path)

            with transaction.atomic():
                # Create style guide config
                style_guide_config = StyleGuideConfig.objects.create(
                    created_by=created_by_user,
                    client=client,
                    name=style_guide_name,
                    source_language=source_language,
                    target_language=target_language,
                    content_backup=raw_content,
                )

                # Create style guide entries from raw content
                entries_created = self._create_style_guide_entries_from_raw_content(
                    style_guide_config, raw_content, source_language, target_language
                )

                return {
                    "success": True,
                    "message": f"Style guide stored successfully",
                    "style_guide_id": style_guide_config.id,
                    "name": style_guide_name,
                    "entries_stored": entries_created,
                }

        except Exception as e:
            logger.error(f"Error storing style guide: {str(e)}")
            return {"success": False, "error": f"Failed to store style guide: {str(e)}"}

    def _read_file_content(self, file_path: str) -> str:
        """
        Read raw content from file using the file processor.

        Parameters
        ----------
        file_path : str
            Path to the file

        Returns
        -------
        Raw content as string
        """
        try:
            file_processor = FileProcessor()
            if not file_processor.validate_file(file_path):
                logger.error(f"File validation failed: {file_path}")
                return ""
            content = file_processor.extract_text_from_file(file_path)

            if content:
                logger.info(
                    f"Successfully extracted {len(content)} characters from {file_path}"
                )
                return content
            else:
                logger.error(f"Failed to extract content from {file_path}")
                return ""
        except Exception as e:
            logger.error(f"Error reading file content: {str(e)}")
            return ""

    def _create_document_record(
        self, file_path: str, style_guide_name: str
    ) -> Document:
        """Create a document record for the style guide file"""
        file_name = Path(file_path).name
        with open(file_path, "rb") as f:
            document = Document(
                name=f"{style_guide_name}_{file_name}",
                content_type=self._get_content_type(file_path),
            )
            document.file.save(file_name, File(f), save=True)
        return document

    def _get_content_type(self, file_path: str) -> str:
        """Get MIME content type for file"""
        ext = Path(file_path).suffix.lower()
        content_types = {
            ".txt": "text/plain",
            ".md": "text/markdown",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".pdf": "application/pdf",
        }
        return content_types.get(ext, "text/plain")

    def _create_style_guide_entries_from_raw_content(
        self,
        style_guide_config: StyleGuideConfig,
        raw_content: str,
        source_language: Language,
        target_language: Language,
    ) -> int:
        """Create style guide entries from raw content"""
        entries_created = 0

        try:
            # Parse content into sections
            sections = self._parse_content_sections(raw_content)

            for section in sections:
                category = section.get("title", "General")
                rules = section.get("rules", [])

                for rule in rules:
                    try:
                        entry, created = StyleGuideEntry.objects.get_or_create(
                            style_guide=style_guide_config,
                            category=category,
                            rule_title=rule.get("title", ""),
                            source_language=source_language,
                            target_language=target_language,
                            defaults={
                                "rule_content": rule.get("content", ""),
                                "examples": rule.get("examples", ""),
                                "priority": 1,
                            },
                        )

                        if created:
                            entries_created += 1
                        else:
                            entry.rule_content = rule.get("content", "")
                            entry.examples = rule.get("examples", "")
                            entry.save()
                            entries_created += 1

                    except Exception as e:
                        logger.warning(
                            f"Failed to create/update entry for rule: {rule.get('title', '')} - {str(e)}"
                        )
                        continue

            return entries_created

        except Exception as e:
            logger.error(f"Error creating style guide entries: {str(e)}")
            return entries_created

    def create_entries_from_processed_content(
        self, style_guide_config: StyleGuideConfig, processed_content: str
    ) -> int:
        """Create style guide entries from AI processed content"""
        entries_created = 0

        try:
            # Get source and target languages from the style guide config
            source_language = style_guide_config.source_language
            target_language = style_guide_config.target_language

            if not source_language or not target_language:
                logger.error(
                    f"Missing source or target language for style guide {style_guide_config.id}"
                )
                return 0

            # Use the existing method to create entries
            entries_created = self._create_style_guide_entries_from_raw_content(
                style_guide_config, processed_content, source_language, target_language
            )

            logger.info(
                f"Created {entries_created} style guide entries for style guide {style_guide_config.id}"
            )
            return entries_created

        except Exception as e:
            logger.error(f"Error creating entries from processed content: {str(e)}")
            return 0

    def _parse_content_sections(self, content: str) -> List[Dict[str, Any]]:
        """
        Parse content into structured sections.
        This is a basic parser that can be enhanced based on specific style guide formats.
        """
        sections = []

        # Split by common section markers
        section_patterns = [
            r"^(\d+\.\s*[A-Z][^:]*):",  # 1. Section Title:
            r"^([A-Z][A-Z\s]+):",  # SECTION TITLE:
            r"^(\d+\.\s*[A-Z][^:]*)$",  # 1. Section Title
        ]

        lines = content.split("\n")
        current_section = None
        current_content = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Check if this is a new section
            is_section_header = False
            section_title = None

            for pattern in section_patterns:
                match = re.match(pattern, line, re.IGNORECASE)
                if match:
                    is_section_header = True
                    section_title = match.group(1).strip()
                    break

            if is_section_header:
                # Save previous section
                if current_section and current_content:
                    sections.append(
                        {
                            "title": current_section,
                            "content": "\n".join(current_content).strip(),
                            "rules": self._extract_rules_from_content(current_content),
                        }
                    )

                # Start new section
                current_section = section_title
                current_content = []
            else:
                current_content.append(line)

        # Add last section
        if current_section and current_content:
            sections.append(
                {
                    "title": current_section,
                    "content": "\n".join(current_content).strip(),
                    "rules": self._extract_rules_from_content(current_content),
                }
            )

        return sections

    def _extract_rules_from_content(
        self, content_lines: List[str]
    ) -> List[Dict[str, str]]:
        """
        Extract individual rules from content lines.
        This is a basic rule extractor that can be enhanced.
        """
        rules = []
        current_rule = None

        for line in content_lines:
            line = line.strip()
            if not line:
                continue

            # Check for rule patterns
            rule_patterns = [
                r"^•\s*(.+)",  # • Rule content
                r"^-\s*(.+)",  # - Rule content
                r"^(\d+\.\d+\.?\d*)\s*(.+)",  # 1.1.1 Rule content
                r"^([A-Z][^:]*):\s*(.+)",  # Rule Title: content
            ]

            for pattern in rule_patterns:
                match = re.match(pattern, line)
                if match:
                    if len(match.groups()) == 1:
                        rule_content = match.group(1)
                        rule_title = self._extract_rule_title(rule_content)
                    else:
                        rule_title = match.group(1)
                        rule_content = match.group(2)

                    rules.append(
                        {
                            "title": rule_title,
                            "content": rule_content,
                            "examples": self._extract_examples(rule_content),
                        }
                    )
                    break

        return rules

    def _extract_rule_title(self, content: str) -> str:
        """Extract a title from rule content"""
        # Take first sentence or first 50 characters
        sentences = re.split(r"[.!?]", content)
        if sentences and sentences[0].strip():
            return sentences[0].strip()[:50]
        return content[:50]

    def _extract_examples(self, content: str) -> str:
        """Extract examples from rule content"""
        # Look for example patterns
        example_patterns = [
            r"Example[s]?:\s*(.+)",
            r"For example:\s*(.+)",
            r"Correct:\s*(.+)",
            r"Incorrect:\s*(.+)",
        ]

        examples = []
        for pattern in example_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            examples.extend(matches)

        return "; ".join(examples) if examples else ""

    def get_style_guide_data_for_frontend(
        self,
        client_id: int,
        source_language_id: int,
        target_language_id: int,
        use_latest: bool = True,
        style_guide_id: int = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Get style guide data formatted for frontend display.

        Parameters
        ----------
        client_id : int
            Client ID
        source_language_id : int
            Source language ID
        target_language_id : int
            Target language ID
        use_latest : bool
            Whether to use the latest version
        style_guide_id : int, optional
            Specific style guide ID to retrieve

        Returns
        -------
        Dict containing style guide data or None
        """
        try:
            source_language = Language.objects.get(id=source_language_id)
            target_language = Language.objects.get(id=target_language_id)

            if style_guide_id:
                style_guide = StyleGuideConfig.objects.get(id=style_guide_id)
            elif use_latest:
                style_guide = (
                    StyleGuideConfig.objects.filter(
                        client_id=client_id,
                        source_language=source_language,
                        target_language=target_language,
                    )
                    .order_by("-created_at")
                    .first()
                )
            else:
                return None

            if not style_guide:
                return None

            # Get entries
            entries = StyleGuideEntry.objects.filter(
                style_guide=style_guide, is_active=True
            ).order_by("-priority", "category", "rule_title")

            # Group by category
            categories = {}
            for entry in entries:
                if entry.category not in categories:
                    categories[entry.category] = []
                categories[entry.category].append(
                    {
                        "id": entry.id,
                        "title": entry.rule_title,
                        "content": entry.rule_content,
                        "examples": entry.examples,
                        "priority": entry.priority,
                    }
                )

            return {
                "id": style_guide.id,
                "name": style_guide.name,
                "source_language": source_language.code,
                "target_language": target_language.code,
                "created_at": style_guide.created_at,
                "categories": categories,
                "total_entries": len(entries),
                "raw_content": style_guide.content_backup,
            }

        except Exception as e:
            logger.error(f"Error getting style guide data for frontend: {str(e)}")
            return None

    def create_style_guide_content_for_ai_processing(
        self, job_id: int
    ) -> Optional[str]:
        """
        Create style guide content string for AI processing.

        Parameters
        ----------
        job_id : int
            Job ID to get style guide configuration for

        Returns
        -------
        Style guide content string or None
        """
        try:
            job = Job.objects.get(id=job_id)

            # Check if job has style guide configuration
            if not hasattr(job, "style_guide_config") or not job.style_guide_config:
                return None

            style_guide_config = job.style_guide_config

            if not style_guide_config.is_processing_enabled:
                return None

            # Get raw content from style guide
            if (
                style_guide_config.style_guide
                and style_guide_config.style_guide.content_backup
            ):
                return style_guide_config.style_guide.content_backup

            # Fallback to entries if no raw content
            entries = StyleGuideEntry.objects.filter(
                style_guide=style_guide_config.style_guide, is_active=True
            ).order_by("-priority", "category", "rule_title")

            if not entries:
                return None

            # Build content string from entries
            content_parts = []
            current_category = None

            for entry in entries:
                if entry.category != current_category:
                    current_category = entry.category
                    content_parts.append(f"\n{entry.category}:")

                content_parts.append(f"• {entry.rule_title}")
                content_parts.append(f"  {entry.rule_content}")

                if entry.examples:
                    content_parts.append(f"  Examples: {entry.examples}")

            return "\n".join(content_parts)

        except Exception as e:
            logger.error(
                f"Error creating style guide content for AI processing: {str(e)}"
            )
            return None
