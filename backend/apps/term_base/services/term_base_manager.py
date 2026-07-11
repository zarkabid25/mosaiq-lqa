"""
Term Base Manager
Handles storing, retrieving, and versioning term bases for specific language pairs
"""

import logging
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional
from django.db import transaction
from apps.term_base.models import TermBaseConfig, TermBaseEntry
from apps.documents.models import Document
from apps.jobs.models import Job
from apps.languages.models import Language
from .integrated_term_base_service import IntegratedTermBaseService

logger = logging.getLogger(__name__)


class TermBaseManager:
    """
    Manages term bases for specific language pairs with versioning support.
    Allows users to:
    1. Store term bases for language pairs
    2. Retrieve existing term bases
    3. Choose between stored or upload new
    4. Create DataFrames for AI processing
    5. Display data on frontend
    """

    def __init__(self):
        self.integrated_service = IntegratedTermBaseService()

    def get_available_term_bases(
        self, client_id: int, source_language_id: int, target_language_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get all available term bases for a client and language pair.
        Returns list of term bases with version info.
        """
        try:
            # Get language objects
            source_language = Language.objects.get(id=source_language_id)
            target_language = Language.objects.get(id=target_language_id)

            term_bases = TermBaseConfig.objects.filter(
                client_id=client_id,
                source_language=source_language,
                target_language=target_language,
            ).order_by("-created_at")

            available_bases = []
            for tb in term_bases:
                entry_count = TermBaseEntry.objects.filter(
                    term_base=tb, is_active=True
                ).count()

                available_bases.append(
                    {
                        "id": tb.id,
                        "name": tb.name,
                        "version": self._extract_version_from_name(tb.name),
                        "entry_count": entry_count,
                        "created_at": tb.created_at,
                        "created_by": tb.created_by.email if tb.created_by else None,
                        "is_saved": tb.is_saved,  # Include is_saved field
                    }
                )

            return available_bases

        except Exception as e:
            logger.error(f"Error getting available term bases: {str(e)}")
            return []

    def get_saved_term_bases_for_listing(
        self, client_id: int, source_language_id: int, target_language_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get term bases for listing API.
        Returns list of term bases with version info (saved and drafts).
        """
        try:
            # Get language objects
            source_language = Language.objects.get(id=source_language_id)
            target_language = Language.objects.get(id=target_language_id)

            term_bases = TermBaseConfig.objects.filter(
                client_id=client_id,
                source_language=source_language,
                target_language=target_language,
            ).order_by("-created_at")

            available_bases = []
            for tb in term_bases:
                entry_count = TermBaseEntry.objects.filter(
                    term_base=tb, is_active=True
                ).count()

                available_bases.append(
                    {
                        "id": tb.id,
                        "name": tb.name,
                        "version": self._extract_version_from_name(tb.name),
                        "entry_count": entry_count,
                        "created_at": tb.created_at,
                        "created_by": tb.created_by.email if tb.created_by else None,
                        "is_saved": tb.is_saved,
                        # File source information
                        "file_name": tb.file_name,
                        "file_path": tb.file_path,
                        # Column mapping information
                        "src_header": tb.src_header,
                        "trg_header": tb.trg_header,
                        # Processing status
                        "is_processed": tb.is_processed,
                        "processing_error": tb.processing_error,
                        "is_default": tb.is_default,
                        # Language IDs surfaced so callers can defensively
                        # validate language match (the listing endpoint
                        # uses these for an is_default override).
                        "source_language_id": tb.source_language_id,
                        "target_language_id": tb.target_language_id,
                    }
                )

            return available_bases

        except Exception as e:
            logger.error(f"Error getting saved term bases for listing: {str(e)}")
            return []

    def _extract_version_from_name(self, name: str) -> str:
        """Extract version from term base name (e.g., 'en_fr_v2' -> 'v2')"""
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
        """Generate versioned name for term base with client-specific versioning"""
        base_name = f"{source_language.code}_{target_language.code}"

        if custom_name:
            return f"{base_name}_{custom_name}"

        # Find next version number for this specific client and language pair
        existing_bases = TermBaseConfig.objects.filter(
            client_id=client_id,
            source_language=source_language,
            target_language=target_language,
            name__startswith=base_name,
        ).count()

        version_number = existing_bases + 1
        return f"{base_name}_v{version_number}"

    def store_term_base_from_file(
        self,
        file_path: str,
        client_id: int,
        source_language_id: int,
        target_language_id: int,
        custom_name: str = None,
        created_by_user=None,
    ) -> Dict[str, Any]:
        """
        Store a new term base from uploaded file.

        Parameters
        ----------
        file_path : str
            Path to the term base file
        client_id : int
            Client ID
        source_language_id : int
            Source language ID
        target_language_id : int
            Target language ID
        custom_name : str, optional
            Custom name for the term base
        created_by_user : User, optional
            User who created the term base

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
            if file_ext not in [".xlsx", ".xls", ".csv", ".tsv"]:
                return {
                    "success": False,
                    "error": f"Unsupported file type: {file_ext}. Supported: .xlsx, .xls, .csv, .tsv",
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
            term_base_name = self._generate_version_name(
                source_language, target_language, client_id, custom_name
            )

            # Parse file and create DataFrame
            df = self._parse_term_base_file(file_path)

            with transaction.atomic():
                # Create term base config
                term_base_config = TermBaseConfig.objects.create(
                    created_by=created_by_user,
                    client=client,
                    name=term_base_name,
                    source_language=source_language,
                    target_language=target_language,
                    dataframe_backup=df.to_dict("records") if df is not None else None,
                )

                # Create term base entries
                entries_created = self._create_term_base_entries(
                    term_base_config, df, source_language, target_language
                )

                return {
                    "success": True,
                    "message": f"Term base stored successfully",
                    "term_base_id": term_base_config.id,
                    "name": term_base_name,
                    "entries_stored": entries_created,
                }

        except Exception as e:
            logger.error(f"Error storing term base: {str(e)}")
            return {"success": False, "error": f"Failed to store term base: {str(e)}"}

    def _parse_term_base_file(self, file_path: str) -> Optional[pd.DataFrame]:
        """Parse term base file and return DataFrame"""
        try:
            file_ext = Path(file_path).suffix.lower()

            if file_ext in [".xlsx", ".xls"]:
                df = pd.read_excel(file_path)
            elif file_ext == ".csv":
                df = pd.read_csv(file_path)
            elif file_ext == ".tsv":
                df = pd.read_csv(file_path, sep="\t")
            else:
                return None

            return df

        except Exception as e:
            logger.error(f"Error parsing term base file: {str(e)}")
            return None

    def _create_term_base_entries(
        self,
        term_base_config: TermBaseConfig,
        df: pd.DataFrame,
        source_language: Language,
        target_language: Language,
    ) -> int:
        """Create term base entries from DataFrame"""
        entries_created = 0

        try:
            if df is None or df.empty:
                return 0

            # Assume first two columns are source and target terms
            source_col = df.columns[0] if len(df.columns) > 0 else "source"
            target_col = df.columns[1] if len(df.columns) > 1 else "target"

            for _, row in df.iterrows():
                try:
                    source_term = str(row[source_col]).strip()
                    target_term = str(row[target_col]).strip()

                    if (
                        source_term
                        and target_term
                        and source_term != "nan"
                        and target_term != "nan"
                    ):
                        TermBaseEntry.objects.create(
                            term_base=term_base_config,
                            source_term=source_term,
                            target_term=target_term,
                            source_language=source_language,
                            target_language=target_language,
                            frequency=1,
                            priority=1,
                        )
                        entries_created += 1

                except Exception as e:
                    logger.warning(f"Failed to create entry for row: {row} - {str(e)}")
                    continue

            return entries_created

        except Exception as e:
            logger.error(f"Error creating term base entries: {str(e)}")
            return entries_created

    def get_term_base_data_for_frontend(
        self,
        client_id: int,
        source_language_id: int,
        target_language_id: int,
        use_latest: bool = True,
        term_base_id: int = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Get term base data formatted for frontend display.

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
        term_base_id : int, optional
            Specific term base ID to retrieve

        Returns
        -------
        Dict containing term base data or None
        """
        try:
            source_language = Language.objects.get(id=source_language_id)
            target_language = Language.objects.get(id=target_language_id)

            if term_base_id:
                term_base = TermBaseConfig.objects.get(id=term_base_id)
            elif use_latest:
                term_base = (
                    TermBaseConfig.objects.filter(
                        client_id=client_id,
                        source_language=source_language,
                        target_language=target_language,
                    )
                    .order_by("-created_at")
                )
            else:
                return None

            if not term_base:
                return None

            # Get entries
            entries = TermBaseEntry.objects.filter(
                term_base=term_base, is_active=True
            ).order_by("-frequency", "-priority", "source_term")

            # Format entries for frontend
            formatted_entries = []
            for entry in entries:
                formatted_entries.append(
                    {
                        "id": entry.id,
                        "source_term": entry.source_term,
                        "target_term": entry.target_term,
                        "context": entry.context,
                        "frequency": entry.frequency,
                        "priority": entry.priority,
                    }
                )

            return {
                "id": term_base.id,
                "name": term_base.name,
                "source_language": source_language.code,
                "target_language": target_language.code,
                "created_at": term_base.created_at,
                "entries": formatted_entries,
                "total_entries": len(formatted_entries),
            }

        except Exception as e:
            logger.error(f"Error getting term base data for frontend: {str(e)}")
            return None

    def create_dataframe_for_ai_processing(self, job_id: int) -> Optional[pd.DataFrame]:
        """
        Create pandas DataFrame for AI/LQA processing.

        Parameters
        ----------
        job_id : int
            Job ID to get term base configuration for

        Returns
        -------
        Pandas DataFrame or None
        """
        try:
            job = Job.objects.get(id=job_id)

            # Check if job has term base configuration
            if not hasattr(job, "term_base_config") or not job.term_base_config:
                return None

            term_base_config = job.term_base_config

            if not term_base_config.is_processing_enabled:
                return None

            # Get term base entries
            entries = TermBaseEntry.objects.filter(
                term_base=term_base_config.term_base, is_active=True
            ).order_by("-frequency", "-priority", "source_term")

            if not entries:
                return None

            # Create DataFrame
            data = []
            for entry in entries:
                data.append(
                    {
                        "source_term": entry.source_term,
                        "target_term": entry.target_term,
                        "context": entry.context,
                        "frequency": entry.frequency,
                        "priority": entry.priority,
                    }
                )

            return pd.DataFrame(data)

        except Exception as e:
            logger.error(f"Error creating DataFrame for AI processing: {str(e)}")
            return None
