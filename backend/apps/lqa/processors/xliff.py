"""
Standard XLIFF Processor
Handles standard XLIFF 1.2 and 2.0 format files (.xliff extension)
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
from lxml import etree as ET
from lxml.etree import _Element

###############################################################################
# logging configuration
###############################################################################

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
)

###############################################################################
# DATA CLASSES
###############################################################################


@dataclass
class TagPlaceholder:
    """Mapping between numeric placeholder <1>, <2>… and the original XML."""

    key: str  # e.g., "<1>"
    value: str  # e.g., '<bpt id="1" …>…</bpt>'  or  '<ph id="3"/>'


TagMap = List[TagPlaceholder]


###############################################################################
# TAG SIMPLIFICATION / RECONSTRUCTION
###############################################################################

# Combined pattern:
#   1) paired tags  <name …> … </name>
#   2) self-closing tags <name …/>
#
# We *exclude* angle-bracket sequences that are already entity-escaped (&lt;)
TAG_PATTERN = re.compile(
    r"""
    (                             # ── group 1 : paired tags ───────────────
        <(\w+)[^<>]*?>            #   opening tag  (capturing tag-name in \2)
        .*?                       #   non-greedy body
        </\2>                     #   matching closing tag
    )
    |                             # ── OR ──────────────────────────────────
    (                             # ── group 3 : self-closing tags ─────────
        <(\w+)[^<>]*/>            #   tag-name captured in \4
    )
    """,
    re.DOTALL | re.VERBOSE,
)


def simplify_xliff_tags(segment: str) -> Tuple[str, TagMap]:
    """
    Replace every inline XML tag in *segment* with numbered placeholders.

    Supports both paired (<bpt>…</bpt>) and self-closing (<ph/>) forms.

    Returns
    -------
    simplified_segment : str
        Text with tags replaced by <1> <2> … <n>.
    tag_map : List[TagPlaceholder]
        Mapping needed to restore the original markup.
    """
    tag_map: TagMap = []
    counter = 1

    def _replacer(match: re.Match[str]) -> str:
        nonlocal counter
        original = match.group(0)
        placeholder = f"<{counter}>"
        tag_map.append(TagPlaceholder(placeholder, original))
        counter += 1
        return placeholder

    simplified_segment = TAG_PATTERN.sub(_replacer, segment)
    return simplified_segment, tag_map


def reconstruct_xliff_segment(simplified_segment: str, tag_map: TagMap) -> str:
    """
    Restore original XML tags into *simplified_segment* using *tag_map*.

    The map is searched via O(1) dict lookup for speed.
    """
    lookup: Dict[str, str] = {item.key: item.value for item in tag_map}

    def _replacer(match: re.Match[str]) -> str:
        return lookup.get(match.group(0), "")

    return re.sub(r"<\d+>", _replacer, simplified_segment)


###############################################################################
# HELPERS FOR NAMESPACE / INNER-XML HANDLING
###############################################################################


def get_inner_xliff_xml_with_ns(element: _Element | None) -> str:
    """
    Return the inner-XML (children + text) of *element* **as string**.

    We strip surplus xmlns declarations so the snippets remain clean.
    """
    if element is None:
        return ""

    parts: List[str] = []
    if element.text:
        parts.append(element.text)

    for child in element:
        child_xml = ET.tostring(child, encoding="unicode", method="xml")
        # remove namespace declarations introduced by lxml
        child_xml = re.sub(r'\s+xmlns(:\w+)?="[^"]+"', "", child_xml)
        parts.append(child_xml)

    return "".join(parts)


def detect_xliff_version(root: _Element) -> str:
    """
    Detect XLIFF version (1.2 or 2.0) from root element.
    
    Returns:
        "1.2" or "2.0" based on namespace
    """
    # Check namespace to determine version
    nsmap = root.nsmap
    if nsmap.get(None) == "urn:oasis:names:tc:xliff:document:2.0":
        return "2.0"
    elif nsmap.get(None) == "urn:oasis:names:tc:xliff:document:1.2":
        return "1.2"
    # Check version attribute
    version = root.get("version", "")
    if version.startswith("2"):
        return "2.0"
    elif version.startswith("1"):
        return "1.2"
    # Default to 1.2 for compatibility
    return "1.2"


def _has_meaningful_text(raw: str) -> bool:
    """
    Return True when *raw* contains non-whitespace textual content.
    """
    if not raw:
        return False
    # Strip XML tags; if only tags/whitespace remain, treat as empty.
    text_only = re.sub(r"<[^>]+>", "", raw)
    return bool(text_only.strip())


def _parse_match_quality(raw_quality: str) -> int:
    """Extract numeric quality value from strings like '85%'."""
    if not raw_quality:
        return 0
    m = re.search(r"\d+", str(raw_quality))
    if not m:
        return 0
    try:
        return int(m.group(0))
    except (ValueError, TypeError):
        return 0


def _is_machine_translation(alt_trans: _Element) -> bool:
    """Best-effort detection of MT alternatives in <alt-trans>."""
    markers = [
        alt_trans.get("extype", ""),
        alt_trans.get("origin", ""),
        alt_trans.get("tool-id", ""),
    ]
    marker_text = " ".join(markers).lower()
    return "machine" in marker_text and "translation" in marker_text


def _best_alt_trans_target_12(trans_unit: _Element) -> str:
    """
    Return best fallback target from XLIFF 1.2 <alt-trans> entries.
    """
    best_target = ""
    best_score = -1
    alt_nodes = trans_unit.findall(".//ns:alt-trans", namespaces=NSMAP_12) or trans_unit.findall(".//alt-trans")

    for alt in alt_nodes:
        if _is_machine_translation(alt):
            continue

        score = _parse_match_quality(alt.get("match-quality", "0"))
        target_el = alt.find(".//ns:target", namespaces=NSMAP_12)
        if target_el is None:
            target_el = alt.find(".//target")
        candidate = get_inner_xliff_xml_with_ns(target_el)

        if _has_meaningful_text(candidate) and score >= best_score:
            best_target = candidate
            best_score = score

    return best_target


def _best_alt_trans_target_20(unit: _Element) -> str:
    """
    Return best fallback target from XLIFF 2.x-like <alt-trans> entries.
    """
    best_target = ""
    best_score = -1
    alt_nodes = unit.findall(".//xliff:alt-trans", namespaces=NSMAP_20) or unit.findall(".//alt-trans")

    for alt in alt_nodes:
        if _is_machine_translation(alt):
            continue

        score = _parse_match_quality(alt.get("match-quality", "0"))
        target_el = alt.find(".//xliff:target", namespaces=NSMAP_20)
        if target_el is None:
            target_el = alt.find(".//target")
        candidate = get_inner_xliff_xml_with_ns(target_el)

        if _has_meaningful_text(candidate) and score >= best_score:
            best_target = candidate
            best_score = score

    return best_target


###############################################################################
# MAIN PARSE ROUTINE
###############################################################################

# Namespace maps for different XLIFF versions
NSMAP_12 = {
    "ns": "urn:oasis:names:tc:xliff:document:1.2",
}

NSMAP_20 = {
    "xliff": "urn:oasis:names:tc:xliff:document:2.0",
}


def extract_xliff_12_segments(trans_unit: ET.Element) -> Dict[str, object]:
    """
    Extract one <trans-unit> from XLIFF 1.2 → dict containing raw & simplified data.
    """
    seg_id = trans_unit.attrib.get("id", "").strip()

    source_el = trans_unit.find(".//ns:source", namespaces=NSMAP_12)
    if source_el is None:
        source_el = trans_unit.find("source")
    target_el = trans_unit.find(".//ns:target", namespaces=NSMAP_12)
    if target_el is None:
        target_el = trans_unit.find("target")

    source_raw = get_inner_xliff_xml_with_ns(source_el)
    target_raw = get_inner_xliff_xml_with_ns(target_el)
    if not _has_meaningful_text(target_raw):
        target_raw = _best_alt_trans_target_12(trans_unit)

    # Extract approval status (XLIFF 1.2)
    approval_state = trans_unit.attrib.get("approved", "no")

    # Extract match quality if available
    match_percent = trans_unit.attrib.get("match-quality", "0")
    try:
        match_percent = float(match_percent)
    except (ValueError, TypeError):
        match_percent = 0.0

    # Simplify tags
    source_simplified, source_map = simplify_xliff_tags(source_raw)
    target_simplified, target_map = simplify_xliff_tags(target_raw)

    return {
        "Segment ID": seg_id,
        "Original Source": source_raw,
        "Original Target": target_raw,
        "Source": source_simplified,
        "Source Tag Map": source_map,
        "Target": target_simplified,
        "Target Tag Map": target_map,
        "Locked Status": approval_state,
        "TM Percent": match_percent,
    }


def extract_xliff_20_segments(unit: ET.Element) -> Dict[str, object]:
    """
    Extract one <unit> from XLIFF 2.0 → dict containing raw & simplified data.
    """
    seg_id = unit.attrib.get("id", "").strip()

    # XLIFF 2.0 uses <segment> elements within <unit>
    segment_el = unit.find(".//xliff:segment", namespaces=NSMAP_20)
    if segment_el is None:
        # Fallback: try without namespace
        segment_el = unit.find(".//segment")

    source_el = None
    target_el = None

    if segment_el is not None:
        source_el = segment_el.find(".//xliff:source", namespaces=NSMAP_20)
        target_el = segment_el.find(".//xliff:target", namespaces=NSMAP_20)
        if source_el is None:
            source_el = segment_el.find(".//source")
        if target_el is None:
            target_el = segment_el.find(".//target")
    else:
        # Fallback: try direct source/target
        source_el = unit.find(".//xliff:source", namespaces=NSMAP_20)
        target_el = unit.find(".//xliff:target", namespaces=NSMAP_20)
        if source_el is None:
            source_el = unit.find(".//source")
        if target_el is None:
            target_el = unit.find(".//target")

    source_raw = get_inner_xliff_xml_with_ns(source_el)
    target_raw = get_inner_xliff_xml_with_ns(target_el)
    if not _has_meaningful_text(target_raw):
        target_raw = _best_alt_trans_target_20(unit)

    # Extract state (XLIFF 2.0)
    state = unit.attrib.get("state", "new")

    # Extract match quality if available
    match_percent = unit.attrib.get("match-quality", "0")
    try:
        match_percent = float(match_percent)
    except (ValueError, TypeError):
        match_percent = 0.0

    # Simplify tags
    source_simplified, source_map = simplify_xliff_tags(source_raw)
    target_simplified, target_map = simplify_xliff_tags(target_raw)

    return {
        "Segment ID": seg_id,
        "Original Source": source_raw,
        "Original Target": target_raw,
        "Source": source_simplified,
        "Source Tag Map": source_map,
        "Target": target_simplified,
        "Target Tag Map": target_map,
        "Locked Status": state,
        "TM Percent": match_percent,
    }


def parse_file(file_path: str | Path) -> pd.DataFrame:
    """
    Parse a standard XLIFF file (1.2 or 2.0) into a DataFrame ready for downstream processing.

    Delegates to the v2 ``GenericFileParser`` — the single source of truth for
    parsing (CLAUDE.md backend rule #13). XLIFF 2.0 puts sentence-level
    ``<segment>`` elements inside each ``<unit>``; v2 emits ONE ROW PER
    ``<segment>``. The legacy logic here emitted one row per ``<unit>`` and kept
    only the first segment, silently dropping the rest (observed: a
    1324-segment book parsed to 53 rows, so AI scored only the headings).

    The DataFrame's index is **not meaningful**; rely on 'Segment ID'.
    """
    try:
        from apps.lqa.processors.v2.generic_parser import GenericFileParser

        df = GenericFileParser(str(file_path), file_type="xliff").parse()
        logging.info("Parsed %s via v2 GenericFileParser: %d rows", file_path, len(df))
        return df
    except Exception as exc:
        logging.error("Error parsing XLIFF file %s: %s", file_path, exc)
        return pd.DataFrame()


###############################################################################
# POST-PROCESSING HELPERS
###############################################################################


def create_original_target(
    df: pd.DataFrame,
    *,
    placeholder_col: str = "Target",
    output_col: str = "Original Target",
) -> pd.DataFrame:
    """
    Rebuilds the fully tagged target and stores it in *output_col*.
    """

    def _reconstruct(row: pd.Series) -> str:
        # make sure we ALWAYS return **one** scalar (a string)
        try:
            return reconstruct_xliff_segment(
                str(row[placeholder_col]) if pd.notna(row[placeholder_col]) else "",
                row["Source Tag Map"],
            )
        except Exception as exc:
            logging.error("Tag-rebuild failed at row %s: %s", row.name, exc)
            # fall back to placeholder text so we still return *one* value
            return str(row[placeholder_col]) if pd.notna(row[placeholder_col]) else ""

    new_df = df.copy()
    new_df[output_col] = new_df.apply(_reconstruct, axis=1)  # 1-D Series
    return new_df


###############################################################################
# INSERT UPDATED TARGETS BACK INTO A FILE
###############################################################################


def insert_updated_targets(
    input_path: str | Path, output_path: str | Path, df: pd.DataFrame
) -> None:
    """
    Overwrite <target> elements in *input_path* with the contents of
    df['Original Target'] and write the result to *output_path*.

    We match rows to <trans-unit> or <unit> by the **Segment ID**, not by order.
    """

    try:
        from apps.lqa.processors.v2.generic_parser import GenericFileParser

        GenericFileParser(str(input_path), file_type="xliff").write_back(output_path, df)
        logging.info("XLIFF write-back via v2 GenericFileParser -> %s", output_path)
    except Exception as exc:
        logging.error("Error writing updated XLIFF %s - %s", output_path, exc)


