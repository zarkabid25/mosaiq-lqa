"""
All shared helpers for the v2 file parser — exceptions, validator, and
parse-time utilities live together in this single module.

Public surface (what generic_parser.py and external callers use):

    Exceptions:
        FileParseError, UnsupportedFormatError, ValidationError, CorruptFileError

    Validator:
        validate_file(path)       — raises on corruption / invalid format
        detect_format(path)       — extension -> canonical format key
        sniff_encoding(path)      — chardet-based autodetect (CSV/TSV)

    Parse helpers (DRY — replace code copy-pasted across v1 processors):
        build_tag_entry(...)      — uniform tag-map dict
        strip_tags(text)          — remove XML tags
        has_meaningful_text(text) — non-empty after tag-strip
        parse_match_quality(raw)  — '85%' -> 85
        load_xml(path)            — raises CorruptFileError, never silently returns empty
        get_inner_xml_with_ns(el) — serialize inner XML, clean namespaces
        detect_xliff_version(el)  — '1.2' or '2.0'
        best_alt_trans_target(...)— shared fallback lookup
        parse_locked_flag(...)    — uniform 'yes'/'no' extraction
        simplify_numeric_tags(s)  — '<b>x</b>' -> '<1>x</1>' + tag map
        reconstruct_from_tag_map(simplified, map)
        resolve_column(cols, req) — case-insensitive col lookup (CSV/XLSX)
        generate_sequential_ids(n)— ['1'..'n']
        ensure_canonical_columns(df) — fill missing columns with defaults
"""

from __future__ import annotations

import html
import logging
import re
import zipfile
from pathlib import Path
from typing import Any, Iterable, List, Optional, Tuple

import pandas as pd
from lxml import etree as ET
from lxml.etree import _Element

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Exceptions                                                                   #
# --------------------------------------------------------------------------- #


class FileParseError(Exception):
    """Base exception for any failure during v2 file ingestion."""

    error_code = "PARSE_ERROR"
    http_status = 500

    def __init__(self, message: str = "", *, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict:
        return {
            "error_code": self.error_code,
            "message": self.message,
            "details": self.details,
        }


class UnsupportedFormatError(FileParseError):
    error_code = "UNSUPPORTED_FORMAT"
    http_status = 415


class ValidationError(FileParseError):
    """Client-fixable: missing column, wrong extension, size over limit."""

    error_code = "VALIDATION_FAILED"
    http_status = 400


class CorruptFileError(FileParseError):
    """File opened but content is malformed: bad XML, truncated ZIP, magic mismatch."""

    error_code = "CORRUPT_FILE"
    http_status = 422


# --------------------------------------------------------------------------- #
# Optional deps — MIME detection + encoding sniffing                           #
# --------------------------------------------------------------------------- #


try:
    import filetype

    _FILETYPE_AVAILABLE = True
except Exception as exc:
    logger.warning("filetype unavailable, MIME check skipped: %s", exc)
    filetype = None
    _FILETYPE_AVAILABLE = False

try:
    import chardet

    _CHARDET_AVAILABLE = True
except Exception:
    chardet = None
    _CHARDET_AVAILABLE = False


# --------------------------------------------------------------------------- #
# Format registry (extension -> canonical key)                                 #
# --------------------------------------------------------------------------- #


SUPPORTED_EXTENSIONS = {
    ".csv",
    ".tsv",
    ".xlsx",
    ".xliff",
    ".xlf",
    ".mqxliff",
    ".sdlxliff",
    ".mxliff",
    ".json",
}

EXTENSION_TO_FORMAT = {
    ".csv": "csv",
    ".tsv": "csv",
    ".xlsx": "xlsx",
    ".xliff": "xliff",
    ".xlf": "xliff",
    ".mqxliff": "mqxliff",
    ".sdlxliff": "sdlxliff",
    ".mxliff": "xliff",
    ".json": "json",
}

MAX_FILE_SIZE = 1 * 1024 * 1024 * 1024  # 1 GB — matches v1 FileParserService

_ZIP_SIGNATURE = b"PK\x03\x04"
_XML_SIGNATURES = (b"<?xml", b"<xliff", b"\xef\xbb\xbf<?xml", b"\xef\xbb\xbf<xliff")

# MIME allow-lists per extension. filetype detects via magic bytes; it reports
# xlsx files as "application/zip" because .xlsx IS a zip archive under the hood.
# Plain-text formats (csv/tsv/xml) have no magic signature — filetype returns
# None for them, and _verify_mime treats None as "skip, extension check is the guard".
_MIME_ALLOWED = {
    ".csv": {"text/csv", "text/plain", "application/csv"},
    ".tsv": {"text/tab-separated-values", "text/plain", "text/csv"},
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",  # what filetype actually reports for xlsx
    },
    ".xliff": {"application/xml", "text/xml", "application/xliff+xml", "text/plain"},
    ".xlf": {"application/xml", "text/xml", "application/xliff+xml", "text/plain"},
    ".mqxliff": {"application/xml", "text/xml", "text/plain"},
    ".sdlxliff": {"application/xml", "text/xml", "text/plain"},
    ".mxliff": {"application/xml", "text/xml", "application/xliff+xml", "text/plain"},
    ".json": {"application/json", "text/json", "text/plain"},
}


