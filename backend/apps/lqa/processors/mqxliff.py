"""
MemoQ XLIFF Handler Module

A robust handler for MemoQ XLIFF (mqxliff) files supporting parsing, tag simplification,
reconstruction, and write-back operations. Designed for AI-powered translation
quality assurance workflows.

Supports:
- Word-based mqxliff files
- DITA/XML-based mqxliff files
- Various tag types: bpt/ept pairs, placeholders
- Semantic-aware tag simplification based on ctype and content analysis

Author: Ibrahim
Version: 1.2.0
"""

import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any, Union
from copy import deepcopy
from html import unescape as html_unescape

import pandas as pd
from lxml import etree

# =============================================================================
# LOGGING CONFIGURATION
# =============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)


# =============================================================================
# DATA CLASSES
# =============================================================================

@dataclass
class MqTagMapEntry:
    """
    Represents a single tag occurrence in a segment's content.

    Used for mapping between simplified and original tag formats during
    reconstruction.
    """
    position: int
    tag_id: str
    tag_type: str  # "bpt", "ept", "ph", "g_open", "g_close", or "unknown"
    simplified: str
    original: str
    semantic_type: str
    rid: Optional[str] = None
    ctype: Optional[str] = None
    pair_position: Optional[int] = None

    def to_dict(self) -> Dict:
        """Convert to dictionary for DataFrame/JSON storage."""
        return {
            'position': self.position,
            'tag_id': self.tag_id,
            'tag_type': self.tag_type,
            'simplified': self.simplified,
            'original': self.original,
            'semantic_type': self.semantic_type,
            'rid': self.rid,
            'ctype': self.ctype,
            'pair_position': self.pair_position,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> 'MqTagMapEntry':
        """Create from dictionary (e.g., after loading from JSON storage)."""
        return cls(**d)


# =============================================================================
# MAIN HANDLER CLASS
# =============================================================================

class MqXliffHandler:
    """
    Handler for MemoQ XLIFF (mqxliff) files.

    Provides a complete workflow for:
    1. Parsing mqxliff files into pandas DataFrames
    2. Simplifying complex XML tags for AI processing
    3. Reconstructing original tags from simplified versions
    4. Writing updated content back to mqxliff files
    """

    # XML Namespaces
    NAMESPACES = {
        'x': 'urn:oasis:names:tc:xliff:document:1.2',
        'mq': 'MQXliff',
    }

    NS_XLIFF = 'urn:oasis:names:tc:xliff:document:1.2'
    NS_MQ = 'MQXliff'

    CTYPE_TAG_MAP = {
        'bold': 'b',
        'italic': 'i',
        'underlined': 'u',
        'x-sup': 'sup',
        'x-sub': 'sub',
        'x-superscript': 'sup',
        'x-subscript': 'sub',
        'link': 'a',
        'x-link': 'a',
    }

    PLACEHOLDER_PREFIX_MAP = {
        'note_open': 'note',
        'note_close': '/note',
        'format_open': 'fmt',
        'format_close': '/fmt',
        'xref': 'xref',
        'ph': 'ph',
        'keyword': 'kw',
        'tm': 'tm',
        'table': 'tbl',
        'unknown': 'ph',
    }

    def __init__(self):
        self.tree: Optional[etree._ElementTree] = None
        self.root: Optional[etree._Element] = None
        self.tag_defs: Dict[str, Dict] = {}
        self._file_path: Optional[Path] = None
        self._source_language: str = ""
        self._target_language: str = ""
        self._original_file: str = ""
        self._datatype: str = ""

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def parse(self, file_path: Union[str, Path]) -> pd.DataFrame:
        """
        Parse a MemoQ XLIFF file and return a DataFrame with segments.

        Returns DataFrame with columns:
            Segment ID, Trans Unit ID, Mid, Original Source, Original Target,
            Source, Target, Source Tag Map, Target Tag Map,
            Locked Status, TM Percent, Status, Origin
        """
        self._file_path = Path(file_path)

        if not self._file_path.exists():
            raise FileNotFoundError(f"File not found: {self._file_path}")

        logger.info(f"Parsing MemoQ XLIFF file: {self._file_path.name}")

        self._load_file()
        self._extract_file_metadata()
        self._parse_tag_definitions()

        segments = self._extract_all_segments()
        df = self._segments_to_dataframe(segments)

        logger.info(f"Successfully parsed {len(df)} segments from {self._file_path.name}")
        return df

    def reconstruct_target(
        self,
        df: pd.DataFrame,
        simplified_col: str = "Target",
        tag_map_col: str = "Source Tag Map",
        output_col: str = "Original Target"
    ) -> pd.DataFrame:
        """
        Reconstruct original XML tags in target text from simplified version.

        Accepts tag maps as either List[MqTagMapEntry] (fresh parse) or
        List[dict] (loaded from JSON storage).
        """
        logger.info(f"Reconstructing targets: '{simplified_col}' -> '{output_col}'")

        def _to_entries(tag_map) -> List[MqTagMapEntry]:
            if not tag_map:
                return []
            result = []
            for item in tag_map:
                if isinstance(item, MqTagMapEntry):
                    result.append(item)
                elif isinstance(item, dict):
                    result.append(MqTagMapEntry.from_dict(item))
            return result

        def _reconstruct_row(row: pd.Series) -> str:
            simplified = row.get(simplified_col)
            tag_map = row.get(tag_map_col)

            if pd.isna(simplified) or simplified == "":
                return ""

            simplified_str = str(simplified)
            entries = _to_entries(tag_map)

            if not entries:
                return self._remove_unmapped_simplified_tags(simplified_str)

            try:
                return self._reconstruct_content(simplified_str, entries)
            except Exception as e:
                seg_id = row.get('Segment ID', 'unknown')
                logger.error(f"Reconstruction failed for segment {seg_id}: {e}")
                return self._remove_unmapped_simplified_tags(simplified_str)

        result_df = df.copy()
        result_df[output_col] = result_df.apply(_reconstruct_row, axis=1)
        return result_df

    def write(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        df: pd.DataFrame,
        target_col: str = "Original Target"
    ) -> None:
        """Write updated targets back to a MemoQ XLIFF file."""
        input_path = Path(input_path)
        output_path = Path(output_path)

        logger.info(f"Writing updated MemoQ XLIFF: {input_path.name} -> {output_path.name}")

        parser = etree.XMLParser(strip_cdata=False, remove_blank_text=False, huge_tree=True)
        tree = etree.parse(str(input_path), parser)
        root = tree.getroot()

        df_indexed = df.set_index("Segment ID")

        updated_count = 0
        skipped_count = 0
        error_count = 0

        for tu in root.findall(".//x:trans-unit", self.NAMESPACES):
            tu_id = tu.get("id", "").strip()
            if not tu_id:
                continue

            if tu_id not in df_indexed.index:
                skipped_count += 1
                continue

            row = df_indexed.loc[tu_id]
            new_target = row.get(target_col)

            if pd.isna(new_target):
                skipped_count += 1
                continue

            new_target = str(new_target)
            target_elem = tu.find("x:target", self.NAMESPACES)

            if target_elem is None:
                target_elem = self._create_target_element(tu)
                if target_elem is None:
                    logger.warning(f"Could not create target for segment {tu_id}")
                    skipped_count += 1
                    continue

            try:
                self._update_target_content(target_elem, new_target)
                updated_count += 1
            except Exception as e:
                logger.error(f"Failed to update segment {tu_id}: {e}")
                error_count += 1

        output_path.parent.mkdir(parents=True, exist_ok=True)

        tree.write(
            str(output_path),
            encoding="utf-8",
            xml_declaration=True,
            pretty_print=False
        )

        logger.info(
            f"Write complete. Updated: {updated_count}, "
            f"Skipped: {skipped_count}, Errors: {error_count}"
        )

    # =========================================================================
    # FILE LOADING AND METADATA
    # =========================================================================

    def _load_file(self) -> None:
        parser = etree.XMLParser(
            strip_cdata=False,
            remove_blank_text=False,
            recover=True,
            huge_tree=True
        )
        try:
            self.tree = etree.parse(str(self._file_path), parser)
            self.root = self.tree.getroot()
        except etree.XMLSyntaxError as e:
            logger.error(f"XML parsing error in {self._file_path}: {e}")
            raise ValueError(f"Invalid mqxliff file: {e}")

    def _extract_file_metadata(self) -> None:
        file_elem = self.root.find(".//x:file", self.NAMESPACES)
        if file_elem is not None:
            self._source_language = file_elem.get("source-language", "")
            self._target_language = file_elem.get("target-language", "")
            self._original_file = file_elem.get("original", "")
            self._datatype = file_elem.get("datatype", "")

    def _parse_tag_definitions(self) -> None:
        self.tag_defs = {}
        tag_def_section = self.root.find(".//mq:tagdefinition", self.NAMESPACES)
        if tag_def_section is None:
            return
        for tag_elem in tag_def_section.findall("mq:tagdefelement", self.NAMESPACES):
            name = tag_elem.get("name", "")
            if not name:
                continue
            self.tag_defs[name] = {
                'name': name,
                'placeholder': tag_elem.get("placeholder", "false").lower() == "true",
                'tagrequired': tag_elem.get("tagrequired", "Normal"),
            }

    # =========================================================================
    # SEGMENT EXTRACTION
    # =========================================================================

    def _extract_all_segments(self) -> List[Dict[str, Any]]:
        segments = []
        for tu in self.root.findall(".//x:trans-unit", self.NAMESPACES):
            segment_data = self._extract_segment_data(tu)
            if segment_data:
                segments.append(segment_data)
        return segments

    def _extract_segment_data(self, tu: etree._Element) -> Optional[Dict[str, Any]]:
        tu_id = tu.get("id", "").strip()
        if not tu_id:
            return None

        source_elem = tu.find("x:source", self.NAMESPACES)
        if source_elem is None:
            return None

        target_elem = tu.find("x:target", self.NAMESPACES)

        src_original = self._serialize_element_content(source_elem)
        src_simplified, src_tag_map = self._simplify_element_content(source_elem)

        if target_elem is not None:
            trg_original = self._serialize_element_content(target_elem)
            trg_simplified, trg_tag_map = self._simplify_element_content(target_elem)
        else:
            trg_original = ""
            trg_simplified = ""
            trg_tag_map = []

        if not self._has_meaningful_text(trg_original):
            fallback_target = self._get_best_alt_trans_target_content(tu)
            if fallback_target:
                trg_original = fallback_target
                # Fallback content comes as raw XML/text string (not an element),
                # so keep it as-is for AI input and preserve tag map as empty.
                trg_simplified = fallback_target
                trg_tag_map = []

        status = tu.get(f"{{{self.NS_MQ}}}status", "NotStarted")

        translate = tu.get("translate", "yes")
        mq_locked = tu.get(f"{{{self.NS_MQ}}}locked", "")
        locked = translate == "no" or mq_locked == "locked"

        try:
            tm_percent = int(tu.get(f"{{{self.NS_MQ}}}percent", "0") or "0")
        except ValueError:
            tm_percent = 0

        origin = ""
        if tm_percent > 0:
            origin = "tm" if tm_percent >= 100 else "fuzzy"

        return {
            "segment_id": tu_id,
            "tu_id": tu_id,
            "mid": "",
            "source_original": src_original,
            "source_simplified": src_simplified,
            "source_tag_map": src_tag_map,
            "target_original": trg_original,
            "target_simplified": trg_simplified,
            "target_tag_map": trg_tag_map,
            "status": status,
            "locked": locked,
            "tm_percent": tm_percent,
            "origin": origin,
        }

    @staticmethod
    def _has_meaningful_text(raw: str) -> bool:
        if not raw:
            return False
        text_only = re.sub(r"<[^>]+>", "", raw)
        return bool(text_only.strip())

    @staticmethod
    def _parse_match_quality(raw_quality: str) -> int:
        if not raw_quality:
            return 0
        m = re.search(r"\d+", str(raw_quality))
        if not m:
            return 0
        try:
            return int(m.group(0))
        except (TypeError, ValueError):
            return 0

    def _get_best_alt_trans_target_content(self, tu: etree._Element) -> str:
        """
        Best-effort fallback to alt-trans target when <target> has no text.
        """
        best_target = ""
        best_score = -1
        for alt_trans in tu.findall("x:alt-trans", self.NAMESPACES):
            if alt_trans.get("extype", "") == "MACHINE-TRANSLATION":
                continue

            target_elem = alt_trans.find("x:target", self.NAMESPACES)
            if target_elem is None:
                target_elem = alt_trans.find(".//x:target", self.NAMESPACES)
            if target_elem is None:
                target_elem = alt_trans.find("target")
            if target_elem is None:
                target_elem = alt_trans.find(".//target")
            if target_elem is None:
                continue

            candidate = self._serialize_element_content(target_elem)
            if not self._has_meaningful_text(candidate):
                continue

            score = self._parse_match_quality(alt_trans.get("match-quality", "0"))
            if score >= best_score:
                best_score = score
                best_target = candidate

        return best_target

    # =========================================================================
    # XML TEXT ESCAPING
    # =========================================================================

    def _escape_xml_text(self, text: str) -> str:
        if not text:
            return ""
        return (text
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;'))

    def _escape_xml_attr(self, value: str) -> str:
        if not value:
            return ""
        return (value
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('"', '&quot;'))

    # =========================================================================
    # CONTENT SERIALIZATION
    # =========================================================================

    def _serialize_element_content(self, element: etree._Element) -> str:
        parts = []
        if element.text:
            parts.append(element.text)
        for child in element:
            child_xml = self._serialize_inline_element(child)
            parts.append(child_xml)
            if child.tail:
                parts.append(child.tail)
        return ''.join(parts)

    def _serialize_inline_element(self, element: etree._Element) -> str:
        local_name = etree.QName(element).localname

        attrs = []
        for key, value in element.attrib.items():
            if '{' in key:
                attr_name = etree.QName(key).localname
                ns_uri = etree.QName(key).namespace
                if ns_uri == self.NS_MQ:
                    attr_name = f"mq:{attr_name}"
            else:
                attr_name = key
            escaped_value = self._escape_xml_attr(value)
            attrs.append(f'{attr_name}="{escaped_value}"')

        attrs_str = ' ' + ' '.join(attrs) if attrs else ''
        inner_content = self._escape_xml_text(element.text or "")

        if inner_content or len(element) > 0:
            xml_str = f'<{local_name}{attrs_str}>{inner_content}</{local_name}>'
        else:
            xml_str = f'<{local_name}{attrs_str}/>'

        return xml_str

    # =========================================================================
    # TAG SIMPLIFICATION
    # =========================================================================

    def _simplify_element_content(
        self,
        element: etree._Element
    ) -> Tuple[str, List[MqTagMapEntry]]:
        parts = []
        tag_map: List[MqTagMapEntry] = []
        position_counter = [0]
        bpt_tracker: Dict[str, Tuple[int, str, str]] = {}

        def process_text(text: Optional[str]):
            if text:
                parts.append(text)

        def process_bpt(elem: etree._Element) -> int:
            tag_id = elem.get("id", "")
            rid = elem.get("rid")
            ctype = elem.get("ctype")
            content = elem.text or ""

            if ctype and ctype in self.CTYPE_TAG_MAP:
                semantic_type = ctype
                tag_name = self.CTYPE_TAG_MAP[ctype]
            else:
                semantic_type = self._detect_bpt_semantic(content)
                tag_name = 'f'

            simplified = f'<{tag_name} id="{tag_id}">'
            original = self._serialize_inline_element(elem)

            entry = MqTagMapEntry(
                position=position_counter[0],
                tag_id=tag_id,
                tag_type="bpt",
                simplified=simplified,
                original=original,
                semantic_type=semantic_type,
                rid=rid,
                ctype=ctype,
            )
            tag_map.append(entry)
            parts.append(simplified)

            pair_key = rid if rid else tag_id
            bpt_tracker[pair_key] = (position_counter[0], tag_id, semantic_type)

            pos = position_counter[0]
            position_counter[0] += 1
            return pos

        def process_ept(elem: etree._Element) -> int:
            tag_id = elem.get("id", "")
            rid = elem.get("rid")

            pair_key = rid if rid else tag_id
            bpt_info = bpt_tracker.get(pair_key)
            if bpt_info:
                bpt_pos, bpt_id, semantic_type = bpt_info
                if semantic_type in self.CTYPE_TAG_MAP:
                    tag_name = self.CTYPE_TAG_MAP[semantic_type]
                else:
                    tag_name = 'f'
            else:
                semantic_type = "unknown"
                tag_name = 'f'
                bpt_pos = None

            simplified = f'</{tag_name}>'
            original = self._serialize_inline_element(elem)

            entry = MqTagMapEntry(
                position=position_counter[0],
                tag_id=tag_id,
                tag_type="ept",
                simplified=simplified,
                original=original,
                semantic_type=semantic_type,
                rid=rid,
                pair_position=bpt_pos,
            )
            tag_map.append(entry)
            parts.append(simplified)

            if bpt_pos is not None and bpt_pos < len(tag_map):
                tag_map[bpt_pos].pair_position = position_counter[0]

            pos = position_counter[0]
            position_counter[0] += 1
            return pos

        def process_ph(elem: etree._Element) -> int:
            tag_id = elem.get("id", "")
            content = elem.text or ""

            semantic_type = self._detect_ph_semantic(content)
            prefix = self.PLACEHOLDER_PREFIX_MAP.get(semantic_type, 'ph')

            simplified = f'⟦{prefix}:{tag_id}⟧'
            original = self._serialize_inline_element(elem)

            entry = MqTagMapEntry(
                position=position_counter[0],
                tag_id=tag_id,
                tag_type="ph",
                simplified=simplified,
                original=original,
                semantic_type=semantic_type,
            )
            tag_map.append(entry)
            parts.append(simplified)

            pos = position_counter[0]
            position_counter[0] += 1
            return pos

        def process_g_element(elem: etree._Element) -> None:
            tag_id = elem.get("id", str(position_counter[0]))
            ctype = elem.get("ctype")

            if ctype and ctype in self.CTYPE_TAG_MAP:
                semantic_type = ctype
                tag_name = self.CTYPE_TAG_MAP[ctype]
            else:
                semantic_type = "group"
                tag_name = 'g'

            open_simplified = f'<{tag_name} id="{tag_id}">'

            attrs = []
            for key, value in elem.attrib.items():
                if '{' in key:
                    attr_name = etree.QName(key).localname
                    ns_uri = etree.QName(key).namespace
                    if ns_uri == self.NS_MQ:
                        attr_name = f"mq:{attr_name}"
                else:
                    attr_name = key
                escaped_value = self._escape_xml_attr(value)
                attrs.append(f'{attr_name}="{escaped_value}"')
            attrs_str = ' ' + ' '.join(attrs) if attrs else ''
            original_open = f'<g{attrs_str}>'
            original_close = '</g>'

            open_pos = position_counter[0]
            open_entry = MqTagMapEntry(
                position=open_pos,
                tag_id=tag_id,
                tag_type="g_open",
                simplified=open_simplified,
                original=original_open,
                semantic_type=semantic_type,
                ctype=ctype,
            )
            tag_map.append(open_entry)
            parts.append(open_simplified)
            position_counter[0] += 1

            process_text(elem.text)
            for child in elem:
                process_child(child)
                process_text(child.tail)

            close_simplified = f'</{tag_name}>'
            close_pos = position_counter[0]
            close_entry = MqTagMapEntry(
                position=close_pos,
                tag_id=tag_id,
                tag_type="g_close",
                simplified=close_simplified,
                original=original_close,
                semantic_type=semantic_type,
                pair_position=open_pos,
            )
            tag_map.append(close_entry)
            parts.append(close_simplified)

            open_entry.pair_position = close_pos
            position_counter[0] += 1

        def process_unknown(elem: etree._Element, local_name: str) -> None:
            tag_id = elem.get("id", str(position_counter[0]))
            original = self._serialize_inline_element(elem)
            simplified = f'⟦{local_name}:{tag_id}⟧'

            entry = MqTagMapEntry(
                position=position_counter[0],
                tag_id=tag_id,
                tag_type="unknown",
                simplified=simplified,
                original=original,
                semantic_type="unknown",
            )
            tag_map.append(entry)
            parts.append(simplified)
            position_counter[0] += 1

        def process_child(child: etree._Element) -> None:
            local_name = etree.QName(child).localname

            if local_name == "bpt":
                process_bpt(child)
            elif local_name == "ept":
                process_ept(child)
            elif local_name in ("ph", "it"):
                process_ph(child)
            elif local_name == "g":
                process_g_element(child)
            else:
                process_unknown(child, local_name)

        process_text(element.text)
        for child in element:
            process_child(child)
            process_text(child.tail)

        return ''.join(parts), tag_map

    def _detect_bpt_semantic(self, content: str) -> str:
        decoded = html_unescape(content).lower()
        if '<rpr' in decoded or 'rpr' in decoded:
            return 'format'
        if '<b>' in decoded or '<b ' in decoded:
            return 'bold'
        if '<i>' in decoded or '<i ' in decoded:
            return 'italic'
        if '<u>' in decoded or '<u ' in decoded:
            return 'underlined'
        if 'hlnk' in decoded or 'hyperlink' in decoded:
            return 'link'
        return 'format'

    def _detect_ph_semantic(self, content: str) -> str:
        decoded = html_unescape(content).lower()
        if '<note' in decoded and '/>' not in decoded and '</note' not in decoded:
            return 'note_open'
        if '</note' in decoded:
            return 'note_close'
        if '<rpr' in decoded or 'rpr' in decoded:
            if 'transform="close"' in decoded or '/rpr' in decoded or 'transform=&quot;close&quot;' in content.lower():
                return 'format_close'
            return 'format_open'
        if '<xref' in decoded:
            return 'xref'
        if '<keyword' in decoded:
            return 'keyword'
        if '<tm' in decoded:
            return 'tm'
        if '<table' in decoded:
            return 'table'
        if '<ph' in decoded:
            return 'ph'
        return 'ph'

    # =========================================================================
    # TAG RECONSTRUCTION
    # =========================================================================

    def _reconstruct_content(
        self,
        simplified: str,
        tag_map: List[MqTagMapEntry]
    ) -> str:
        if not tag_map:
            return self._remove_unmapped_simplified_tags(simplified)

        opening_tag_entries: Dict[str, MqTagMapEntry] = {}
        id_to_closing_entry: Dict[str, MqTagMapEntry] = {}
        placeholder_entries: Dict[str, MqTagMapEntry] = {}

        for entry in tag_map:
            if entry.tag_type in ("bpt", "g_open"):
                opening_tag_entries[entry.simplified] = entry
            elif entry.tag_type in ("ept", "g_close"):
                if entry.pair_position is not None and entry.pair_position < len(tag_map):
                    opening_entry = tag_map[entry.pair_position]
                    id_to_closing_entry[opening_entry.tag_id] = entry
                else:
                    id_to_closing_entry[entry.tag_id] = entry
            elif entry.tag_type in ("ph", "unknown"):
                placeholder_entries[entry.simplified] = entry

        open_pattern = re.compile(r'<([a-z]+) id="([\w.-]+)">')
        close_pattern = re.compile(r'</([a-z]+)>')
        ph_pattern = re.compile(r'⟦[a-zA-Z_/]+:[\w.-]+⟧')

        open_stacks: Dict[str, List[str]] = defaultdict(list)

        result = []
        pos = 0
        text_len = len(simplified)

        while pos < text_len:
            open_match = open_pattern.match(simplified, pos)
            if open_match:
                tag_name = open_match.group(1)
                tag_id = open_match.group(2)
                full_match = open_match.group(0)

                entry = opening_tag_entries.get(full_match)
                if entry:
                    result.append(entry.original)
                    open_stacks[tag_name].append(tag_id)

                pos = open_match.end()
                continue

            close_match = close_pattern.match(simplified, pos)
            if close_match:
                tag_name = close_match.group(1)

                if open_stacks[tag_name]:
                    tag_id = open_stacks[tag_name].pop()
                    closing_entry = id_to_closing_entry.get(tag_id)
                    if closing_entry:
                        result.append(closing_entry.original)

                pos = close_match.end()
                continue

            ph_match = ph_pattern.match(simplified, pos)
            if ph_match:
                full_match = ph_match.group(0)
                entry = placeholder_entries.get(full_match)
                if entry:
                    result.append(entry.original)

                pos = ph_match.end()
                continue

            result.append(simplified[pos])
            pos += 1

        return ''.join(result)

    def _remove_unmapped_simplified_tags(self, text: str) -> str:
        placeholder_pattern = r'⟦[a-zA-Z_/]+:[\w.-]+⟧'
        text = re.sub(placeholder_pattern, '', text)

        tag_names = 'b|i|u|f|sup|sub|a|sc|hi|s|g'
        open_pattern = rf'<({tag_names}) id="[\w.-]+">'
        text = re.sub(open_pattern, '', text)

        close_pattern = rf'</({tag_names})>'
        text = re.sub(close_pattern, '', text)

        text = re.sub(r'  +', ' ', text)
        return text

    # =========================================================================
    # WRITE-BACK OPERATIONS
    # =========================================================================

    def _create_target_element(self, tu: etree._Element) -> Optional[etree._Element]:
        source_elem = tu.find("x:source", self.NAMESPACES)
        if source_elem is None:
            return None

        target_elem = etree.Element(f"{{{self.NS_XLIFF}}}target")
        target_elem.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")

        source_index = list(tu).index(source_elem)
        tu.insert(source_index + 1, target_elem)

        return target_elem

    def _update_target_content(self, target_elem: etree._Element, new_content: str) -> None:
        saved_attribs = dict(target_elem.attrib)
        saved_tail = target_elem.tail

        target_elem.text = None
        for child in list(target_elem):
            target_elem.remove(child)

        target_elem.attrib.clear()
        for key, value in saved_attribs.items():
            target_elem.set(key, value)

        if not new_content:
            target_elem.text = ""
        elif '<' in new_content and '>' in new_content:
            self._insert_xml_content(target_elem, new_content)
        else:
            target_elem.text = new_content

        target_elem.tail = saved_tail

    def _insert_xml_content(self, parent: etree._Element, content: str) -> None:
        wrapper_xml = f'''<_root xmlns="{self.NS_XLIFF}" xmlns:mq="{self.NS_MQ}">{content}</_root>'''

        try:
            temp_root = etree.fromstring(wrapper_xml.encode('utf-8'))
            parent.text = temp_root.text
            for child in temp_root:
                parent.append(child)

        except etree.XMLSyntaxError as e:
            logger.warning(f"XML parsing failed, attempting recovery: {e}")
            try:
                recovery_parser = etree.XMLParser(recover=True)
                temp_root = etree.fromstring(wrapper_xml.encode('utf-8'), recovery_parser)
                parent.text = temp_root.text
                for child in temp_root:
                    parent.append(child)
            except Exception as inner_e:
                logger.error(f"XML recovery also failed: {inner_e}. Setting as plain text.")
                parent.text = content

    # =========================================================================
    # DATAFRAME CONSTRUCTION
    # =========================================================================

    def _segments_to_dataframe(self, segments: List[Dict[str, Any]]) -> pd.DataFrame:
        if not segments:
            return pd.DataFrame(columns=[
                "Segment ID", "Trans Unit ID", "Mid",
                "Original Source", "Original Target",
                "Source", "Target",
                "Source Tag Map", "Target Tag Map",
                "Locked Status", "TM Percent", "Status", "Origin"
            ])

        records = []
        for seg in segments:
            records.append({
                "Segment ID": seg["segment_id"],
                "Trans Unit ID": seg["tu_id"],
                "Mid": seg["mid"],
                "Original Source": seg["source_original"],
                "Original Target": seg["target_original"],
                "Source": seg["source_simplified"],
                "Target": seg["target_simplified"],
                "Source Tag Map": seg["source_tag_map"],
                "Target Tag Map": seg["target_tag_map"],
                "Locked Status": "locked" if seg["locked"] else "unlocked",
                "TM Percent": seg["tm_percent"],
                "Status": seg["status"],
                "Origin": seg["origin"],
            })

        return pd.DataFrame(records)


# =============================================================================
# MODULE-LEVEL API (required by the processor router)
# =============================================================================

def parse_file(file_path: Union[str, Path]) -> pd.DataFrame:
    """
    Parse a MemoQ XLIFF file into a DataFrame.

    Returns DataFrame with columns:
        Segment ID, Trans Unit ID, Mid, Original Source, Original Target,
        Source, Target, Source Tag Map (List[MqTagMapEntry]),
        Target Tag Map (List[MqTagMapEntry]), Locked Status, TM Percent,
        Status, Origin
    """
    handler = MqXliffHandler()
    return handler.parse(file_path)


def create_original_target(
    df: pd.DataFrame,
    *,
    placeholder_col: str = "Target",
    tag_map_col: str = "Source Tag Map",
    output_col: str = "Original Target",
) -> pd.DataFrame:
    """
    Rebuild fully-tagged target content from simplified target text.

    Accepts tag maps as either List[MqTagMapEntry] (fresh parse) or
    List[dict] (loaded from JSON storage).
    """
    handler = MqXliffHandler()
    return handler.reconstruct_target(
        df,
        simplified_col=placeholder_col,
        tag_map_col=tag_map_col,
        output_col=output_col,
    )


def insert_updated_targets(
    input_path: Union[str, Path],
    output_path: Union[str, Path],
    df: pd.DataFrame,
    *,
    target_col: str = "Original Target",
) -> None:
    """
    Write updated targets back to a MemoQ XLIFF file.
    """
    handler = MqXliffHandler()
    handler.write(input_path, output_path, df, target_col=target_col)
