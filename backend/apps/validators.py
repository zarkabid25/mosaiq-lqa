# validators.py

import logging
import os

from django.core.exceptions import ValidationError

log = logging.getLogger(__name__)

try:
    import filetype

    _FILETYPE_AVAILABLE = True
except Exception as exc:
    log.warning("filetype unavailable, MIME validation will be skipped: %s", exc)
    filetype = None
    _FILETYPE_AVAILABLE = False

ALLOWED_EXTENSIONS = [
    ".mqxliff",
    ".mxliff",
    ".sdlxliff",
    ".xliff",  # Standard XLIFF format (1.2 and 2.0)
    ".xlsx",
    ".csv",
    ".tsv",
    ".txt",
    ".zip",
]

ALLOWED_MIME_TYPES = [
    "text/plain",
    "text/csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # xlsx
    "application/zip",  # filetype detects xlsx as zip (xlsx IS zip)
    "text/tab-separated-values",
    "application/xml",
    "text/xml",
    "application/octet-stream",  # fallback for custom extensions like .mxliff
]


TERM_BASE_ALLOWED_EXTENSIONS = [".xlsx"]

TERM_BASE_ALLOWED_MIME_TYPES = [
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # xlsx
    "application/zip",  # filetype reports xlsx as zip (xlsx IS zip)
]


def _detect_mime(value):
    """Pure-Python MIME detection via filetype. Returns None if undetectable.

    filetype only detects formats with distinct magic bytes. Plain-text files
    (CSV, TSV, plain XML without BOM) will return None and the caller should
    skip the MIME check for those — the extension check is the only guard.
    """
    if not _FILETYPE_AVAILABLE:
        return None
    try:
        sample = value.read(2048)
        value.seek(0)
        kind = filetype.guess(sample)
        return kind.mime if kind else None
    except Exception as exc:
        log.warning("MIME detection failed for %s: %s", value.name, exc)
        return None


def validate_file_extension_and_type(value):
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    mime_type = _detect_mime(value)
    if mime_type is None:
        # filetype couldn't sniff a magic signature (plain-text file or
        # filetype missing). Extension check already passed; accept.
        return

    if mime_type not in ALLOWED_MIME_TYPES:
        raise ValidationError(
            f"Unsupported file type '{mime_type}' for extension '{ext}'."
        )


def term_base_file_extension(value):
    """
    Validates that the file has a valid extension for term base files.
    """
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in TERM_BASE_ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(TERM_BASE_ALLOWED_EXTENSIONS)}"
        )


def term_base_file_type(value):
    """
    Validates that the file has a valid MIME type for term base files.
    """
    mime_type = _detect_mime(value)
    if mime_type is None:
        return

    if mime_type not in TERM_BASE_ALLOWED_MIME_TYPES:
        raise ValidationError(
            f"Unsupported file type '{mime_type}'. "
            f"Allowed: {', '.join(TERM_BASE_ALLOWED_MIME_TYPES)}"
        )
