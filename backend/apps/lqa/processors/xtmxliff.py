"""
XTM XLIFF Handler Module

A handler for XTM International XLIFF files supporting parsing, tag preservation,
and write-back operations. Designed for AI-powered translation quality assurance
workflows.

XTM XLIFF Characteristics:
- Standard XLIFF 1.2 with XTM proprietary extensions (xtm:, xref:, metrics:)
- No internal segmentation - each trans-unit is one segment
- Simple tag format: <x id="xNN"/> for placeholders, <g id="iNN"> for pairs
- No tag definitions in header - tags are generic (no semantic info)
- Status stored in target attributes (state, state-qualifier)
- TM/MT matches stored in <alt-trans> elements

Supported Source File Types (known):
- XML-based content

Note: This handler is subject to updates as we encounter different source file
types processed through XTM. The current implementation is based on XML source
files and may need enhancements for other formats (Word, InDesign, etc.) if
XTM handles those differently.

Tag Handling Strategy:
Since XTM tags are already simple and lack semantic information, this handler
preserves them as-is without simplification. The Source/Target columns contain
the same content as Original Source/Original Target for API consistency with
other handlers.

Author: Ibrahim
Version: 1.0.0
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any, Union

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
class XtmTagEntry:
    """
    Represents a tag occurrence in XTM XLIFF content.

    Maintains API consistency with other handlers (MqTagMapEntry).

    Attributes:
        position: Order of appearance in segment (0-indexed)
        tag_id: The tag's ID (e.g., "x1", "i1")
        tag_type: "placeholder" for <x/>, "open" or "close" for <g>
        original: The original XML string
        xid: Cross-reference ID if present (e.g., "i2.1.1")
    """
    position: int
    tag_id: str
    tag_type: str  # "placeholder", "open", "close"
    original: str
    xid: Optional[str] = None

    def to_dict(self) -> Dict:
        """Convert to dictionary for DataFrame/JSON storage."""
        return {
            'position': self.position,
            'tag_id': self.tag_id,
            'tag_type': self.tag_type,
            'original': self.original,
            'xid': self.xid,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> 'XtmTagEntry':
        """Create from dictionary (e.g., after loading from JSON storage)."""
        return cls(**d)


# =============================================================================
# MAIN HANDLER CLASS
# =============================================================================

class XtmXliffHandler:
    """
    Handler for XTM International XLIFF files.

    Provides a complete workflow for:
    1. Parsing XTM XLIFF files into pandas DataFrames
    2. Preserving tags as-is (no simplification needed)
    3. Passthrough reconstruction for API consistency
    4. Writing updated content back to XTM XLIFF files
    """

    # XML Namespaces used in XTM XLIFF
    NAMESPACES = {
        'x': 'urn:oasis:names:tc:xliff:document:1.2',
        'xtm': 'urn:xliff-xtm-extensions',
        'xref': 'urn:xmlintl-xref',
        'metrics': 'urn:lisa-metrics-tags',
        'term': 'urn:xliff-term-extensions',
    }

    NS_XLIFF = 'urn:oasis:names:tc:xliff:document:1.2'

    STATE_QUALIFIER_MAP = {
        'mt-suggestion': 'MT',
        'leveraged-tm': 'TM Leveraged',
        'exact-match': 'TM 100%',
        'fuzzy-match': 'TM Fuzzy',
        'id-match': 'TM ID Match',
    }

    def __init__(self):
        self.tree: Optional[etree._ElementTree] = None
        self.root: Optional[etree._Element] = None
        self._file_path: Optional[Path] = None
        self._source_language: str = ""
        self._target_language: str = ""

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def parse(self, file_path: Union[str, Path]) -> pd.DataFrame:
        """
        Parse an XTM XLIFF file and return a DataFrame with segments.

        Returns DataFrame with columns:
            Segment ID, Group ID, Original Source, Original Target,
            Source, Target, Source Tag Map, Target Tag Map,
            State, State Qualifier, Locked Status, TM Percent,
            Status, Translate
        """
        self._file_path = Path(file_path)

        if not self._file_path.exists():
            raise FileNotFoundError(f"File not found: {self._file_path}")

        logger.info(f"Parsing XTM XLIFF file: {self._file_path.name}")

        self._load_file()
        self._extract_file_metadata()

        logger.info(f"Languages: {self._source_language} -> {self._target_language}")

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
        Reconstruct target content for write-back.

        XTM tags are not simplified, so this is a passthrough operation.
        Copies the Target column to Original Target for write-back.
        """
        logger.info(f"Reconstructing targets: '{simplified_col}' -> '{output_col}' (passthrough)")

        result_df = df.copy()
        result_df[output_col] = result_df[simplified_col].apply(
            lambda x: str(x) if pd.notna(x) else ""
        )
        return result_df

    def write(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        df: pd.DataFrame,
        target_col: str = "Original Target"
    ) -> None:
        """Write updated targets back to an XTM XLIFF file."""
        input_path = Path(input_path)
        output_path = Path(output_path)

        logger.info(f"Writing updated XTM XLIFF: {input_path.name} -> {output_path.name}")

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
                source_elem = tu.find("x:source", self.NAMESPACES)
                if source_elem is not None:
                    target_elem = etree.Element(f"{{{self.NS_XLIFF}}}target")
                    source_idx = list(tu).index(source_elem)
                    tu.insert(source_idx + 1, target_elem)
                else:
                    logger.warning(f"Cannot create target for {tu_id} - no source element")
                    skipped_count += 1
                    continue

            try:
                self._update_element_content(target_elem, new_target)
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
    # FILE LOADING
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
            raise ValueError(f"Invalid XTM XLIFF file: {e}")

    def _extract_file_metadata(self) -> None:
        file_elem = self.root.find(".//x:file", self.NAMESPACES)
        if file_elem is not None:
            self._source_language = file_elem.get("source-language", "")
            self._target_language = file_elem.get("target-language", "")

    # =========================================================================
    # SEGMENT EXTRACTION
    # =========================================================================

    def _extract_all_segments(self) -> List[Dict[str, Any]]:
        segments = []

        # Trans-units inside groups
        for group in self.root.findall(".//x:group", self.NAMESPACES):
            group_id = group.get("id", "")
            for tu in group.findall("x:trans-unit", self.NAMESPACES):
                segment = self._extract_trans_unit(tu, group_id)
                if segment:
                    segments.append(segment)

        # Top-level trans-units not inside groups
        for tu in self.root.findall(".//x:body/x:trans-unit", self.NAMESPACES):
            segment = self._extract_trans_unit(tu, "")
            if segment:
                segments.append(segment)

        return segments

    def _extract_trans_unit(
        self,
        tu: etree._Element,
        group_id: str
    ) -> Optional[Dict[str, Any]]:
        tu_id = tu.get("id", "").strip()
        if not tu_id:
            return None

        translate = tu.get("translate", "yes").lower() != "no"

        source_elem = tu.find("x:source", self.NAMESPACES)
        if source_elem is None:
            logger.warning(f"Trans-unit {tu_id} has no source element")
            return None

        target_elem = tu.find("x:target", self.NAMESPACES)

        source_content = self._get_element_content(source_elem)
        target_content = self._get_element_content(target_elem) if target_elem is not None else ""
        if not self._has_meaningful_text(target_content):
            target_content = self._get_best_alt_trans_target_content(tu)

        source_tags = self._extract_tags(source_elem)
        target_tags = self._extract_tags(target_elem) if target_elem is not None else []

        state = ""
        state_qualifier = ""
        if target_elem is not None:
            state = target_elem.get("state", "")
            state_qualifier = target_elem.get("state-qualifier", "")

        locked = state == "signed-off"
        tm_percent = self._get_best_tm_percent(tu)
        status = self._derive_status(state, state_qualifier, tm_percent)

        return {
            "segment_id": tu_id,
            "group_id": group_id,
            "source_content": source_content,
            "target_content": target_content,
            "source_tags": source_tags,
            "target_tags": target_tags,
            "state": state,
            "state_qualifier": state_qualifier,
            "locked": locked,
            "tm_percent": tm_percent,
            "status": status,
            "translate": translate,
        }

    def _get_element_content(self, element: etree._Element) -> str:
        """Get the full inner content of an element as a string, preserving tags."""
        if element is None:
            return ""

        parts = []
        if element.text:
            parts.append(element.text)
        for child in element:
            parts.append(self._serialize_element(child))
        return ''.join(parts)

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
        Best-effort fallback to alt-trans target when main <target> is empty.
        """
        best_target = ""
        best_percent = -1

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

            candidate = self._get_element_content(target_elem)
            if not self._has_meaningful_text(candidate):
                continue

            percent = self._parse_match_quality(alt_trans.get("match-quality", "0%"))
            if percent >= best_percent:
                best_percent = percent
                best_target = candidate

        return best_target

    def _serialize_element(self, element: etree._Element) -> str:
        """Serialize a single element to string, including its tail text."""
        local_name = etree.QName(element).localname

        attrs = []
        for key, value in element.attrib.items():
            attr_name = etree.QName(key).localname if '{' in key else key
            attrs.append(f'{attr_name}="{value}"')
        attrs_str = ' ' + ' '.join(attrs) if attrs else ''

        inner_content = self._get_element_content(element)

        if inner_content or len(element) > 0:
            result = f'<{local_name}{attrs_str}>{inner_content}</{local_name}>'
        else:
            result = f'<{local_name}{attrs_str}/>'

        if element.tail:
            result += element.tail

        return result

    def _extract_tags(self, element: etree._Element) -> List[XtmTagEntry]:
        """Extract all inline tags from an element."""
        if element is None:
            return []

        tags = []
        position = 0

        def process_element(elem):
            nonlocal position
            for child in elem:
                local_name = etree.QName(child).localname
                tag_id = child.get("id", "")
                xid = child.get("xid")

                if local_name == "x":
                    attrs = []
                    for k, v in child.attrib.items():
                        attr_name = etree.QName(k).localname if '{' in k else k
                        attrs.append(f'{attr_name}="{v}"')
                    attrs_str = ' ' + ' '.join(attrs) if attrs else ''
                    tags.append(XtmTagEntry(
                        position=position,
                        tag_id=tag_id,
                        tag_type="placeholder",
                        original=f'<{local_name}{attrs_str}/>',
                        xid=xid,
                    ))
                    position += 1

                elif local_name == "g":
                    attrs = []
                    for k, v in child.attrib.items():
                        attr_name = etree.QName(k).localname if '{' in k else k
                        attrs.append(f'{attr_name}="{v}"')
                    attrs_str = ' ' + ' '.join(attrs) if attrs else ''
                    tags.append(XtmTagEntry(
                        position=position,
                        tag_id=tag_id,
                        tag_type="open",
                        original=f'<g{attrs_str}>',
                    ))
                    position += 1
                    process_element(child)
                    tags.append(XtmTagEntry(
                        position=position,
                        tag_id=tag_id,
                        tag_type="close",
                        original='</g>',
                    ))
                    position += 1

        process_element(element)
        return tags

    def _get_best_tm_percent(self, tu: etree._Element) -> int:
        """Get the best TM match percentage from alt-trans elements."""
        best_percent = 0
        for alt_trans in tu.findall("x:alt-trans", self.NAMESPACES):
            if alt_trans.get("extype", "") == "MACHINE-TRANSLATION":
                continue
            match_quality = alt_trans.get("match-quality", "0%")
            try:
                percent = int(match_quality.rstrip('%'))
                if percent > best_percent:
                    best_percent = percent
            except ValueError:
                pass
        return best_percent

    def _derive_status(self, state: str, state_qualifier: str, tm_percent: int) -> str:
        if state == "signed-off":
            return "Approved"
        if state_qualifier in self.STATE_QUALIFIER_MAP:
            return self.STATE_QUALIFIER_MAP[state_qualifier]
        if state == "translated":
            if tm_percent == 100:
                return "TM 100%"
            elif tm_percent > 0:
                return f"TM {tm_percent}%"
            return "Translated"
        if state == "needs-translation":
            return "Not Translated"
        if state == "needs-review-translation":
            return "Needs Review"
        return state or "Draft"

    # =========================================================================
    # WRITE-BACK OPERATIONS
    # =========================================================================

    def _update_element_content(self, element: etree._Element, new_content: str) -> None:
        """Update the content of an element while preserving its attributes."""
        saved_attribs = dict(element.attrib)

        element.text = None
        for child in list(element):
            element.remove(child)

        for key, value in saved_attribs.items():
            element.set(key, value)

        if not new_content:
            element.text = ""
        elif '<' in new_content and '>' in new_content:
            self._insert_xml_content(element, new_content)
        else:
            element.text = new_content

    def _insert_xml_content(self, parent: etree._Element, content: str) -> None:
        """Parse XML content and insert into parent element."""
        wrapper_xml = f'<_root xmlns="{self.NS_XLIFF}">{content}</_root>'
        try:
            temp_root = etree.fromstring(wrapper_xml.encode('utf-8'))
            parent.text = temp_root.text
            for child in temp_root:
                parent.append(child)
        except etree.XMLSyntaxError as e:
            logger.warning(f"Failed to parse content as XML, inserting as text: {e}")
            parent.text = content

    # =========================================================================
    # DATAFRAME CONVERSION
    # =========================================================================

    def _segments_to_dataframe(self, segments: List[Dict[str, Any]]) -> pd.DataFrame:
        if not segments:
            return pd.DataFrame(columns=[
                "Segment ID", "Group ID",
                "Original Source", "Original Target",
                "Source", "Target",
                "Source Tag Map", "Target Tag Map",
                "State", "State Qualifier",
                "Locked Status", "TM Percent", "Status", "Translate",
            ])

        records = []
        for seg in segments:
            records.append({
                "Segment ID": seg["segment_id"],
                "Group ID": seg["group_id"],
                "Original Source": seg["source_content"],
                "Original Target": seg["target_content"],
                # XTM tags are not simplified; Source/Target mirror the originals
                "Source": seg["source_content"],
                "Target": seg["target_content"],
                "Source Tag Map": seg["source_tags"],
                "Target Tag Map": seg["target_tags"],
                "State": seg["state"],
                "State Qualifier": seg["state_qualifier"],
                "Locked Status": "locked" if seg["locked"] else "unlocked",
                "TM Percent": seg["tm_percent"],
                "Status": seg["status"],
                "Translate": seg["translate"],
            })

        return pd.DataFrame(records)


# =============================================================================
# MODULE-LEVEL API (required by the processor router)
# =============================================================================

def parse_file(file_path: Union[str, Path]) -> pd.DataFrame:
    """
    Parse an XTM XLIFF file into a DataFrame.

    Returns DataFrame with columns:
        Segment ID, Group ID, Original Source, Original Target,
        Source, Target, Source Tag Map (List[XtmTagEntry]),
        Target Tag Map (List[XtmTagEntry]), State, State Qualifier,
        Locked Status, TM Percent, Status, Translate
    """
    handler = XtmXliffHandler()
    return handler.parse(file_path)


def create_original_target(
    df: pd.DataFrame,
    *,
    placeholder_col: str = "Target",
    tag_map_col: str = "Source Tag Map",
    output_col: str = "Original Target",
) -> pd.DataFrame:
    """
    Rebuild target content for write-back.

    XTM tags are not simplified, so this is a passthrough operation.
    Accepts tag maps as either List[XtmTagEntry] or List[dict] for
    compatibility when loading from JSON storage.
    """
    handler = XtmXliffHandler()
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
    """Write updated targets back to an XTM XLIFF file."""
    handler = XtmXliffHandler()
    handler.write(input_path, output_path, df, target_col=target_col)
