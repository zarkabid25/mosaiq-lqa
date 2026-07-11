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


def simplify_sdl_tags(segment):
    # Simplifying and mapping tags
    tag_map = []
    tag_counter = 1
    stack = []

    def replace_tag(match):
        nonlocal tag_counter
        original_tag = match.group(0)

        if original_tag.startswith("</"):  # Closing tag
            if stack:
                tag_num = stack.pop()
                simplified_tag = f"</{tag_num}>"
            else:
                # Handle mismatched closing tags
                simplified_tag = f"</{tag_counter}>"
                tag_counter += 1
        else:  # Opening tag
            simplified_tag = f"<{tag_counter}>"
            stack.append(tag_counter)
            tag_counter += 1

        tag_map.append({"key": simplified_tag, "value": original_tag})
        return simplified_tag

    # Replace both opening and closing tags in one pass
    simplified_segment = re.sub(r"<[^>]+>", replace_tag, segment)

    return simplified_segment, tag_map


def reconstruct_sdl_segment(simplified_segment, tag_map):
    # Reconstructing segments from simplified tags
    def replace_tag(match):
        simplified_tag = match.group(0)
        for tag in tag_map:
            if tag["key"] == simplified_tag:
                return tag["value"]
        return ""  # Remove the tag if it's not found in the tag_map

    # Replace the simplified tags with the original tags
    original_segment = re.sub(r"<\/?\d+>", replace_tag, simplified_segment)

    return original_segment


def create_original_target(
    df: pd.DataFrame,
    *,
    placeholder_col: str = "Target",
    output_col: str = "Original Target",
) -> pd.DataFrame:
    """
    Rebuild fully-tagged target strings from the simplified placeholders.
    """

    def _reconstruct(row: pd.Series) -> str:
        try:
            return reconstruct_sdl_segment(
                str(row[placeholder_col]) if pd.notna(row[placeholder_col]) else "",
                row["Source Tag Map"],
            )
        except Exception as exc:
            logging.error("SDL tag-rebuild failed at row %s – %s", row.name, exc)
            return str(row[placeholder_col]) if pd.notna(row[placeholder_col]) else ""

    new_df = df.copy()
    new_df[output_col] = new_df.apply(_reconstruct, axis=1)
    return new_df


def get_inner_sdl_xml_with_ns(element):
    """Get the inner XML of an element, preserving namespaces."""
    parts = []
    if element.text:
        parts.append(element.text)
    for child in element:
        tag = child.tag
        attrs = " ".join([f'{k}="{v}"' for k, v in child.attrib.items()])
        start_tag = f"<{tag} {attrs}>" if attrs else f"<{tag}>"
        end_tag = f"</{tag}>"
        parts.append(f"{start_tag}{get_inner_sdl_xml_with_ns(child)}{end_tag}")
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


def adjust_sdl_namespaces(segment):
    """Adjust namespaces to match the desired format."""
    segment = segment.replace("{urn:oasis:names:tc:xliff:document:1.2}", "")
    segment = segment.replace("{http://sdl.com/FileTypes/SdlXliff/1.0}", "sdl:")
    return segment


def _has_meaningful_text(raw: str) -> bool:
    if not raw:
        return False
    text_only = re.sub(r"<[^>]+>", "", raw)
    return bool(text_only.strip())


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


def _best_alt_trans_target_for_segment(
    trans_unit: ET.Element, namespaces: dict[str, str], seg_no: str
) -> str:
    """
    Best-effort fallback target from <alt-trans> when <target>/<mrk> is empty.
    """
    best_target = ""
    best_score = -1

    alt_nodes = trans_unit.findall(".//ns:alt-trans", namespaces) or trans_unit.findall(".//alt-trans")
    for alt in alt_nodes:
        extype = (alt.get("extype", "") or "").lower()
        if "machine" in extype and "translation" in extype:
            continue

        score = _parse_match_quality(alt.get("match-quality", "0"))
        candidate_nodes = alt.findall('.//ns:target//ns:mrk[@mtype="seg"]', namespaces)
        if not candidate_nodes:
            candidate_nodes = alt.findall('.//target//mrk[@mtype="seg"]')
        if not candidate_nodes:
            tnode = alt.find(".//ns:target", namespaces=namespaces)
            if tnode is None:
                tnode = alt.find(".//target")
            candidate_nodes = [tnode] if tnode is not None else []

        for node in candidate_nodes:
            node_id = node.get("mid", "") or node.get("id", "")
            if node_id and seg_no and node_id != seg_no:
                continue
            candidate = get_inner_sdl_xml_with_ns(node)
            if not _has_meaningful_text(candidate):
                continue
            if score >= best_score:
                best_score = score
                best_target = candidate

    return best_target


