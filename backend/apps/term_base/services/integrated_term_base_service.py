"""
Integrated Term Base Service
Combines the existing MosAIQ-LQA parser with our database storage
"""

import logging
import pandas as pd
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from django.db import transaction
from apps.term_base.models import TermBaseConfig, TermBaseEntry
from apps.documents.models import Document
from apps.jobs.models import Job
from apps.languages.models import Language

logger = logging.getLogger(__name__)

# Import rapidfuzz for fuzzy matching
try:
    from rapidfuzz import process, fuzz
except ImportError:
    logger.warning("rapidfuzz not available, fuzzy matching will not work")
    process = None
    fuzz = None

# Word regex for term matching
_WORD_RE = re.compile(r"\w+")


class IntegratedTermBaseService:
    """
    Integrated term base service that:
    1. Uses the existing MosAIQ-LQA parser functions
    2. Stores term base data in our database
    3. Provides term base matching for LQA processing
    """

    def __init__(self):
        self.supported_extensions = [".xlsx", ".xls", ".csv"]

    def read_excel_tb_columns(
        self,
        file_path: str | Path,
        columns: List[str],
        *,
        sheet_name: str | int | None = 0,
        header: int | None = 0,
        **read_excel_kwargs,
    ) -> pd.DataFrame:
        """
        Load *just the columns you care about* from an Excel workbook.
        This is the exact same function from the MosAIQ-LQA code.
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(file_path)

        # Load the full sheet into a DataFrame
        df_full = pd.read_excel(
            file_path,
            sheet_name=sheet_name,
            header=header,
            **read_excel_kwargs,
        )

        # read_excel() returns either a DataFrame or a dict of DataFrames
        if isinstance(df_full, dict):
            # concatenate requested sheets vertically
            df_full = pd.concat(df_full.values(), ignore_index=True)

        # Verify requested columns exist
        missing = [col for col in columns if col not in df_full.columns]
        if missing:
            raise ValueError(
                f"The following columns are missing in '{file_path.name}': {missing}"
            )

        return df_full[columns].copy()

    def parse_csv_tb_columns(
        self,
        file_path: str | Path,
        columns: List[str],
        *,
        delimiter: str = ",",
        encoding: str = "utf-8",
        header: int | None = 0,
        **read_csv_kwargs,
    ) -> pd.DataFrame:
        """
        Load specific columns from a CSV file for term base parsing.
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(file_path)

        df_full = pd.read_csv(
            file_path,
            delimiter=delimiter,
            encoding=encoding,
            header=header,
            **read_csv_kwargs,
        )

        missing = [col for col in columns if col not in df_full.columns]
        if missing:
            raise ValueError(
                f"The following columns are missing in '{file_path.name}': {missing}"
            )

        return df_full[columns].copy()

    # Term base matching functions (from original MosAIQ-LQA code)
    def prep_tb_lookup(
        self, tb_df: pd.DataFrame, src_col: str, trg_col: str
    ) -> tuple[List[str], List[str], List[str]]:
        """
        Return three parallel lists:
        * src_terms_lower   – lower-cased for matching
        * src_terms_orig    – untouched original spelling / casing
        * trg_terms         – target-language equivalents
        """
        src_terms_orig = tb_df[src_col].astype(str).tolist()
        src_terms_lower = [t.lower() for t in src_terms_orig]
        trg_terms = tb_df[trg_col].astype(str).tolist()
        return src_terms_lower, src_terms_orig, trg_terms

    def _contains_longer_match(self, candidate: str, accepted: List[str]) -> bool:
        """
        Return True if *candidate* is a substring (case-insensitive) of any term
        already accepted. Used to remove 'sampler' after we kept
        'Agilent InfinityLab Sample ID Reader'.
        """
        cand_low = candidate.lower()
        return any(cand_low in acc.lower() for acc in accepted)

    def get_tb_matches(
        self,
        source_segment: str,
        src_terms_lower: List[str],
        src_terms_orig: List[str],
        trg_terms: List[str],
        *,
        threshold: int = 95,
        min_len_fuzzy: int = 4,
    ) -> List[Dict[str, str | int]]:
        """
        Two-stage exact+fuzzy matcher that:
        * returns the original-casing TB term (`'src'` field)
        * drops shorter terms fully covered by longer **exact** matches
        """
        if not source_segment or not process or not fuzz:
            return []

        src_low_seg = source_segment.lower()
        words_in_seg = set(_WORD_RE.findall(src_low_seg))

        exact_hits: List[Dict[str, str | int]] = []
        exact_src_terms: List[str] = []  # track originals for overlap test
        fuzzy_src: List[str] = []
        fuzzy_orig: List[str] = []
        fuzzy_trg: List[str] = []

        # ── Stage 1 : exact whole-word search ───────────────────────────────────
        for s_low, s_orig, t_term in zip(src_terms_lower, src_terms_orig, trg_terms):
            if " " in s_orig:
                # multi-word → fuzzy stage
                fuzzy_src.append(s_low)
                fuzzy_orig.append(s_orig)
                fuzzy_trg.append(t_term)
                continue

            if s_low in words_in_seg:
                # only keep if not swallowed by a longer exact match
                if not self._contains_longer_match(s_orig, exact_src_terms):
                    exact_hits.append({"src": s_orig, "trg": t_term, "score": 100})
                    exact_src_terms.append(s_orig)
            elif len(s_orig) >= min_len_fuzzy:
                fuzzy_src.append(s_low)
                fuzzy_orig.append(s_orig)
                fuzzy_trg.append(t_term)

        # ── Stage 2 : fuzzy partial-ratio ───────────────────────────────────────
        fuzzy_hits: List[Dict[str, str | int]] = []
        if fuzzy_src:
            matches = process.extract(
                src_low_seg,
                fuzzy_src,
                scorer=fuzz.partial_ratio,
                score_cutoff=threshold,
            )
            for _match_low, score, idx in matches:
                s_orig = fuzzy_orig[idx]
                # drop if the fuzzy hit is inside a longer exact hit
                if self._contains_longer_match(s_orig, exact_src_terms):
                    continue
                fuzzy_hits.append(
                    {"src": s_orig, "trg": fuzzy_trg[idx], "score": score}
                )

        return exact_hits + fuzzy_hits

    def add_tb_matches(
        self,
        df: pd.DataFrame,
        tb_df: pd.DataFrame,
        src_col_tb: str,
        trg_col_tb: str,
        *,
        source_seg_col: str = "Source",
        threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> pd.DataFrame:
        """
        Copy *df* and append the column ``'TB Matches'``. Uses the revised matcher
        that respects original casing and removes nested shorter terms.
        This is the exact same function from the MosAIQ-LQA code.
        """
        src_low, src_orig, trg_terms = self.prep_tb_lookup(
            tb_df, src_col_tb, trg_col_tb
        )

        out = df.copy()
        out["TB Matches"] = out[source_seg_col].apply(
            lambda seg: self.get_tb_matches(
                seg,
                src_low,
                src_orig,
                trg_terms,
                threshold=threshold,
                min_len_fuzzy=min_len_fuzzy,
            )
        )
        return out

    def format_tb_matches(self, matches) -> str:
        """
        Turn the list-of-dicts returned by *get_tb_matches* into a readable string.
        • When *matches* is NaN / None / [] ➜ return "No TB matches found".
        """
        # --- guard against NaN or wrong type -----------------------------
        if not isinstance(matches, (list, tuple)) or len(matches) == 0:
            return "No TB matches found"

        # --- pretty-print -------------------------------------------------
        lines = ["TB matches:"]
        for m in matches:
            lines.append(f"  • Source term: {m['src']}")
            lines.append(f"    Target term: {m['trg']}\n")
        return "\n".join(lines)

    def process_term_base_file(
        self,
        file_path: str,
        job_id: int,
        source_language_code: str,
        target_language_code: str,
        term_base_name: str,
        src_header: str = "Source",
        trg_header: str = "Target",
        description: str = "",
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Process a term base file using the existing parser and store in database.

        This function:
        1. Uses the existing read_excel_tb_columns parser
        2. Stores term base entries in our database
        3. Returns the DataFrame for immediate use in LQA processing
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

            # Parse the term base file using existing parser
            logger.info(f"Parsing term base file: {file_path}")

            if file_ext in [".xlsx", ".xls"]:
                tb_df = self.read_excel_tb_columns(
                    file_path,
                    [src_header, trg_header],
                    sheet_name=kwargs.get("sheet_name", 0),
                    header=kwargs.get("header", 0),
                )
            elif file_ext == ".csv":
                tb_df = self.parse_csv_tb_columns(
                    file_path,
                    [src_header, trg_header],
                    delimiter=kwargs.get("delimiter", ","),
                    encoding=kwargs.get("encoding", "utf-8"),
                )
            else:
                return {"success": False, "error": f"Unsupported file type: {file_ext}"}

            logger.info(f"Parsed {len(tb_df)} term base entries from {file_path}")

            # Create document record for the term base file
            document = self._create_document_record(file_path, term_base_name)

            # Create term base config
            term_base_config = self._create_term_base_config(
                document=document,
                job=job,
                source_language=source_language,
                target_language=target_language,
                name=term_base_name,
                description=description,
                src_header=src_header,
                trg_header=trg_header,
                **kwargs,
            )

            # Store term base entries in database
            stored_count = self._store_term_base_entries(
                tb_df, term_base_config, src_header, trg_header
            )

            return {
                "success": True,
                "term_base_id": term_base_config.id,
                "document_id": document.id,
                "entries_parsed": len(tb_df),
                "entries_stored": stored_count,
                "term_base_dataframe": tb_df,  # Return DataFrame for immediate use
                "message": f"Successfully processed term base with {stored_count} entries",
            }

        except Exception as e:
            logger.error(f"Error processing term base file: {str(e)}")
            return {"success": False, "error": str(e)}

    def _create_document_record(self, file_path: str, name: str) -> Document:
        """Create a document record for the uploaded file"""
        with open(file_path, "rb") as f:
            from django.core.files import File

            document = Document(
                name=name, content_type=self._get_content_type(file_path)
            )
            document.file.save(Path(file_path).name, File(f), save=True)
        return document

    def _get_content_type(self, file_path: str) -> str:
        """Get MIME content type for file"""
        ext = Path(file_path).suffix.lower()
        content_types = {
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".xls": "application/vnd.ms-excel",
            ".csv": "text/csv",
        }
        return content_types.get(ext, "application/octet-stream")

    def _create_term_base_config(
        self,
        document: Document,
        job: Job,
        source_language: Language,
        target_language: Language,
        name: str,
        description: str = "",
        src_header: str = "Source",
        trg_header: str = "Target",
        **kwargs,
    ) -> TermBaseConfig:
        """Create term base configuration"""
        return TermBaseConfig.objects.create(
            file=document,
            name=name,
            description=description,
            project=job.project,
            source_language=source_language.code,
            target_language=target_language.code,
            cutoff=kwargs.get("cutoff", 1),
            fuzzy_length=kwargs.get("fuzzy_length", 3),
            src_header=src_header,
            trg_header=trg_header,
            created_by=job.user,
        )

    @transaction.atomic
    def _store_term_base_entries(
        self,
        tb_df: pd.DataFrame,
        term_base_config: TermBaseConfig,
        src_header: str,
        trg_header: str,
    ) -> int:
        """Store term base entries in database"""
        stored_count = 0

        for index, row in tb_df.iterrows():
            if pd.notna(row[src_header]) and pd.notna(row[trg_header]):
                # Check if entry already exists
                existing_entry = TermBaseEntry.objects.filter(
                    term_base=term_base_config,
                    source_term=str(row[src_header]).strip(),
                    source_language=term_base_config.source_language,
                    target_language=term_base_config.target_language,
                ).first()

                if existing_entry:
                    # Update frequency if entry exists
                    existing_entry.frequency += 1
                    existing_entry.save()
                else:
                    # Create new entry
                    TermBaseEntry.objects.create(
                        term_base=term_base_config,
                        source_term=str(row[src_header]).strip(),
                        target_term=str(row[trg_header]).strip(),
                        source_language=term_base_config.source_language,
                        target_language=term_base_config.target_language,
                        segment_id=str(index + 1),
                        frequency=1,
                        priority=1,
                        context="",
                    )
                    stored_count += 1

        return stored_count

    def get_term_base_dataframe_for_job(
        self, job_id: int, source_language_code: str, target_language_code: str
    ) -> Optional[pd.DataFrame]:
        """
        Get term base data as DataFrame for a specific job and language pair.
        This returns the DataFrame in the same format as the original parser.
        """
        try:
            # Get term bases for the job
            term_bases = TermBaseConfig.objects.filter(
                project__jobs__id=job_id,
                source_language=source_language_code,
                target_language=target_language_code,
            )

            if not term_bases.exists():
                logger.info(
                    f"No term bases found for job {job_id} and languages {source_language_code}-{target_language_code}"
                )
                return None

            # Get all entries from all term bases
            all_entries = []
            for term_base in term_bases:
                entries = TermBaseEntry.objects.filter(
                    term_base=term_base, is_active=True
                ).values("source_term", "target_term")

                for entry in entries:
                    all_entries.append(
                        {
                            term_base.src_header or "Source": entry["source_term"],
                            term_base.trg_header or "Target": entry["target_term"],
                        }
                    )

            if not all_entries:
                return None

            # Create DataFrame
            df = pd.DataFrame(all_entries)
            logger.info(f"Retrieved {len(df)} term base entries for job {job_id}")

            return df

        except Exception as e:
            logger.error(f"Error getting term base DataFrame: {str(e)}")
            return None

    def get_term_base_entries_for_job(
        self, job_id: int, source_language_code: str, target_language_code: str
    ) -> Dict[str, Any]:
        """
        Get term base entries for a specific job and language pair.
        Returns both database entries and DataFrame format.
        """
        try:
            # Get term bases for the job
            term_bases = TermBaseConfig.objects.filter(
                project__jobs__id=job_id,
                source_language=source_language_code,
                target_language=target_language_code,
            )

            all_entries = []
            for term_base in term_bases:
                entries = TermBaseEntry.objects.filter(
                    term_base=term_base, is_active=True
                ).values(
                    "source_term", "target_term", "context", "frequency", "priority"
                )

                all_entries.extend(list(entries))

            # Also get DataFrame format
            df = self.get_term_base_dataframe_for_job(
                job_id, source_language_code, target_language_code
            )

            return {
                "success": True,
                "entries": all_entries,
                "total_entries": len(all_entries),
                "term_bases_count": term_bases.count(),
                "dataframe": df,
            }

        except Exception as e:
            logger.error(f"Error getting term base entries: {str(e)}")
            return {"success": False, "error": str(e)}
