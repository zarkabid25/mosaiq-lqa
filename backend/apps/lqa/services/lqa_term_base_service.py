"""
LQA Term Base Service
Handles term base matching in the LQA process for both new uploads and existing selections
"""

import logging
import pandas as pd
from typing import Dict, Any, Optional, Tuple
from django.db import transaction
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

from apps.term_base.services.term_base_manager import TermBaseManager
from apps.term_base.models import TermBaseConfig
from apps.documents.models import Document
from apps.jobs.models import Job
from apps.languages.models import Language

logger = logging.getLogger(__name__)


class LQATermBaseService:
    """
    Service for handling term base matching in LQA process.
    Supports both new term base uploads and existing term base selection.
    """

    def __init__(self):
        self.term_base_manager = TermBaseManager()

    def process_lqa_with_term_base(
        self,
        job_id: int,
        translation_file,
        term_base_file=None,
        existing_term_base_id: int = None,
        source_language_code: str = None,
        target_language_code: str = None,
        src_header: str = None,
        trg_header: str = None,
        custom_name: str = None,
        match_threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> Dict[str, Any]:
        """
        Main method to process LQA with term base matching.
        Handles both new term base upload and existing term base selection.

        Args:
            job_id: Job ID for the LQA process
            translation_file: Uploaded translation file
            term_base_file: Optional new term base file upload
            existing_term_base_id: Optional existing term base ID to use
            source_language_code: Source language code (required for new upload)
            target_language_code: Target language code (required for new upload)
            src_header: Source column header (required for new upload)
            trg_header: Target column header (required for new upload)
            custom_name: Optional custom name for term base versioning
            match_threshold: Matching threshold for TB matching
            min_len_fuzzy: Minimum length for fuzzy matching

        Returns:
            Dict with processing results and TB matches
        """
        try:
            # Get job
            job = Job.objects.get(id=job_id, is_deleted=False)

            # Step 1: Prepare term base DataFrame
            term_base_df, term_base_info = self._prepare_term_base_data(
                job=job,
                term_base_file=term_base_file,
                existing_term_base_id=existing_term_base_id,
                source_language_code=source_language_code or job.source_language,
                target_language_code=target_language_code or job.target_language,
                src_header=src_header,
                trg_header=trg_header,
                custom_name=custom_name,
                match_threshold=match_threshold,
                min_len_fuzzy=min_len_fuzzy,
            )

            if term_base_df is None:
                return {"success": False, "error": "Failed to prepare term base data"}

            # Step 2: Parse translation file
            translation_segments = self._parse_translation_file(translation_file)

            if translation_segments is None:
                return {"success": False, "error": "Failed to parse translation file"}

            # Step 3: Apply term base matching
            tb_matches_result = self._apply_term_base_matching(
                translation_segments=translation_segments,
                term_base_df=term_base_df,
                term_base_info=term_base_info,
                match_threshold=match_threshold,
                min_len_fuzzy=min_len_fuzzy,
            )

            return {
                "success": True,
                "job_id": job_id,
                "term_base_info": term_base_info,
                "translation_segments_count": len(translation_segments),
                "tb_matches_result": tb_matches_result,
                "message": f'Successfully processed LQA with term base matching. Found {tb_matches_result["total_matches"]} term base matches across {tb_matches_result["segments_with_matches"]} segments.',
            }

        except Exception as e:
            logger.error(f"Error in LQA term base processing: {str(e)}")
            return {"success": False, "error": f"LQA processing failed: {str(e)}"}

    def _prepare_term_base_data(
        self,
        job: Job,
        term_base_file=None,
        existing_term_base_id: int = None,
        source_language_code: str = None,
        target_language_code: str = None,
        src_header: str = None,
        trg_header: str = None,
        custom_name: str = None,
        match_threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> Tuple[Optional[pd.DataFrame], Dict[str, Any]]:
        """
        Prepare term base DataFrame for either new upload or existing selection.
        Returns DataFrame and metadata about the term base used.
        """
        try:
            if existing_term_base_id:
                # Case 1: Use existing term base
                logger.info(f"Using existing term base ID: {existing_term_base_id}")
                return self._get_existing_term_base_data(existing_term_base_id)

            elif term_base_file:
                # Case 2: Upload new term base
                logger.info("Processing new term base upload")
                return self._process_new_term_base_upload(
                    job=job,
                    term_base_file=term_base_file,
                    source_language_code=source_language_code,
                    target_language_code=target_language_code,
                    src_header=src_header,
                    trg_header=trg_header,
                    custom_name=custom_name,
                    match_threshold=match_threshold,
                    min_len_fuzzy=min_len_fuzzy,
                )

            else:
                # Case 3: Use latest term base for job's language pair
                logger.info(
                    f"Using latest term base for language pair: {job.source_language}-{job.target_language}"
                )
                return self._get_latest_term_base_data(
                    job.source_language, job.target_language
                )

        except Exception as e:
            logger.error(f"Error preparing term base data: {str(e)}")
            return None, {}

    def _get_existing_term_base_data(
        self, term_base_id: int
    ) -> Tuple[Optional[pd.DataFrame], Dict[str, Any]]:
        """Get DataFrame from existing term base by ID."""
        try:
            term_base = TermBaseConfig.objects.get(id=term_base_id)

            # Get DataFrame from backup
            df = self.term_base_manager.get_term_base_dataframe(
                term_base_id=term_base_id, use_backup=True
            )

            if df is None:
                logger.error(
                    f"Failed to get DataFrame for term base ID: {term_base_id}"
                )
                return None, {}

            term_base_info = {
                "term_base_id": term_base.id,
                "name": term_base.name,
                "source_language": term_base.source_language,
                "target_language": term_base.target_language,
                "src_header": term_base.src_header,
                "trg_header": term_base.trg_header,
                "type": "existing",
                "entries_count": len(df),
            }

            logger.info(
                f"Retrieved existing term base: {term_base.name} with {len(df)} entries"
            )
            return df, term_base_info

        except TermBaseConfig.DoesNotExist:
            logger.error(f"Term base with ID {term_base_id} not found")
            return None, {}

    def _process_new_term_base_upload(
        self,
        job: Job,
        term_base_file,
        source_language_code: str,
        target_language_code: str,
        src_header: str,
        trg_header: str,
        custom_name: str = None,
        match_threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> Tuple[Optional[pd.DataFrame], Dict[str, Any]]:
        """Process new term base file upload and store in database."""
        try:
            # Validate required parameters
            if not all(
                [source_language_code, target_language_code, src_header, trg_header]
            ):
                logger.error("Missing required parameters for new term base upload")
                return None, {}

            # Save file temporarily
            file_path = default_storage.save(
                f"term_bases/{term_base_file.name}", ContentFile(term_base_file.read())
            )
            full_path = default_storage.path(file_path)

            # Store term base using manager
            result = self.term_base_manager.store_term_base_from_file(
                file_path=full_path,
                source_language_code=source_language_code,
                target_language_code=target_language_code,
                src_header=src_header,
                trg_header=trg_header,
                custom_name=custom_name,
                description=f"Term base uploaded during LQA process for job {job.id}",
                created_by_user=job.created_by,
                match_threshold=match_threshold,
                min_len_fuzzy=min_len_fuzzy,
            )

            # Clean up temporary file
            default_storage.delete(file_path)

            if not result["success"]:
                logger.error(f"Failed to store term base: {result['error']}")
                return None, {}

            # Get the stored DataFrame
            df = self.term_base_manager.get_term_base_dataframe(
                term_base_id=result["term_base_id"], use_backup=True
            )

            term_base_info = {
                "term_base_id": result["term_base_id"],
                "name": result["name"],
                "source_language": source_language_code,
                "target_language": target_language_code,
                "src_header": src_header,
                "trg_header": trg_header,
                "type": "new_upload",
                "entries_count": result["entries_stored"],
            }

            logger.info(
                f"Successfully uploaded and stored term base: {result['name']} with {result['entries_stored']} entries"
            )
            return df, term_base_info

        except Exception as e:
            logger.error(f"Error processing new term base upload: {str(e)}")
            return None, {}

    def _get_latest_term_base_data(
        self, source_language: str, target_language: str
    ) -> Tuple[Optional[pd.DataFrame], Dict[str, Any]]:
        """Get latest term base DataFrame for language pair."""
        try:
            # Get latest term base for language pair
            term_base = (
                TermBaseConfig.objects.filter(
                    source_language=source_language, target_language=target_language
                )
                .order_by("-created_at")
                .first()
            )

            if not term_base:
                logger.warning(
                    f"No term base found for language pair: {source_language}-{target_language}"
                )
                return None, {}

            # Get DataFrame
            df = self.term_base_manager.get_term_base_dataframe(
                source_language_code=source_language,
                target_language_code=target_language,
                use_latest=True,
            )

            if df is None:
                logger.error(f"Failed to get DataFrame for latest term base")
                return None, {}

            term_base_info = {
                "term_base_id": term_base.id,
                "name": term_base.name,
                "source_language": source_language,
                "target_language": target_language,
                "src_header": term_base.src_header,
                "trg_header": term_base.trg_header,
                "type": "latest",
                "entries_count": len(df),
            }

            logger.info(
                f"Using latest term base: {term_base.name} with {len(df)} entries"
            )
            return df, term_base_info

        except Exception as e:
            logger.error(f"Error getting latest term base data: {str(e)}")
            return None, {}

    def _parse_translation_file(self, translation_file) -> Optional[pd.DataFrame]:
        """Parse translation file and extract segments."""
        try:
            # Get file extension to determine parsing method
            file_name = translation_file.name.lower()

            if file_name.endswith((".xlsx", ".xls")):
                # Parse Excel file
                return self._parse_excel_translation_file(translation_file)
            elif file_name.endswith(".csv"):
                # Parse CSV file
                return self._parse_csv_translation_file(translation_file)
            else:
                # Parse as text file (default)
                return self._parse_text_translation_file(translation_file)

        except Exception as e:
            logger.error(f"Error parsing translation file: {str(e)}")
            return None

    def _parse_excel_translation_file(self, translation_file) -> Optional[pd.DataFrame]:
        """Parse Excel translation file."""
        try:
            # Read Excel file
            df = pd.read_excel(translation_file, sheet_name=0)

            # Look for common column names for source text
            source_columns = [
                "Source",
                "source",
                "Text",
                "text",
                "Segment",
                "segment",
                "Original",
                "original",
            ]
            source_col = None

            for col in source_columns:
                if col in df.columns:
                    source_col = col
                    break

            if source_col is None:
                # Use first column if no standard name found
                source_col = df.columns[0]
                logger.warning(f"No standard source column found, using: {source_col}")

            # Create DataFrame with source segments
            result_df = pd.DataFrame({"Source": df[source_col].dropna().astype(str)})

            logger.info(f"Parsed Excel translation file with {len(result_df)} segments")
            return result_df

        except Exception as e:
            logger.error(f"Error parsing Excel translation file: {str(e)}")
            return None

    def _parse_csv_translation_file(self, translation_file) -> Optional[pd.DataFrame]:
        """Parse CSV translation file."""
        try:
            # Read CSV file
            df = pd.read_csv(translation_file, encoding="utf-8")

            # Look for common column names for source text
            source_columns = [
                "Source",
                "source",
                "Text",
                "text",
                "Segment",
                "segment",
                "Original",
                "original",
            ]
            source_col = None

            for col in source_columns:
                if col in df.columns:
                    source_col = col
                    break

            if source_col is None:
                # Use first column if no standard name found
                source_col = df.columns[0]
                logger.warning(f"No standard source column found, using: {source_col}")

            # Create DataFrame with source segments
            result_df = pd.DataFrame({"Source": df[source_col].dropna().astype(str)})

            logger.info(f"Parsed CSV translation file with {len(result_df)} segments")
            return result_df

        except Exception as e:
            logger.error(f"Error parsing CSV translation file: {str(e)}")
            return None

    def _parse_text_translation_file(self, translation_file) -> Optional[pd.DataFrame]:
        """Parse text translation file (one segment per line)."""
        try:
            # Read file content
            content = translation_file.read().decode("utf-8")
            segments = [line.strip() for line in content.split("\n") if line.strip()]

            # Create DataFrame
            df = pd.DataFrame({"Source": segments})

            logger.info(f"Parsed text translation file with {len(segments)} segments")
            return df

        except Exception as e:
            logger.error(f"Error parsing text translation file: {str(e)}")
            return None

    def _apply_term_base_matching(
        self,
        translation_segments: pd.DataFrame,
        term_base_df: pd.DataFrame,
        term_base_info: Dict[str, Any],
        match_threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> Dict[str, Any]:
        """Apply term base matching to translation segments."""
        try:
            # Apply TB matching using the integrated service
            result_df = self.term_base_manager.apply_term_base_matching(
                segments_df=translation_segments,
                term_base_id=term_base_info["term_base_id"],
                source_seg_col="Source",
                threshold=match_threshold,
                min_len_fuzzy=min_len_fuzzy,
            )

            # Analyze results
            total_matches = 0
            segments_with_matches = 0
            detailed_results = []

            for i, row in result_df.iterrows():
                matches = row["TB Matches"]
                segment_result = {
                    "segment_id": i + 1,
                    "source_text": row["Source"],
                    "matches_count": len(matches),
                    "matches": [],
                }

                if matches:
                    segments_with_matches += 1
                    total_matches += len(matches)

                    for match in matches:
                        segment_result["matches"].append(
                            {
                                "source_term": match["src"],
                                "target_term": match["trg"],
                                "score": match["score"],
                            }
                        )

                detailed_results.append(segment_result)

            return {
                "total_matches": total_matches,
                "segments_with_matches": segments_with_matches,
                "total_segments": len(translation_segments),
                "match_rate": (
                    segments_with_matches / len(translation_segments)
                    if len(translation_segments) > 0
                    else 0
                ),
                "detailed_results": detailed_results,
            }

        except Exception as e:
            logger.error(f"Error applying term base matching: {str(e)}")
            return {
                "total_matches": 0,
                "segments_with_matches": 0,
                "total_segments": len(translation_segments),
                "match_rate": 0,
                "detailed_results": [],
            }