def extract_sdl_segments(
    trans_unit: ET.Element, namespaces: dict[str, str]
) -> list[dict]:
    """Return a list of rows (dicts) for *one* <trans-unit>."""

    src_nodes = trans_unit.findall('.//ns:seg-source//ns:mrk[@mtype="seg"]', namespaces)
    trg_nodes = trans_unit.findall('.//ns:target//ns:mrk[@mtype="seg"]', namespaces)
    seg_defs = trans_unit.findall(".//sdl:seg-defs//sdl:seg", namespaces)

    rows = []
    tu_id = trans_unit.get("id", "").strip()  # GUID-ish

    for src, trg, seg_def in zip(src_nodes, trg_nodes, seg_defs, strict=False):
        # ▲ strict=False avoids StopIteration if counts diverge

        seg_no = seg_def.get("id", "").strip() or "0"
        seg_id = f"{tu_id}:{seg_no}"  # **new unique Segment ID**

        src_text = get_inner_sdl_xml_with_ns(src) if src is not None else ""
        trg_text = get_inner_sdl_xml_with_ns(trg) if trg is not None else ""
        if not _has_meaningful_text(trg_text):
            trg_text = _best_alt_trans_target_for_segment(trans_unit, namespaces, seg_no)

        src_text = adjust_sdl_namespaces(src_text)
        trg_text = adjust_sdl_namespaces(trg_text)

        status = seg_def.get("locked", "unlocked")
        tm_percent = seg_def.get("percent", "0")

        simp_src, src_map = simplify_sdl_tags(src_text)
        simp_trg, trg_map = simplify_sdl_tags(trg_text)

        rows.append(
            {
                "Segment ID": seg_id,  # ← required by pipeline
                "Original Source": src_text,
                "Original Target": trg_text,
                "Source": simp_src,
                "Source Tag Map": src_map,
                "Target": simp_trg,
                "Target Tag Map": trg_map,
                "Locked Status": status,
                "TM Percent": tm_percent,
            }
        )
    return rows


def parse_file(file_path):
    """Parse a `.sdlxliff` (or Matecat-style XLIFF with `<seg-source>`/`<mrk mtype="seg">`).

    Delegates to the v2 `GenericFileParser`, which handles both:
      - True SDL Trados files with `<sdl:seg-defs>` blocks per trans-unit
      - Matecat / generic XLIFF files using the same `<mrk mtype="seg">`
        segmentation but without the SDL namespace

    The legacy v1 parser at `extract_sdl_segments` required `<sdl:seg-defs>` and
    silently produced 0 rows on Matecat files. v2's `_sdl_split_mrk_segments`
    splits by `<mrk mid="N">` directly and falls back to the inner XML when
    the mrk segmentation is absent.
    """
    try:
        from apps.lqa.processors.v2.generic_parser import GenericFileParser
        parser = GenericFileParser(str(file_path), file_type="sdlxliff")
        df = parser.parse()
        logging.info(f"Successfully parsed {file_path} via v2 GenericFileParser")
        return df
    except Exception as e:
        logging.error(f"Error parsing SDLXLIFF file {file_path}: {e}")
        return pd.DataFrame()


def insert_updated_targets(
    input_path: str | Path, output_path: str | Path, df: pd.DataFrame, **kwargs
) -> None:
    """
    Overwrite <target><mrk mtype="seg">…</mrk></target> blocks with
    df['Original Target'] selected by *Segment ID*.
    """

    parser = ET.XMLParser(strip_cdata=False, remove_blank_text=False, huge_tree=True)
    tree = ET.parse(str(input_path), parser)
    root = tree.getroot()

    NS = {
        "ns": "urn:oasis:names:tc:xliff:document:1.2",
        "sdl": "http://sdl.com/FileTypes/SdlXliff/1.0",
    }
    ET.register_namespace("sdl", NS["sdl"])

    # -------- lookup dataframe by Segment ID --------
    df_map = df.set_index("Segment ID")

    updated = skipped = 0
    for tu in root.findall(".//ns:trans-unit", NS):
        tu_id = tu.get("id", "").strip()

        for seg_def in tu.findall(".//sdl:seg-defs//sdl:seg", NS):
            seg_no = seg_def.get("id", "").strip() or "0"
            seg_id = f"{tu_id}:{seg_no}"

            if seg_id not in df_map.index:
                continue

            row = df_map.loc[seg_id]
            new_target = str(row["Original Target"])

            # locate the corresponding mrk (same seg id)
            mrk_xpath = f'.//ns:target//ns:mrk[@mtype="seg"][@mid="{seg_no}"]'
            mrk_elem = tu.find(mrk_xpath, NS)
            if mrk_elem is None:
                skipped += 1
                continue

            # clear existing content
            mrk_elem.clear()

            if "<" in new_target and ">" in new_target:
                # contains markup; parse into children
                try:
                    tmp_root = ET.fromstring(f"<root>{new_target}</root>")
                    mrk_elem.text = tmp_root.text
                    for child in tmp_root:
                        mrk_elem.append(child)
                except ET.XMLSyntaxError:
                    mrk_elem.text = new_target
            else:
                mrk_elem.text = new_target

            updated += 1

    logging.info("Updated %d segments, skipped %d", updated, skipped)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    tree.write(
        str(output_path), encoding="utf-8", xml_declaration=True, pretty_print=False
    )
