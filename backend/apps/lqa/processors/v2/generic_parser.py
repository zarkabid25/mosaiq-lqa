"""
GenericFileParser — single entry point for v2 file parsing.

One class, one dispatch table, one contract. Adding a new format means adding
one private method and one registry entry. Never returns an empty DataFrame
to signal failure; always raises a typed exception from file_helpers.

Usage:
    parser = GenericFileParser("/tmp/translation.xlsx", source_column="Source")
    parser.validate()                   # raises on corruption
    headers = parser.extract_headers()  # wizard probe
    df = parser.parse()                 # full parse (v1-compatible DataFrame)
    parser.write_back(out_path, df)     # download flow
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

import pandas as pd
from lxml import etree as ET
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .file_helpers import (
    CorruptFileError,
    UnsupportedFormatError,
    ValidationError,
    best_alt_trans_target,
    detect_format,
    detect_xliff_version,
    ensure_canonical_columns,
    extract_target_id,
    first_element,
    generate_sequential_ids,
    get_inner_xml_with_ns,
    has_meaningful_text,
    load_xml,
    parse_match_quality,
    reconstruct_from_tag_map,
    resolve_column,
    simplify_numeric_tags,
    sniff_encoding,
    validate_file,
)

logger = logging.getLogger(__name__)


NSMAP_12 = {"ns": "urn:oasis:names:tc:xliff:document:1.2"}
NSMAP_20 = {"xliff": "urn:oasis:names:tc:xliff:document:2.0"}
MQ_NS = "MQXliff"
MQ_NSMAP = {"ns": "urn:oasis:names:tc:xliff:document:1.2", "mq": MQ_NS}
SDL_NS = "http://sdl.com/FileTypes/SdlXliff/1.0"
SDL_NSMAP = {"ns": "urn:oasis:names:tc:xliff:document:1.2", "sdl": SDL_NS}


class GenericFileParser:
    """Facade over format-specific parse/extract/write logic.

    Dispatch is via an instance-level dict of method references — no if/elif
    chain, no external registry package.
    """

    CAPABILITIES: Dict[str, Dict[str, bool]] = {
        "csv": {
            "supports_sheets": False,
            "supports_column_selection": True,
            "supports_encoding": True,
            "supports_hidden_rows": False,
            "supports_tag_reconstruction": False,
        },
        "xlsx": {
            "supports_sheets": True,
            "supports_column_selection": True,
            "supports_encoding": False,
            "supports_hidden_rows": True,
            "supports_tag_reconstruction": False,
        },
        "xliff": {
            "supports_sheets": False,
            "supports_column_selection": False,
            "supports_encoding": False,
            "supports_hidden_rows": False,
            "supports_tag_reconstruction": True,
        },
        "mqxliff": {
            "supports_sheets": False,
            "supports_column_selection": False,
            "supports_encoding": False,
            "supports_hidden_rows": False,
            "supports_tag_reconstruction": True,
        },
        "sdlxliff": {
            "supports_sheets": False,
            "supports_column_selection": False,
            "supports_encoding": False,
            "supports_hidden_rows": False,
            "supports_tag_reconstruction": True,
        },
        "json": {
            "supports_sheets": False,
            "supports_column_selection": False,
            "supports_encoding": False,
            "supports_hidden_rows": False,
            "supports_tag_reconstruction": False,
        },
    }

    def __init__(
        self,
        path: Union[str, Path],
        *,
        file_type: Optional[str] = None,
        source_column: str = "Source",
        target_column: str = "Target",
        sheet_name: Union[str, int] = 0,
        encoding: Optional[str] = None,
        include_hidden: bool = True,
        delimiter: Optional[str] = None,
        placeholder_col: str = "Original Target",
    ):
        self.path = Path(path)
        self.file_type = file_type or detect_format(self.path)
        self.source_column = source_column
        self.target_column = target_column
        self.sheet_name = sheet_name
        self.encoding = encoding
        self.include_hidden = include_hidden
        self.delimiter = delimiter
        self.placeholder_col = placeholder_col

        self._parse_dispatch: Dict[str, Callable[[], pd.DataFrame]] = {
            "csv": self._parse_csv,
            "xlsx": self._parse_xlsx,
            "xliff": self._parse_xliff,
            "mqxliff": self._parse_mqxliff,
            "sdlxliff": self._parse_sdlxliff,
            "json": self._parse_json,
        }
        self._headers_dispatch: Dict[str, Callable[[], Dict[str, Any]]] = {
            "csv": self._headers_csv,
            "xlsx": self._headers_xlsx,
            "xliff": self._headers_xliff,
            "mqxliff": self._headers_xliff,
            "sdlxliff": self._headers_sdlxliff,
            "json": self._headers_json,
        }
        self._write_dispatch: Dict[str, Callable[[Path, pd.DataFrame], None]] = {
            "csv": self._write_csv,
            "xlsx": self._write_xlsx,
            "xliff": self._write_xliff,
            "mqxliff": self._write_xliff,
            "sdlxliff": self._write_xliff,
        }

    # ------------------------------------------------------------------ #
    # Public API                                                         #
    # ------------------------------------------------------------------ #

    def validate(self) -> None:
        """Raise on corruption or invalid format. Side-effect free otherwise."""
        validate_file(self.path)

    def extract_headers(self) -> Dict[str, Any]:
        """Lightweight header probe used by the v2 bulk-upload response."""
        self.validate()
        handler = self._headers_dispatch.get(self.file_type)
        if not handler:
            raise UnsupportedFormatError(f"No handler for {self.file_type!r}")
        result = handler()
        result["format"] = self.file_type
        result["capabilities"] = self.CAPABILITIES.get(self.file_type, {})
        return result

    def parse(self) -> pd.DataFrame:
        """Full parse. Returns DataFrame with canonical columns; never empty on failure."""
        self.validate()
        handler = self._parse_dispatch.get(self.file_type)
        if not handler:
            raise UnsupportedFormatError(f"No handler for {self.file_type!r}")
        df = handler()
        if df is None or df.empty:
            raise ValidationError(
                "File parsed but contained zero usable segments",
                details={"path": str(self.path), "format": self.file_type},
            )
        return ensure_canonical_columns(df)

    def write_back(self, output_path: Union[str, Path], df: pd.DataFrame) -> None:
        """Write *df* back to *output_path*, preserving the source-format structure."""
        handler = self._write_dispatch.get(self.file_type)
        if not handler:
            raise UnsupportedFormatError(f"No handler for {self.file_type!r}")
        handler(Path(output_path), df)

    @classmethod
    def supported_formats(cls) -> List[str]:
        return sorted(cls.CAPABILITIES.keys())

    # ================================================================== #
    # CSV / TSV                                                          #
    # ================================================================== #

    def _effective_delimiter(self) -> str:
        if self.delimiter:
            return self.delimiter
        return "\t" if self.path.suffix.lower() == ".tsv" else ","

    def _effective_encoding(self) -> str:
        return self.encoding or sniff_encoding(self.path)

    def _parse_csv(self) -> pd.DataFrame:
        delimiter = self._effective_delimiter()
        encoding = self._effective_encoding()
        try:
            df_raw = pd.read_csv(self.path, delimiter=delimiter, encoding=encoding, dtype=str)
        except UnicodeDecodeError as exc:
            raise CorruptFileError(
                f"Cannot decode file as {encoding!r}: {exc}",
                details={"encoding": encoding, "delimiter": delimiter},
            ) from exc
        except pd.errors.ParserError as exc:
            raise CorruptFileError(
                f"Malformed CSV: {exc}",
                details={"encoding": encoding, "delimiter": delimiter},
            ) from exc
        except pd.errors.EmptyDataError as exc:
            raise CorruptFileError("CSV has no data", details={"path": str(self.path)}) from exc

        if df_raw.empty:
            raise ValidationError("CSV has headers but no rows", details={"path": str(self.path)})

        src_col = resolve_column(df_raw.columns, self.source_column)
        trg_col = resolve_column(df_raw.columns, self.target_column)

        df = df_raw[[src_col, trg_col]].copy()
        df.rename(columns={src_col: "Source", trg_col: "Target"}, inplace=True)
        df.insert(0, "Segment ID", generate_sequential_ids(len(df)))
        df["Original Source"] = df["Source"]
        df["Original Target"] = df["Target"]
        logger.info("CSV parsed: %d rows from %s", len(df), self.path)
        return df

    def _headers_csv(self) -> Dict[str, Any]:
        delimiter = self._effective_delimiter()
        encoding = self._effective_encoding()
        try:
            df_head = pd.read_csv(self.path, delimiter=delimiter, encoding=encoding, nrows=0)
        except UnicodeDecodeError as exc:
            raise CorruptFileError(f"Cannot decode file as {encoding!r}: {exc}") from exc
        except pd.errors.ParserError as exc:
            raise CorruptFileError(f"Malformed CSV: {exc}") from exc

        row_count = 0
        with self.path.open("rb") as fh:
            for _ in fh:
                row_count += 1

        return {
            "encoding": encoding,
            "delimiter": delimiter,
            "columns": list(df_head.columns),
            "segment_count": max(0, row_count - 1),
        }

    def _write_csv(self, output_path: Path, df: pd.DataFrame) -> None:
        delimiter = self._effective_delimiter()
        encoding = self._effective_encoding()
        original = pd.read_csv(self.path, delimiter=delimiter, encoding=encoding, dtype=str)
        placeholder = self.placeholder_col if self.placeholder_col in df.columns else "Target"
        if self.target_column in original.columns and placeholder in df.columns:
            original[self.target_column] = df[placeholder].values
        output_path.parent.mkdir(parents=True, exist_ok=True)
        original.to_csv(output_path, sep=delimiter, encoding=encoding, index=False)
        logger.info("CSV write-back -> %s", output_path)

    # ================================================================== #
    # XLSX / XLS                                                         #
    # ================================================================== #

    def _parse_xlsx(self) -> pd.DataFrame:
        try:
            df_raw = pd.read_excel(self.path, sheet_name=self.sheet_name, dtype=str)
        except InvalidFileException as exc:
            raise CorruptFileError(f"Invalid Excel file: {exc}") from exc
        except ValueError as exc:
            raise ValidationError(str(exc), details={"sheet_name": self.sheet_name}) from exc

        if df_raw.empty:
            raise ValidationError("Sheet has headers but no rows", details={"path": str(self.path)})

        src_col = resolve_column(df_raw.columns, self.source_column)
        trg_col = resolve_column(df_raw.columns, self.target_column)

        df = df_raw[[src_col, trg_col]].copy()
        df.rename(columns={src_col: "Source", trg_col: "Target"}, inplace=True)

        if not self.include_hidden:
            df = self._drop_hidden_rows(df)

        df.insert(0, "Segment ID", generate_sequential_ids(len(df)))
        df["Original Source"] = df["Source"]
        df["Original Target"] = df["Target"]
        logger.info("XLSX parsed: %d rows from %s", len(df), self.path)
        return df

    def _drop_hidden_rows(self, df: pd.DataFrame) -> pd.DataFrame:
        try:
            wb = load_workbook(self.path, read_only=True)
        except InvalidFileException as exc:
            raise CorruptFileError(f"Invalid xlsx when loading for hidden-row check: {exc}") from exc
        ws_name = (
            wb.sheetnames[self.sheet_name] if isinstance(self.sheet_name, int) else self.sheet_name
        )
        ws = wb[ws_name]
        keep: List[bool] = []
        for idx, _ in enumerate(ws.iter_rows(values_only=True), start=1):
            if idx == 1:
                continue
            row_dim = ws.row_dimensions.get(idx)
            keep.append(not (row_dim and row_dim.hidden))
        wb.close()
        return df[keep].reset_index(drop=True)

    def _headers_xlsx(self) -> Dict[str, Any]:
        try:
            wb = load_workbook(self.path, read_only=True, data_only=True)
        except InvalidFileException as exc:
            raise CorruptFileError(f"Invalid xlsx file: {exc}") from exc

        sheets: Dict[str, Dict[str, Any]] = {}
        try:
            for name in wb.sheetnames:
                try:
                    df_head = pd.read_excel(self.path, sheet_name=name, nrows=0)
                    total = sum(1 for _ in wb[name].iter_rows(values_only=True))
                    sheets[name] = {
                        "columns": list(df_head.columns),
                        "segment_count": max(0, total - 1),
                    }
                except Exception as exc:
                    # Fix v1's silent per-sheet failure.
                    raise CorruptFileError(
                        f"Failed to read sheet {name!r}: {exc}",
                        details={"sheet_name": name},
                    ) from exc
        finally:
            wb.close()
        return {"sheets": sheets, "sheet_names": list(sheets.keys())}

    def _write_xlsx(self, output_path: Path, df: pd.DataFrame) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.path, output_path)
        wb = load_workbook(output_path)
        ws_name = (
            wb.sheetnames[self.sheet_name] if isinstance(self.sheet_name, int) else self.sheet_name
        )
        ws = wb[ws_name]

        header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=False))
        col_idx = next(
            (c.column for c in header_row if str(c.value).strip() == self.target_column),
            None,
        )
        if col_idx is None:
            raise ValidationError(
                f"Column {self.target_column!r} not found in sheet {ws.title!r}",
                details={"available": [str(c.value) for c in header_row]},
            )

        placeholder = self.placeholder_col if self.placeholder_col in df.columns else "Target"
        updated, skipped = 0, 0
        for _, row in df.iterrows():
            try:
                seg_id = int(row["Segment ID"])
            except (ValueError, KeyError, TypeError):
                skipped += 1
                continue
            ws.cell(row=seg_id + 1, column=col_idx, value=row.get(placeholder, ""))
            updated += 1
        wb.save(output_path)
        logger.info("XLSX write-back: %d updated, %d skipped -> %s", updated, skipped, output_path)

    # ================================================================== #
    # Shared XLIFF header probe (used by all xliff variants)             #
    # ================================================================== #

    def _headers_xliff(self) -> Dict[str, Any]:
        """Light-touch probe: count segments + detect src/tgt language, no full parse.

        Pure-placeholder trans-units (no text in either side after tag-strip) are
        excluded from `segment_count` so the UI matches the actual reviewable
        row count produced by `_parse_xliff`.
        """
        tree = load_xml(self.path)
        root = tree.getroot()
        version = detect_xliff_version(root)

        segment_count = 0
        if version == "2.0":
            units = root.findall(".//xliff:unit", namespaces=NSMAP_20) or root.findall(".//unit")
            # Count per <segment> (one reviewable row each), mirroring _parse_xliff.
            for u in units:
                for _seg_id, seg_el in self._iter_unit_segments_20(u):
                    src_el = first_element(
                        seg_el.find(".//xliff:source", namespaces=NSMAP_20), seg_el.find(".//source")
                    )
                    tgt_el = first_element(
                        seg_el.find(".//xliff:target", namespaces=NSMAP_20), seg_el.find(".//target")
                    )
                    src_raw = get_inner_xml_with_ns(src_el) if src_el is not None else ""
                    tgt_raw = get_inner_xml_with_ns(tgt_el) if tgt_el is not None else ""
                    if has_meaningful_text(src_raw) or has_meaningful_text(tgt_raw):
                        segment_count += 1
        else:
            units = root.findall(".//ns:trans-unit", namespaces=NSMAP_12) or root.findall(".//trans-unit")
            for u in units:
                src_el = first_element(
                    u.find(".//ns:source", namespaces=NSMAP_12), u.find(".//source")
                )
                tgt_el = first_element(
                    u.find(".//ns:target", namespaces=NSMAP_12), u.find(".//target")
                )
                src_raw = get_inner_xml_with_ns(src_el) if src_el is not None else ""
                tgt_raw = get_inner_xml_with_ns(tgt_el) if tgt_el is not None else ""
                if has_meaningful_text(src_raw) or has_meaningful_text(tgt_raw):
                    segment_count += 1

        file_el = first_element(
            root.find(".//ns:file", namespaces=NSMAP_12),
            root.find(".//file"),
        )
        src_lang = tgt_lang = ""
        if file_el is not None:
            src_lang = file_el.get("source-language") or file_el.get("srcLang") or ""
            tgt_lang = file_el.get("target-language") or file_el.get("trgLang") or ""
        # XLIFF 2.0 puts srcLang/trgLang on the root <xliff>, not on <file>.
        # Fall back to root so language detection works for both versions.
        if not src_lang:
            src_lang = root.get("srcLang") or root.get("source-language") or ""
        if not tgt_lang:
            tgt_lang = root.get("trgLang") or root.get("target-language") or ""

        result: Dict[str, Any] = {
            "xliff_version": version,
            "segment_count": segment_count,
            "source_language": src_lang,
            "target_language": tgt_lang,
        }
        book_meta = self._extract_book_metadata(root, version)
        if book_meta:
            result["book_metadata"] = book_meta
        return result

    def _extract_book_metadata(
        self, root, version: str
    ) -> Optional[Dict[str, Dict[str, str]]]:
        """Pull title / subtitle / description from a `<group id="metadata">`.

        The mqm_books pipeline emits book-level metadata at the top of the
        XLIFF as a dedicated group:

            <group id="metadata">
              <unit id="title"><segment><source>...</source><target>...</target></segment></unit>
              <unit id="subtitle">...</unit>
              <unit id="description">...</unit>
            </group>

        XLIFF 2.0 uses ``<unit><segment>`` ; 1.2 uses ``<trans-unit>`` with
        direct ``<source>``/``<target>``. Returns None for files without the
        metadata group (most non-book files) so the header probe stays clean.
        """
        if version == "2.0":
            nsmap, prefix, unit_tag = NSMAP_20, "xliff", "unit"
        else:
            nsmap, prefix, unit_tag = NSMAP_12, "ns", "trans-unit"

        out: Dict[str, Dict[str, str]] = {}
        for field in ("title", "subtitle", "description"):
            unit = root.find(
                f".//{prefix}:group[@id='metadata']/{prefix}:{unit_tag}[@id='{field}']",
                namespaces=nsmap,
            )
            if unit is None:
                unit = root.find(f".//group[@id='metadata']/{unit_tag}[@id='{field}']")
            if unit is None:
                continue
            # lxml elements with no children are falsy, so `or` would
            # discard a real <source>text</source> match. Use `is None`.
            src_el = unit.find(f".//{prefix}:source", namespaces=nsmap)
            if src_el is None:
                src_el = unit.find(".//source")
            tgt_el = unit.find(f".//{prefix}:target", namespaces=nsmap)
            if tgt_el is None:
                tgt_el = unit.find(".//target")
            src_txt = "".join(src_el.itertext()).strip() if src_el is not None else ""
            tgt_txt = "".join(tgt_el.itertext()).strip() if tgt_el is not None else ""
            out[field] = {"source": src_txt, "target": tgt_txt}
        return out or None

    def _headers_sdlxliff(self) -> Dict[str, Any]:
        """SDL-aware probe: count `<mrk mtype="seg">` segments, not trans-units.

        Each SDL `<trans-unit>` can split into many segments via `<mrk mid="N">`;
        counting trans-units understates the actual reviewable count. Falls back
        to a single-segment count for trans-units without mrk segmentation. Pure
        placeholder units are excluded so the count matches `_parse_sdlxliff`.
        """
        tree = load_xml(self.path)
        root = tree.getroot()
        version = detect_xliff_version(root)

        tus = root.findall(".//ns:trans-unit", namespaces=SDL_NSMAP) or root.findall(".//trans-unit")
        segment_count = 0
        for tu in tus:
            seg_source_el = first_element(
                tu.find(".//ns:seg-source", namespaces=SDL_NSMAP),
                tu.find("seg-source"),
            )
            source_el = first_element(
                tu.find(".//ns:source", namespaces=SDL_NSMAP), tu.find("source")
            )
            target_el = first_element(
                tu.find(".//ns:target", namespaces=SDL_NSMAP), tu.find("target")
            )
            src_segments = self._sdl_split_mrk_segments(seg_source_el, SDL_NSMAP) or self._sdl_split_mrk_segments(source_el, SDL_NSMAP)
            trg_segments = self._sdl_split_mrk_segments(target_el, SDL_NSMAP)

            if src_segments:
                for mid, src_raw in src_segments.items():
                    trg_raw = trg_segments.get(mid, "")
                    if has_meaningful_text(src_raw) or has_meaningful_text(trg_raw):
                        segment_count += 1
            else:
                src_raw = get_inner_xml_with_ns(source_el) if source_el is not None else ""
                trg_raw = get_inner_xml_with_ns(target_el) if target_el is not None else ""
                if has_meaningful_text(src_raw) or has_meaningful_text(trg_raw):
                    segment_count += 1

        file_el = first_element(
            root.find(".//ns:file", namespaces=NSMAP_12),
            root.find(".//file"),
        )
        src_lang = tgt_lang = ""
        if file_el is not None:
            src_lang = file_el.get("source-language") or file_el.get("srcLang") or ""
            tgt_lang = file_el.get("target-language") or file_el.get("trgLang") or ""

        return {
            "xliff_version": version,
            "segment_count": segment_count,
            "source_language": src_lang,
            "target_language": tgt_lang,
        }

    # ================================================================== #
    # Standard XLIFF 1.2 / 2.0                                           #
    # ================================================================== #

    def _parse_xliff(self) -> pd.DataFrame:
        tree = load_xml(self.path)
        root = tree.getroot()
        version = detect_xliff_version(root)
        rows: List[dict] = []

        if version == "2.0":
            units = root.findall(".//xliff:unit", namespaces=NSMAP_20) or root.findall(".//unit")
            for unit in units:
                # XLIFF 2.0 allows many <segment> per <unit> (sentence
                # segmentation). Emit one row PER segment — not per unit, which
                # would drop every segment after the first.
                for seg_id, seg_el in self._iter_unit_segments_20(unit):
                    row = self._xliff_segment_to_row_20(unit, seg_id, seg_el)
                    if self._row_has_meaningful_text(row):
                        rows.append(row)
        else:
            tus = root.findall(".//ns:trans-unit", namespaces=NSMAP_12) or root.findall(".//trans-unit")
            for tu in tus:
                row = self._xliff_unit_to_row_12(tu)
                if self._row_has_meaningful_text(row):
                    rows.append(row)

        return pd.DataFrame(rows)

    @staticmethod
    def _row_has_meaningful_text(row: dict) -> bool:
        """True when either Original Source or Original Target has non-whitespace
        text after stripping inline XML tags. Pure-placeholder trans-units
        (`<x id="0"/><x id="1"/>...`) and double-empty rows get filtered.
        """
        return has_meaningful_text(row.get("Original Source", "")) or has_meaningful_text(
            row.get("Original Target", "")
        )

    def _xliff_unit_to_row_12(self, tu: ET._Element) -> dict:
        seg_id = (tu.attrib.get("id") or "").strip()
        source_el = first_element(
            tu.find(".//ns:source", namespaces=NSMAP_12), tu.find("source")
        )
        target_el = first_element(
            tu.find(".//ns:target", namespaces=NSMAP_12), tu.find("target")
        )
        source_raw = get_inner_xml_with_ns(source_el)
        target_raw = get_inner_xml_with_ns(target_el)
        if not has_meaningful_text(target_raw):
            target_raw = best_alt_trans_target(tu, NSMAP_12, "ns")

        source_simple, source_map = simplify_numeric_tags(source_raw)
        target_simple, target_map = simplify_numeric_tags(target_raw)

        return {
            "Segment ID": seg_id,
            "Original Source": source_raw,
            "Original Target": target_raw,
            "Source": source_simple,
            "Source Tag Map": source_map,
            "Target": target_simple,
            "Target Tag Map": target_map,
            "Locked Status": tu.attrib.get("approved", "no"),
            "TM Percent": parse_match_quality(tu.attrib.get("match-quality", "0")),
        }

    @staticmethod
    def _unit_segments_20(unit: ET._Element) -> List[ET._Element]:
        """All ``<segment>`` elements inside a 2.0 ``<unit>`` in document order
        (namespaced or not). ``<ignorable>`` (inter-segment whitespace) is
        excluded — only ``<segment>`` carries translatable content."""
        return (
            unit.findall(".//xliff:segment", namespaces=NSMAP_20)
            or unit.findall(".//segment")
        )

    def _iter_unit_segments_20(self, unit: ET._Element):
        """Yield ``(segment_id, element)`` for each ``<segment>`` in a 2.0 unit.

        Segment IDs are stable and reversible so write-back can target the exact
        ``<segment>``:
          - single-segment unit -> ``<unit id>``          (back-compat)
          - multi-segment unit  -> ``<unit id>#<index>``   (0-based position)

        The index is the position in the FULL segment list, so parse and
        write-back stay aligned even when empty segments are filtered out of the
        parsed rows. Units with no ``<segment>`` fall back to unit-level
        source/target (some tools omit ``<segment>``)."""
        unit_id = (unit.attrib.get("id") or "").strip()
        segments = self._unit_segments_20(unit)
        if not segments:
            yield unit_id, unit
            return
        multi = len(segments) > 1
        for i, seg in enumerate(segments):
            yield (f"{unit_id}#{i}" if multi else unit_id), seg

    def _xliff_segment_to_row_20(
        self, unit: ET._Element, seg_id: str, seg_el: ET._Element
    ) -> dict:
        source_el = first_element(
            seg_el.find(".//xliff:source", namespaces=NSMAP_20),
            seg_el.find(".//source"),
        )
        target_el = first_element(
            seg_el.find(".//xliff:target", namespaces=NSMAP_20),
            seg_el.find(".//target"),
        )

        source_raw = get_inner_xml_with_ns(source_el)
        target_raw = get_inner_xml_with_ns(target_el)
        if not has_meaningful_text(target_raw):
            target_raw = best_alt_trans_target(unit, NSMAP_20, "xliff")

        source_simple, source_map = simplify_numeric_tags(source_raw)
        target_simple, target_map = simplify_numeric_tags(target_raw)

        # `state` lives on the <segment> in 2.0; fall back to the unit.
        state = (
            (seg_el.attrib.get("state") if seg_el is not unit else None)
            or unit.attrib.get("state", "new")
        )
        return {
            "Segment ID": seg_id,
            "Original Source": source_raw,
            "Original Target": target_raw,
            "Source": source_simple,
            "Source Tag Map": source_map,
            "Target": target_simple,
            "Target Tag Map": target_map,
            "Locked Status": state,
            "State": state,
            "TM Percent": parse_match_quality(unit.attrib.get("match-quality", "0")),
        }

    # ================================================================== #
    # MQXLIFF (memoQ / Memsource)                                        #
    # ================================================================== #

    def _parse_mqxliff(self) -> pd.DataFrame:
        tree = load_xml(self.path)
        root = tree.getroot()
        rows: List[dict] = []
        tus = root.findall(".//ns:trans-unit", namespaces=MQ_NSMAP) or root.findall(".//trans-unit")
        mq_locked = f"{{{MQ_NS}}}locked"
        mq_percent = f"{{{MQ_NS}}}percent"
        mq_status = f"{{{MQ_NS}}}status"

        for tu in tus:
            seg_id = (tu.attrib.get("id") or "").strip()
            source_el = first_element(
                tu.find(".//ns:source", namespaces=MQ_NSMAP), tu.find("source")
            )
            target_el = first_element(
                tu.find(".//ns:target", namespaces=MQ_NSMAP), tu.find("target")
            )
            source_raw = get_inner_xml_with_ns(source_el)
            target_raw = get_inner_xml_with_ns(target_el)
            if not has_meaningful_text(target_raw):
                target_raw = best_alt_trans_target(tu, MQ_NSMAP, "ns")
            if not (has_meaningful_text(source_raw) or has_meaningful_text(target_raw)):
                continue

            source_simple, source_map = simplify_numeric_tags(source_raw)
            target_simple, target_map = simplify_numeric_tags(target_raw)

            locked_val = tu.attrib.get(mq_locked, tu.attrib.get("locked", ""))
            percent_val = tu.attrib.get(mq_percent, tu.attrib.get("match-quality", "0"))
            status_val = tu.attrib.get(mq_status, "")
            tm_percent = parse_match_quality(percent_val)

            origin = ""
            if tm_percent == 100:
                origin = "tm"
            elif tm_percent > 0:
                origin = "fuzzy"

            rows.append(
                {
                    "Segment ID": seg_id,
                    "Original Source": source_raw,
                    "Original Target": target_raw,
                    "Source": source_simple,
                    "Source Tag Map": source_map,
                    "Target": target_simple,
                    "Target Tag Map": target_map,
                    "Locked Status": "yes" if str(locked_val).lower() in ("true", "locked", "1", "yes") else "no",
                    "TM Percent": tm_percent,
                    "Status": status_val,
                    "Origin": origin,
                }
            )
        return pd.DataFrame(rows)

    # ================================================================== #
    # SDLXLIFF (SDL Trados)                                              #
    # ================================================================== #

    def _parse_sdlxliff(self) -> pd.DataFrame:
        tree = load_xml(self.path)
        root = tree.getroot()
        rows: List[dict] = []
        tus = root.findall(".//ns:trans-unit", namespaces=SDL_NSMAP) or root.findall(".//trans-unit")

        for tu in tus:
            tu_id = (tu.attrib.get("id") or "").strip()
            # SDL stores per-segment metadata in <seg-defs><seg id="..."/></seg-defs>
            seg_defs = {}
            for seg in tu.findall(".//sdl:seg-defs/sdl:seg", namespaces=SDL_NSMAP):
                seg_defs[seg.attrib.get("id", "")] = {
                    "locked": seg.attrib.get("locked", ""),
                    "percent": seg.attrib.get("percent", "0"),
                    "conf": seg.attrib.get("conf", ""),
                }

            # Per SDL / Matecat convention, <seg-source> carries the per-segment
            # <mrk mtype="seg" mid="N"> markers while <source> is the unsegmented
            # raw text. Prefer seg-source for splitting; fall back to source.
            seg_source_el = first_element(
                tu.find(".//ns:seg-source", namespaces=SDL_NSMAP),
                tu.find("seg-source"),
            )
            source_el = first_element(
                tu.find(".//ns:source", namespaces=SDL_NSMAP), tu.find("source")
            )
            target_el = first_element(
                tu.find(".//ns:target", namespaces=SDL_NSMAP), tu.find("target")
            )

            # Source may contain multiple <mrk mtype="seg" mid="N"> segments.
            src_segments = self._sdl_split_mrk_segments(seg_source_el, SDL_NSMAP)
            if not src_segments:
                src_segments = self._sdl_split_mrk_segments(source_el, SDL_NSMAP)
            trg_segments = self._sdl_split_mrk_segments(target_el, SDL_NSMAP)

            if not src_segments:
                # Fallback to single-segment behavior.
                source_raw = get_inner_xml_with_ns(source_el)
                target_raw = get_inner_xml_with_ns(target_el)
                # Pure-placeholder trans-unit (only <x id="N"/> tags, no text);
                # would otherwise leak into AI as an "untranslated" segment.
                if not (has_meaningful_text(source_raw) or has_meaningful_text(target_raw)):
                    continue
                src_simple, src_map = simplify_numeric_tags(source_raw)
                trg_simple, trg_map = simplify_numeric_tags(target_raw)
                rows.append(
                    {
                        "Segment ID": tu_id,
                        "Original Source": source_raw,
                        "Original Target": target_raw,
                        "Source": src_simple,
                        "Source Tag Map": src_map,
                        "Target": trg_simple,
                        "Target Tag Map": trg_map,
                        "Locked Status": "no",
                        "TM Percent": 0,
                    }
                )
                continue

            for mid, src_raw in src_segments.items():
                trg_raw = trg_segments.get(mid, "")
                if not has_meaningful_text(trg_raw):
                    trg_raw = best_alt_trans_target(tu, SDL_NSMAP, "ns")
                if not (has_meaningful_text(src_raw) or has_meaningful_text(trg_raw)):
                    continue
                src_simple, src_map = simplify_numeric_tags(src_raw)
                trg_simple, trg_map = simplify_numeric_tags(trg_raw)
                meta = seg_defs.get(mid, {})
                tm_percent = parse_match_quality(meta.get("percent", "0"))
                rows.append(
                    {
                        "Segment ID": f"{tu_id}:{mid}",
                        "Original Source": src_raw,
                        "Original Target": trg_raw,
                        "Source": src_simple,
                        "Source Tag Map": src_map,
                        "Target": trg_simple,
                        "Target Tag Map": trg_map,
                        "Locked Status": "yes" if str(meta.get("locked", "")).lower() in ("true", "locked") else "no",
                        "TM Percent": tm_percent,
                        "Status": meta.get("conf", ""),
                    }
                )
        return pd.DataFrame(rows)

    @staticmethod
    def _sdl_split_mrk_segments(container: Optional[ET._Element], nsmap: dict) -> Dict[str, str]:
        """Split SDL <mrk mtype="seg" mid="N"> children into {mid: inner_xml}."""
        if container is None:
            return {}
        out: Dict[str, str] = {}
        # Find both ns:mrk and bare mrk
        mrks = container.findall(".//ns:mrk", namespaces=nsmap) or container.findall(".//mrk")
        for mrk in mrks:
            if mrk.get("mtype") != "seg":
                continue
            mid = mrk.get("mid") or ""
            out[mid] = get_inner_xml_with_ns(mrk)
        return out

    # ================================================================== #
    # Shared XLIFF write-back                                            #
    # ================================================================== #

    def _write_xliff(self, output_path: Path, df: pd.DataFrame) -> None:
        """Update <target> elements by matching Segment ID, preserving original structure."""
        parser = ET.XMLParser(strip_cdata=False, remove_blank_text=False, huge_tree=True)
        try:
            tree = ET.parse(str(self.path), parser)
        except ET.XMLSyntaxError as exc:
            raise CorruptFileError(f"Cannot parse source XML for write-back: {exc}") from exc

        root = tree.getroot()
        version = detect_xliff_version(root)
        ns_prefix = "xliff" if version == "2.0" else "ns"
        nsmap = NSMAP_20 if version == "2.0" else NSMAP_12
        df_by_id = df.set_index("Segment ID") if "Segment ID" in df.columns else df.copy()

        updated = 0
        if version == "2.0":
            units = root.xpath("//xliff:unit", namespaces=NSMAP_20) or root.xpath("//unit")
            # Per <segment>, using the SAME ids as _parse_xliff so each segment's
            # <target> is updated (not just the unit's first segment).
            iterator = (
                (seg_id, seg_el)
                for unit in units
                for seg_id, seg_el in self._iter_unit_segments_20(unit)
            )
        else:
            tus = root.xpath("//ns:trans-unit", namespaces=NSMAP_12) or root.xpath("//trans-unit")
            iterator = (((t.attrib.get("id") or "").strip(), t) for t in tus)

        for seg_id, host in iterator:
            if seg_id not in df_by_id.index:
                continue
            row = df_by_id.loc[seg_id]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]

            target_elem = self._find_or_create_target(host, version, nsmap)
            updated_target = self._resolve_updated_target(row)
            target_elem.clear()
            self._inject_xml_or_text(target_elem, updated_target)
            updated += 1

        output_path.parent.mkdir(parents=True, exist_ok=True)
        tree.write(str(output_path), encoding="utf-8", xml_declaration=True, pretty_print=True)
        logger.info("XLIFF write-back (%s): %d segments -> %s", version, updated, output_path)

    @staticmethod
    def _find_or_create_target(host: ET._Element, version: str, nsmap: dict) -> ET._Element:
        if version == "2.0":
            # `host` is the specific <segment> to update (or a <unit> fallback
            # when the unit has no <segment>). Find/create the target inside it.
            target = first_element(
                host.find(".//xliff:target", namespaces=NSMAP_20),
                host.find(".//target"),
            )
            if target is not None:
                return target
            ns = f"{{{NSMAP_20['xliff']}}}"
            local = str(host.tag).rsplit("}", 1)[-1]
            if local == "unit":
                # Bare unit (no segment): create the segment to hold the target.
                host = ET.SubElement(host, f"{ns}segment")
            return ET.SubElement(host, f"{ns}target")

        target = first_element(
            tu.find(".//ns:target", namespaces=NSMAP_12), tu.find("target")
        )
        if target is not None:
            return target
        source = first_element(
            tu.find(".//ns:source", namespaces=NSMAP_12), tu.find("source")
        )
        ns = f"{{{NSMAP_12['ns']}}}" if source is not None and source.tag.startswith("{") else ""
        return ET.SubElement(tu, f"{ns}target")

    def _resolve_updated_target(self, row: pd.Series) -> str:
        """Prefer the fully reconstructed Original Target; fall back to rebuild-from-map."""
        if "Original Target" in row and isinstance(row["Original Target"], str) and row["Original Target"]:
            return row["Original Target"]
        simplified = str(row.get("Target", ""))
        tag_map = row.get("Source Tag Map") or []
        try:
            return reconstruct_from_tag_map(simplified, tag_map)
        except Exception:
            return simplified

    @staticmethod
    def _inject_xml_or_text(target_elem: ET._Element, updated_target: str) -> None:
        if "<" in updated_target and ">" in updated_target:
            try:
                tmp_root = ET.fromstring(f"<root>{updated_target}</root>")
                target_elem.text = tmp_root.text
                for child in tmp_root:
                    target_elem.append(child)
                return
            except ET.XMLSyntaxError:
                pass
        target_elem.text = updated_target

    # ================================================================== #
    # JSON (M-Editor InputBatchFile schema)                              #
    # ================================================================== #

    def _load_json(self) -> dict:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise CorruptFileError(
                "JSON file is not valid UTF-8",
                details={"path": str(self.path)},
            ) from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CorruptFileError(
                f"Invalid JSON: {exc.msg}",
                details={"line": exc.lineno, "column": exc.colno},
            ) from exc
        if not isinstance(data, dict):
            raise ValidationError(
                "Top-level JSON must be an object",
                details={"got": type(data).__name__},
            )
        return data

    def _headers_json(self) -> Dict[str, Any]:
        data = self._load_json()
        missing = [k for k in ("id", "sourceLanguage", "targetLanguage", "segments") if k not in data]
        if missing:
            raise ValidationError(
                "JSON is missing required top-level fields",
                details={"missing": missing, "required": ["id", "sourceLanguage", "targetLanguage", "segments"]},
            )
        segments = data.get("segments") or []
        if not isinstance(segments, list):
            segments = []

        segment_count = len(segments)

        # Compute total source words at parse time so downstream dashboards
        # (mqm_audible_dashboard_service, JobDetailSerializer) get accurate
        # values via the canonical `total_words` header key — same shape
        # the XLSX / CSV / XLIFF parsers emit. Counting whitespace-split
        # tokens matches what `JobService.calculate_word_count_from_source_column`
        # does for tabular formats.
        total_words = 0
        for seg in segments:
            if not isinstance(seg, dict):
                continue
            source_block = seg.get("source") if isinstance(seg.get("source"), dict) else {}
            content = source_block.get("content") if isinstance(source_block.get("content"), str) else ""
            if content:
                total_words += len(content.split())

        # Emit BOTH the canonical keys (consumed by dashboards / serializers
        # that read all formats uniformly) and the JSON-specific extras
        # (batch_id, segment_count) for any caller that prefers them.
        return {
            "columns": ["Source", "Target"],
            "batch_id": str(data.get("id") or ""),
            "source_language": str(data.get("sourceLanguage") or ""),
            "target_language": str(data.get("targetLanguage") or ""),
            # Canonical cross-format keys — match what xlsx/csv/xliff parsers emit
            "total_row": segment_count,
            "total_rows": segment_count,
            "translation_units": segment_count,
            "total_words": total_words,
            "total_source_words": total_words,
            # JSON-specific extras (kept for any caller that still reads them)
            "segment_count": segment_count,
        }

    def _parse_json(self) -> pd.DataFrame:
        data = self._load_json()
        missing = [k for k in ("id", "sourceLanguage", "targetLanguage", "segments") if k not in data]
        if missing:
            raise ValidationError(
                "JSON is missing required top-level fields",
                details={"missing": missing, "required": ["id", "sourceLanguage", "targetLanguage", "segments"]},
            )

        segments = data.get("segments")
        if not isinstance(segments, list):
            raise ValidationError(
                "`segments` must be an array",
                details={"got": type(segments).__name__},
            )
        if not segments:
            raise ValidationError("`segments` is empty")

        rows: List[dict] = []
        for idx, seg in enumerate(segments):
            if not isinstance(seg, dict):
                raise ValidationError(
                    f"segments[{idx}] is not an object",
                    details={"index": idx, "got": type(seg).__name__},
                )
            seg_sig = seg.get("segmentSig")
            source_block = seg.get("source")
            if not isinstance(seg_sig, str) or not seg_sig.strip():
                raise ValidationError(
                    f"segments[{idx}] missing required `segmentSig`",
                    details={"index": idx},
                )
            if not isinstance(source_block, dict) or not isinstance(source_block.get("content"), str):
                raise ValidationError(
                    f"segments[{idx}] missing required `source.content`",
                    details={"index": idx, "segmentSig": seg_sig},
                )

            source_text = source_block.get("content") or ""
            target_block = seg.get("target") if isinstance(seg.get("target"), dict) else {}
            target_text = target_block.get("content") if isinstance(target_block.get("content"), str) else ""
            # Spec key is `targetId`; Argos's live files use `id`. Accept both.
            target_id = extract_target_id(target_block)

            rows.append({
                "Segment ID": seg_sig,
                "Target ID": target_id,
                "Source": source_text,
                "Target": target_text,
                "Original Source": source_text,
                "Original Target": target_text,
            })

        return pd.DataFrame(rows)