# --------------------------------------------------------------------------- #
# Validator (the single helper used by all formats + the v2 view)              #
# --------------------------------------------------------------------------- #


def detect_format(path: str | Path) -> str:
    """Extension -> canonical format key. Raises UnsupportedFormatError."""
    ext = Path(path).suffix.lower()
    format_key = EXTENSION_TO_FORMAT.get(ext)
    if not format_key:
        raise UnsupportedFormatError(
            f"Extension {ext!r} is not supported",
            details={"extension": ext, "supported": sorted(SUPPORTED_EXTENSIONS)},
        )
    return format_key


def validate_file(
    path: str | Path,
    *,
    expected_ext: Optional[str] = None,
    check_magic: bool = True,
    check_size: bool = True,
) -> None:
    """Validate a file on disk. Raises on failure; success returns None.

    Checks, in order:
        existence -> size -> extension -> magic bytes -> MIME (if python-magic).
    """
    path = Path(path)

    if not path.exists() or not path.is_file():
        raise ValidationError(f"File not found: {path}")

    size = path.stat().st_size
    if size == 0:
        raise CorruptFileError("File is empty", details={"path": str(path)})
    if check_size and size > MAX_FILE_SIZE:
        raise ValidationError(
            f"File exceeds {MAX_FILE_SIZE} bytes",
            details={"size": size, "max": MAX_FILE_SIZE},
        )

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFormatError(
            f"Extension {ext!r} not supported",
            details={"extension": ext, "supported": sorted(SUPPORTED_EXTENSIONS)},
        )
    if expected_ext and ext != expected_ext.lower():
        raise ValidationError(
            f"Expected {expected_ext}, got {ext}",
            details={"expected": expected_ext, "actual": ext},
        )

    if check_magic:
        _verify_magic_bytes(path, ext)
        _verify_mime(path, ext)


def _verify_magic_bytes(path: Path, ext: str) -> None:
    """Header-byte check — catches rename attacks and truncation."""
    with path.open("rb") as fh:
        head = fh.read(8)
    if not head:
        raise CorruptFileError("Cannot read file header", details={"path": str(path)})

    if ext == ".xlsx":
        if not head.startswith(_ZIP_SIGNATURE):
            raise CorruptFileError(
                "File does not have a valid Office signature",
                details={"extension": ext, "header": head.hex()},
            )
        try:
            with zipfile.ZipFile(path) as zf:
                bad = zf.testzip()
                if bad:
                    raise CorruptFileError(
                        f"Corrupt zip entry: {bad}",
                        details={"entry": bad},
                    )
        except zipfile.BadZipFile as exc:
            raise CorruptFileError(
                f"Invalid xlsx (bad zip): {exc}",
                details={"path": str(path)},
            ) from exc
        return

    if ext in (".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff"):
        stripped = head.lstrip()
        if not any(stripped.startswith(sig) or head.startswith(sig) for sig in _XML_SIGNATURES):
            raise CorruptFileError(
                "File does not start with a valid XML declaration or xliff root",
                details={"extension": ext, "header": head.hex()},
            )
        return

    if ext in (".csv", ".tsv"):
        with path.open("rb") as fh:
            chunk = fh.read(8192)
        if b"\x00" in chunk:
            raise CorruptFileError(
                "Text file contains null bytes (likely binary)",
                details={"extension": ext},
            )

    if ext == ".json":
        stripped = head.lstrip()
        if not (stripped.startswith(b"{") or stripped.startswith(b"[")):
            raise CorruptFileError(
                "File does not start with a JSON object or array",
                details={"extension": ext, "header": head.hex()},
            )


