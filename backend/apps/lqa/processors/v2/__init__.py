"""
V2 generic file parser — public API.

Usage:
    from apps.lqa.processors.v2 import (
        GenericFileParser,
        FileParseError, UnsupportedFormatError, ValidationError, CorruptFileError,
    )
"""

from .file_helpers import (
    CorruptFileError,
    FileParseError,
    UnsupportedFormatError,
    ValidationError,
    detect_format,
    validate_file,
)
from .generic_parser import GenericFileParser

__all__ = [
    "GenericFileParser",
    "FileParseError",
    "UnsupportedFormatError",
    "ValidationError",
    "CorruptFileError",
    "validate_file",
    "detect_format",
]
