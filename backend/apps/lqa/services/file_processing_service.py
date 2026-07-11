"""
File Processing Service
Handles file upload processing and header extraction
Follows the same patterns as MosAIQ-LQA/code/filetypes
"""

import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Any, List

import pandas as pd
from django.core.files.storage import default_storage

logger = logging.getLogger(__name__)


class FileProcessingService:
    """Service for processing uploaded files and extracting headers"""

    # Based on MosAIQ-LQA/code/filetypes/__init__.py mapping
    ALLOWED_EXTENSIONS = [
        ".mqxliff",
        ".mxliff",
        ".sdlxliff",
        ".xtmxliff",  # XTM International XLIFF
        ".xliff",  # Standard XLIFF format (1.2 and 2.0)
        ".xlf",  # Standard XLIFF format (short extension)
        ".xlsx",
        ".xls",
        ".csv",
        ".tsv",
    ]

    # File type mapping (following MosAIQ-LQA pattern)
    FILE_TYPE_MAP = {
        ".mqxliff": "mqxliff",
        ".mxliff": "mxliff",  # Note: maps to mxliff, not mqxliff
        ".sdlxliff": "sdlxliff",
        ".xtmxliff": "xtmxliff",  # XTM International XLIFF
        ".xliff": "xliff",  # Standard XLIFF format
        ".xlf": "xliff",  # Standard XLIFF format (short extension)
        ".xlsx": "xlsx",
        ".xls": "xlsx",  # Both .xlsx and .xls use same processing
        ".csv": "csv",
        ".tsv": "csv",  # TSV uses same processing as CSV
    }

    @classmethod
    def process_file(cls, file_upload) -> Dict[str, Any]:
        """Process uploaded file and extract headers"""
        try:
            file_path = default_storage.path(file_upload.file_source.name)
            file_type = Path(file_upload.file_name).suffix.lower()

            if file_type in [".xlsx", ".xls"]:
                return cls._process_excel_file(file_path, file_upload.file_name)
            elif file_type in [".csv", ".tsv"]:
                return cls._process_csv_file(file_path, file_type)
            elif file_type in [".mqxliff", ".mxliff", ".sdlxliff", ".xtmxliff", ".xliff", ".xlf"]:
                return cls._process_xliff_file(file_path, file_type)
            else:
                raise ValueError(f"Unsupported file type: {file_type}")

        except Exception as e:
            logger.error(f"Error processing file {file_upload.file_name}: {e}")
            raise

    @classmethod
    def _process_excel_file(
        cls, file_path: str, original_filename: str
    ) -> Dict[str, Any]:
        """Process Excel file and extract headers from all sheets (following xlsx.py pattern)"""
        try:
            # Read Excel file (following xlsx.py pattern)
            excel_file = pd.ExcelFile(file_path)
            sheets_data = {}

            # Process each sheet
            for sheet_name in excel_file.sheet_names:
                try:
                    # Read first few rows to get headers (like xlsx.py parse_file)
                    df = pd.read_excel(
                        file_path,
                        sheet_name=sheet_name,
                        nrows=10,  # Read more rows to better detect headers
                    )

                    # Get headers (column names)
                    headers = df.columns.tolist()

                    # Clean up headers (remove unnamed columns)
                    cleaned_headers = [
                        col for col in headers if not str(col).startswith("Unnamed:")
                    ]

                    sheets_data[sheet_name] = (
                        cleaned_headers if cleaned_headers else headers
                    )

                except Exception as e:
                    logger.warning(f"Error processing sheet {sheet_name}: {e}")
                    sheets_data[sheet_name] = []

            return {
                "sheets": sheets_data,
                "file_type": "excel",
                "format": "xlsx",
                "sheet_count": len(excel_file.sheet_names),
                "sheet_names": excel_file.sheet_names,
                "original_filename": original_filename,
            }

        except Exception as e:
            logger.error(f"Error processing Excel file {file_path}: {e}")
            raise

    @classmethod
    def _process_csv_file(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """Process CSV/TSV file and extract headers"""
        try:
            # Determine separator based on file type
            separator = "\t" if file_type == ".tsv" else ","

            # Read first few rows to get headers
            df = pd.read_csv(file_path, sep=separator, nrows=10)

            # Get headers
            headers = df.columns.tolist()

            # Clean up headers
            cleaned_headers = [
                col for col in headers if not str(col).startswith("Unnamed:")
            ]

            return {
                "sheets": {"main": cleaned_headers if cleaned_headers else headers},
                "file_type": "csv",
                "format": file_type[1:],  # 'csv' or 'tsv'
                "separator": separator,
                "sheet_count": 1,
                "sheet_names": ["main"],
            }

        except Exception as e:
            logger.error(f"Error processing CSV file {file_path}: {e}")
            raise

    @classmethod
    def _process_xliff_file(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """Process XLIFF file and extract headers (following mqxliff.py/sdlxliff.py patterns)"""
        try:
            # Parse XLIFF file
            tree = ET.parse(file_path)
            root = tree.getroot()

            # Define namespaces for different XLIFF formats (from existing code)
            namespaces = {
                "xliff": "urn:oasis:names:tc:xliff:document:2.0",
                "xliff12": "urn:oasis:names:tc:xliff:document:1.2",
                "mqxliff": "http://www.memoq.com/xliff",
                "sdlxliff": "http://www.sdl.com/xliff",
            }

            # Extract file information
            file_elements = (
                root.findall(".//xliff:file", namespaces)
                or root.findall(".//file")
                or root.findall(".//xliff12:file", namespaces)
            )

            # Extract source and target languages (check root first, then <file> element for XLIFF 1.2)
            source_lang = (
                root.get("srcLang")
                or root.get("source-language")
                or root.get("sourcelanguage")
            )
            target_lang = (
                root.get("trgLang")
                or root.get("target-language")
                or root.get("targetlanguage")
            )
            if not source_lang and file_elements:
                source_lang = file_elements[0].get("source-language") or file_elements[0].get("sourcelanguage")
            if not target_lang and file_elements:
                target_lang = file_elements[0].get("target-language") or file_elements[0].get("targetlanguage")

            file_names = []
            if file_elements:
                file_names = [
                    file_elem.get("name", "") or file_elem.get("original", "")
                    for file_elem in file_elements
                ]

            # Count translation units (following existing patterns)
            tu_elements = (
                root.findall(".//xliff:unit", namespaces)
                or root.findall(".//unit")
                or root.findall(".//trans-unit")
                or root.findall(".//xliff12:trans-unit", namespaces)
            )

            translation_units = len(tu_elements)

            # Extract standard XLIFF headers (based on XLIFF structure)
            headers = ["Segment ID", "Source", "Target"]

            # Add additional headers based on file type
            if file_type == ".mqxliff":
                headers.extend(["Context", "Notes", "Status", "Match %"])
            elif file_type == ".sdlxliff":
                headers.extend(["Context", "Comments", "Status", "Match %", "Origin"])
            elif file_type == ".mxliff":
                headers.extend(["Context", "Notes", "Status"])
            elif file_type == ".xtmxliff":
                headers.extend(["Group ID", "State", "State Qualifier", "Status", "Match %"])
            elif file_type in (".xliff", ".xlf"):
                headers.extend(["Status", "Match %"])  # Standard XLIFF headers

            # Get format-specific type
            xliff_format = file_type[1:]  # Remove the dot

            return {
                "sheets": {"translation": headers},
                "file_type": "xliff",
                "format": xliff_format,
                "xliff_type": xliff_format,
                "source_language": source_lang,
                "target_language": target_lang,
                "translation_units": translation_units,
                "file_names": file_names,
                "sheet_count": 1,
                "sheet_names": ["translation"],
            }

        except Exception as e:
            logger.error(f"Error processing XLIFF file {file_path}: {e}")
            raise

    @classmethod
    def validate_file_type(cls, file_name: str) -> bool:
        """Validate if file type is supported"""
        file_ext = Path(file_name).suffix.lower()
        return file_ext in cls.ALLOWED_EXTENSIONS

    @classmethod
    def get_supported_formats(cls) -> List[str]:
        """Get list of supported file formats"""
        return cls.ALLOWED_EXTENSIONS

    @classmethod
    def get_file_type_info(cls, file_name: str) -> Dict[str, str]:
        """Get file type information (following MosAIQ-LQA pattern)"""
        file_ext = Path(file_name).suffix.lower()
        return {
            "extension": file_ext,
            "type": cls.FILE_TYPE_MAP.get(file_ext, "unknown"),
            "supported": file_ext in cls.ALLOWED_EXTENSIONS,
        }

    @classmethod
    def extract_headers_only(cls, file_path: str, file_name: str) -> Dict[str, Any]:
        """Extract only headers from file (for API response)"""
        try:
            file_type = Path(file_name).suffix.lower()

            if file_type in [".xlsx", ".xls"]:
                return cls._extract_excel_headers(file_path)
            elif file_type in [".csv", ".tsv"]:
                return cls._extract_csv_headers(file_path, file_type)
            elif file_type in [".mqxliff", ".mxliff", ".sdlxliff", ".xtmxliff", ".xliff", ".xlf"]:
                return cls._extract_xliff_headers(file_path, file_type)
            else:
                raise ValueError(f"Unsupported file type: {file_type}")

        except Exception as e:
            logger.error(f"Error extracting headers from {file_name}: {e}")
            raise

    @classmethod
    def _extract_excel_headers(cls, file_path: str) -> Dict[str, Any]:
        """Extract headers from Excel file only"""
        try:
            from openpyxl import load_workbook

            excel_file = pd.ExcelFile(file_path)
            sheets_data = {}
            total_row = 0

            # Use openpyxl read_only to get row counts from sheet metadata (fast, no data read)
            wb = load_workbook(file_path, read_only=True, data_only=True)

            for sheet_name in excel_file.sheet_names:
                try:
                    # nrows=0 reads only the header row — no data rows loaded
                    df = pd.read_excel(file_path, sheet_name=sheet_name, nrows=0)
                    headers = df.columns.tolist()

                    # Clean up headers
                    cleaned_headers = [
                        col for col in headers if not str(col).startswith("Unnamed:")
                    ]

                    sheets_data[sheet_name] = (
                        cleaned_headers if cleaned_headers else headers
                    )

                    # Get row count from openpyxl sheet metadata (reads <dimension> tag, instant)
                    if sheet_name in wb.sheetnames:
                        ws = wb[sheet_name]
                        max_row = ws.max_row
                        total_row += max(0, (max_row or 1) - 1)  # subtract header row
                except Exception as e:
                    logger.warning(
                        f"Error extracting headers from sheet {sheet_name}: {e}"
                    )
                    sheets_data[sheet_name] = []

            wb.close()

            return {
                "total_row": total_row,
                "sheets": sheets_data,
                "file_type": "excel",
                "format": "xlsx",
                "sheet_count": len(excel_file.sheet_names),
                "sheet_names": excel_file.sheet_names,
            }

        except Exception as e:
            logger.error(f"Error extracting Excel headers: {e}")
            raise

    @classmethod
    def _extract_csv_headers(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """Extract headers from CSV/TSV file only"""
        try:
            separator = "\t" if file_type == ".tsv" else ","

            # nrows=0 reads only the header row — no data rows loaded
            df = pd.read_csv(file_path, sep=separator, nrows=0)
            headers = df.columns.tolist()

            # Clean up headers
            cleaned_headers = [
                col for col in headers if not str(col).startswith("Unnamed:")
            ]

            # Count rows by scanning bytes (avoids pandas overhead on 37k+ rows)
            with open(file_path, "rb") as f:
                total_row = sum(1 for _ in f) - 1  # subtract header line

            return {
                "sheets": {"main": cleaned_headers if cleaned_headers else headers},
                "file_type": "csv",
                "format": file_type[1:],
                "separator": separator,
                "sheet_count": 1,
                "sheet_names": ["main"],
                "total_row": max(0, total_row),
            }

        except Exception as e:
            logger.error(f"Error extracting CSV headers: {e}")
            raise

    @classmethod
    def _extract_xliff_headers(cls, file_path: str, file_type: str) -> Dict[str, Any]:
        """
        Extract headers from XLIFF file without loading the full DOM.

        Strategy:
        - Metadata (source/target language, original filename): read first 8 KB with regex —
          the <xliff> and <file> elements are always at the top of the document.
        - Segment count: chunked byte scan for '<trans-unit ' / '<unit ' —
          avoids building a DOM for 37k+ elements (~30x faster than ET.parse+findall).
        """
        try:
            CHUNK = 4 * 1024 * 1024  # 4 MB

            # --- 1. Extract metadata from file header (first 8 KB is always enough) ---
            with open(file_path, "rb") as f:
                header_bytes = f.read(8192)
            header_text = header_bytes.decode("utf-8", errors="replace")

            src_match = re.search(
                r'(?:srcLang|source-language|sourcelanguage)=["\']([^"\']+)["\']',
                header_text,
            )
            tgt_match = re.search(
                r'(?:trgLang|target-language|targetlanguage)=["\']([^"\']+)["\']',
                header_text,
            )
            orig_match = re.search(r'original=["\']([^"\']+)["\']', header_text)

            source_lang = src_match.group(1) if src_match else None
            target_lang = tgt_match.group(1) if tgt_match else None
            file_names = [orig_match.group(1)] if orig_match else []

            # --- 2. Count segments via chunked byte scan (no DOM, no Python objects per segment) ---
            def _count_tag(tag: bytes) -> int:
                total = 0
                leftover = b""
                overlap = len(tag) - 1
                with open(file_path, "rb") as f:
                    while True:
                        chunk = f.read(CHUNK)
                        if not chunk:
                            break
                        buf = leftover + chunk
                        total += buf.count(tag)
                        leftover = buf[-overlap:] if overlap else b""
                return total

            # XLIFF 1.x uses <trans-unit>, XLIFF 2.x uses <unit>
            translation_units = _count_tag(b"<trans-unit ") or _count_tag(b"<unit ")

            # --- 3. Build static headers (no parsing needed — fixed per format) ---
            headers = ["Segment ID", "Source", "Target"]
            if file_type == ".mqxliff":
                headers.extend(["Context", "Notes", "Status", "Match %"])
            elif file_type == ".sdlxliff":
                headers.extend(["Context", "Comments", "Status", "Match %", "Origin"])
            elif file_type == ".mxliff":
                headers.extend(["Context", "Notes", "Status"])
            elif file_type == ".xtmxliff":
                headers.extend(["Group ID", "State", "State Qualifier", "Status", "Match %"])
            elif file_type in (".xliff", ".xlf"):
                headers.extend(["Status", "Match %"])

            xliff_format = file_type[1:]

            return {
                "sheets": {"translation": headers},
                "file_type": "xliff",
                "format": xliff_format,
                "xliff_type": xliff_format,
                "source_language": source_lang,
                "target_language": target_lang,
                "translation_units": translation_units,
                "file_names": file_names,
                "sheet_count": 1,
                "sheet_names": ["translation"],
                "total_rows": translation_units,
            }

        except Exception as e:
            logger.error(f"Error extracting XLIFF headers: {e}")
            raise