def _verify_mime(path: Path, ext: str) -> None:
    """Pure-Python MIME check via filetype. No-op if filetype missing.

    filetype returns None for plain-text formats (csv/tsv/xml) because they
    have no magic signature — we accept those since the extension check and
    (for XML) the magic-byte check already cover them. We only raise when
    filetype positively detects a MIME that conflicts with the declared extension
    (e.g., a .xlsx that's actually a PDF).
    """
    if not _FILETYPE_AVAILABLE:
        return
    try:
        with path.open("rb") as fh:
            sample = fh.read(4096)
        kind = filetype.guess(sample)
        mime = kind.mime if kind else None
    except Exception as exc:
        logger.warning("MIME check failed for %s: %s", path, exc)
        return

    if mime is None:
        return  # plain-text or undetectable — extension check is the guard

    allowed = _MIME_ALLOWED.get(ext, set())
    if allowed and mime not in allowed:
        raise CorruptFileError(
            f"MIME type {mime!r} not allowed for extension {ext!r}",
            details={"extension": ext, "detected_mime": mime, "allowed": sorted(allowed)},
        )


def sniff_encoding(path: Path, sample_bytes: int = 4096) -> str:
    """chardet-based autodetect for CSV/TSV. Defaults utf-8 if ambiguous or chardet missing."""
    if not _CHARDET_AVAILABLE:
        return "utf-8"
    try:
        with Path(path).open("rb") as fh:
            sample = fh.read(sample_bytes)
        result = chardet.detect(sample) or {}
        encoding = (result.get("encoding") or "utf-8").lower()
        confidence = result.get("confidence") or 0
        if confidence < 0.5:
            return "utf-8"
        return encoding
    except Exception:
        return "utf-8"


# --------------------------------------------------------------------------- #
# Uniform tag-map entry — fixes v1's divergent tag-map types                   #
# --------------------------------------------------------------------------- #


def build_tag_entry(
    position: int,
    tag_id: str,
    tag_type: str,
    original: str,
    simplified: str,
    *,
    semantic_type: str = "",
    rid: Optional[str] = None,
    ctype: Optional[str] = None,
    pair_position: Optional[int] = None,
) -> dict:
    """Return the canonical tag-map dict used by all formats.

    tag_type ∈ {'open', 'close', 'placeholder', 'paired'}.
    """
    return {
        "position": position,
        "tag_id": tag_id,
        "tag_type": tag_type,
        "original": original,
        "simplified": simplified,
        "semantic_type": semantic_type,
        "rid": rid,
        "ctype": ctype,
        "pair_position": pair_position,
    }


# --------------------------------------------------------------------------- #
# Text helpers                                                                 #
# --------------------------------------------------------------------------- #


_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_MATCH_QUALITY_RE = re.compile(r"\d+")


def strip_tags(text: str) -> str:
    """Remove XML / numeric-placeholder tags; returns stripped unescaped text."""
    if not text:
        return ""
    return html.unescape(_TAG_STRIP_RE.sub("", text)).strip()


def has_meaningful_text(raw: str) -> bool:
    """True when *raw* has non-whitespace content after tags are removed."""
    if not raw:
        return False
    return bool(_TAG_STRIP_RE.sub("", raw).strip())


def parse_match_quality(raw: Any) -> int:
    """Extract an integer percentage from values like '85%' or '85'. 0 on failure."""
    if raw is None:
        return 0
    m = _MATCH_QUALITY_RE.search(str(raw))
    if not m:
        return 0
    try:
        return int(m.group(0))
    except (ValueError, TypeError):
        return 0


