"""Filename parsing for Audible deliveries.

Audible source keys look like::

    audible-to-argos/<subfolder>/<book_title>_<ULID>_<src>_<trg>.xlf

The subfolder naming is **inconsistent** across real files (some carry the
source locale, some don't), so the *filename* is the source of truth. We parse
right-to-left: trailing tokens are trg, src, ULID; everything before is the
book title.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Crockford base32 (uppercase), excludes I, L, O, U → J,K,M,N,P..T,V..Z kept.
ULID_RE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")
# Locale tags: en-US, es-419, fr-FR, ...
LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}-[A-Za-z0-9]{2,4}$")
XLF_SUFFIX = ".xlf"


class FilenameParseError(ValueError):
    """Raised when a delivery filename doesn't match the expected shape."""

    def __init__(self, message: str, *, filename: str = ""):
        super().__init__(message)
        self.message = message
        self.filename = filename


@dataclass(frozen=True)
class ParsedName:
    book_title: str
    ulid: str
    src_lang: str
    trg_lang: str


def parse_filename(filename: str) -> ParsedName:
    """Parse ``<book_title>_<ULID>_<src>_<trg>.xlf``. Raises
    ``FilenameParseError`` on anything malformed — never guesses.
    """
    if not filename.lower().endswith(XLF_SUFFIX):
        raise FilenameParseError("Not an .xlf file.", filename=filename)

    stem = filename[: -len(XLF_SUFFIX)]
    tokens = stem.split("_")
    if len(tokens) < 4:
        raise FilenameParseError(
            "Expected <book_title>_<ULID>_<src>_<trg>.xlf.", filename=filename
        )

    trg, src, ulid = tokens[-1], tokens[-2], tokens[-3]
    book_title = "_".join(tokens[:-3])

    if not book_title:
        raise FilenameParseError("Empty book title.", filename=filename)
    if not ULID_RE.match(ulid):
        raise FilenameParseError(
            f"Bad or missing ULID segment: {ulid!r}.", filename=filename
        )
    if not LOCALE_RE.match(src) or not LOCALE_RE.match(trg):
        raise FilenameParseError(
            f"Bad locale segments: src={src!r} trg={trg!r}.", filename=filename
        )

    return ParsedName(
        book_title=book_title, ulid=ulid, src_lang=src, trg_lang=trg
    )