def extract_target_id(target_block: Any) -> str:
    """Read a segment's target id from an M-Editor InputBatchFile ``target`` block.

    The spec (`documents/mqm-editor/Api List.yml`) names this key ``targetId``,
    but Argos's live files nest it as ``id`` instead
    (``"target": {"content": ..., "id": "<uuid>"}``). We prefer ``targetId``
    and fall back to ``id`` so both shapes round-trip into the result file's
    required ``targetId`` field. Returns "" when neither is a non-empty string.
    """
    if not isinstance(target_block, dict):
        return ""
    for key in ("targetId", "id"):
        val = target_block.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return ""


# --------------------------------------------------------------------------- #
# XML helpers                                                                  #
# --------------------------------------------------------------------------- #


def first_element(*candidates: Optional[_Element]) -> Optional[_Element]:
    """Return the first non-None lxml element. Safer than ``a or b`` for elements:
    bool(elem) is False when the element has no children, which causes
    ``tu.find('x') or tu.find('y')`` to silently skip empty but present elements.
    """
    for c in candidates:
        if c is not None:
            return c
    return None


def load_xml(path: str | Path, *, huge_tree: bool = True) -> ET._ElementTree:
    """Parse XML with recover=False; raises CorruptFileError on XMLSyntaxError.

    Replaces the silent 'return empty DataFrame' pattern in v1's XML handlers.
    """
    parser = ET.XMLParser(remove_blank_text=False, huge_tree=huge_tree, recover=False)
    try:
        return ET.parse(str(path), parser)
    except ET.XMLSyntaxError as exc:
        raise CorruptFileError(
            f"XML syntax error: {exc}",
            details={"path": str(path), "line": getattr(exc, "lineno", None)},
        ) from exc


def get_inner_xml_with_ns(element: Optional[_Element]) -> str:
    """Serialize inner XML of *element*, stripping redundant xmlns declarations."""
    if element is None:
        return ""

    parts: List[str] = []
    if element.text:
        parts.append(element.text)

    for child in element:
        child_xml = ET.tostring(child, encoding="unicode", method="xml")
        child_xml = re.sub(r'\s+xmlns(:\w+)?="[^"]+"', "", child_xml)
        parts.append(child_xml)

    return "".join(parts)


def detect_xliff_version(root: _Element) -> str:
    """Return '1.2' or '2.0' based on namespace or version attribute."""
    nsmap = root.nsmap or {}
    if nsmap.get(None) == "urn:oasis:names:tc:xliff:document:2.0":
        return "2.0"
    if nsmap.get(None) == "urn:oasis:names:tc:xliff:document:1.2":
        return "1.2"
    version = (root.get("version") or "").strip()
    if version.startswith("2"):
        return "2.0"
    return "1.2"


def is_machine_translation(alt_trans: _Element) -> bool:
    """Heuristic: <alt-trans> entry coming from MT."""
    markers = [
        alt_trans.get("extype", ""),
        alt_trans.get("origin", ""),
        alt_trans.get("tool-id", ""),
    ]
    blob = " ".join(markers).lower()
    return "machine" in blob and "translation" in blob


def best_alt_trans_target(
    parent: _Element,
    nsmap: dict,
    ns_prefix: str,
    target_tag: str = "target",
) -> str:
    """Find the best human-authored <alt-trans><target> fallback across XLIFF 1.2 / 2.0."""
    alt_nodes: List[_Element] = []
    if ns_prefix in (nsmap or {}):
        alt_nodes = parent.findall(f".//{ns_prefix}:alt-trans", namespaces=nsmap)
    if not alt_nodes:
        alt_nodes = parent.findall(".//alt-trans")

    best_target, best_score = "", -1
    for alt in alt_nodes:
        if is_machine_translation(alt):
            continue
        score = parse_match_quality(alt.get("match-quality", "0"))
        target_el = None
        if ns_prefix in (nsmap or {}):
            target_el = alt.find(f".//{ns_prefix}:{target_tag}", namespaces=nsmap)
        target_el = first_element(target_el, alt.find(f".//{target_tag}"))
        candidate = get_inner_xml_with_ns(target_el)
        if has_meaningful_text(candidate) and score >= best_score:
            best_target, best_score = candidate, score
    return best_target


_TRUTHY_LOCKED = {"yes", "true", "1", "locked"}


def parse_locked_flag(elem: _Element, attr_names: Iterable[str]) -> str:
    """Return 'yes' / 'no' for the first present attribute in *attr_names*. Default 'no'."""
    for name in attr_names:
        val = elem.get(name)
        if val is None:
            continue
        return "yes" if str(val).strip().lower() in _TRUTHY_LOCKED else "no"
    return "no"


# --------------------------------------------------------------------------- #
# Numeric-tag simplification (<N> placeholders, shared by xliff/sdlxliff)      #
# --------------------------------------------------------------------------- #


_NUMERIC_TAG_PATTERN = re.compile(
    r"""
    (
        <(\w+)[^<>]*?>
        .*?
        </\2>
    )
    |
    (
        <(\w+)[^<>]*/>
    )
    """,
    re.DOTALL | re.VERBOSE,
)

_PLACEHOLDER_RE = re.compile(r"<\d+>")


def simplify_numeric_tags(segment: str) -> Tuple[str, List[dict]]:
    """Replace inline XML with '<1>', '<2>' ... and return the mapping (list of dicts)."""
    tag_map: List[dict] = []
    counter = 1

    def _replacer(match: re.Match[str]) -> str:
        nonlocal counter
        original = match.group(0)
        simplified = f"<{counter}>"
        is_paired = match.group(1) is not None
        tag_name = match.group(2) if is_paired else match.group(4)
        tag_map.append(
            build_tag_entry(
                position=counter,
                tag_id=str(counter),
                tag_type="paired" if is_paired else "placeholder",
                original=original,
                simplified=simplified,
                semantic_type=tag_name or "",
            )
        )
        counter += 1
        return simplified

    return _NUMERIC_TAG_PATTERN.sub(_replacer, segment or ""), tag_map


def reconstruct_from_tag_map(simplified_segment: str, tag_map: List[dict]) -> str:
    """Inverse of simplify_numeric_tags."""
    if not simplified_segment:
        return ""
    lookup = {entry["simplified"]: entry["original"] for entry in (tag_map or [])}
    return _PLACEHOLDER_RE.sub(lambda m: lookup.get(m.group(0), ""), simplified_segment)


# --------------------------------------------------------------------------- #
# Tabular helpers                                                              #
# --------------------------------------------------------------------------- #


def resolve_column(columns: Iterable[str], requested: str) -> str:
    """Case-insensitive, whitespace-tolerant column resolution.

    Raises ValidationError if *requested* is not in *columns*.
    """
    norm = {str(c).strip().lower(): c for c in columns}
    key = requested.strip().lower()
    if key not in norm:
        raise ValidationError(
            f"Required column {requested!r} not found",
            details={"requested": requested, "available": list(columns)},
        )
    return norm[key]


def generate_sequential_ids(n: int) -> List[str]:
    """Return ['1', '2', ..., str(n)]. Matches v1's 1-based Segment ID."""
    return [str(i) for i in range(1, n + 1)]


# --------------------------------------------------------------------------- #
# DataFrame contract                                                           #
# --------------------------------------------------------------------------- #


CANONICAL_COLUMNS = [
    "Segment ID",
    "Source",
    "Target",
    "Original Source",
    "Original Target",
    "Source Tag Map",
    "Target Tag Map",
    "Locked Status",
    "TM Percent",
    "Status",
    "Origin",
    "State",
    "State Qualifier",
]


def ensure_canonical_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add any missing canonical columns with sensible defaults. Idempotent."""
    for col in CANONICAL_COLUMNS:
        if col in df.columns:
            continue
        if col in ("Source Tag Map", "Target Tag Map"):
            df[col] = [[] for _ in range(len(df))]
        elif col == "TM Percent":
            df[col] = 0.0
        else:
            df[col] = ""
    if "TM Percent" in df.columns:
        df["TM Percent"] = pd.to_numeric(df["TM Percent"], errors="coerce").fillna(0.0)
    if "Segment ID" in df.columns:
        df["Segment ID"] = df["Segment ID"].astype(str)
    return df
