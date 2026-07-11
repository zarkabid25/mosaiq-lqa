"""
Format-specific file mergers.

Combine N already-uploaded files of the SAME extension into one output file
of the same format. Each format has its own merge logic because:

    - CSV/XLSX: row-level concat with strict column matching.
    - XLIFF/MQXLIFF: XML-tree concat — deepcopy <trans-unit>/<unit> elements
      from later files into the first file's body, renumbering ids on collision.

Public surface:

    merge_files(input_paths, output_path, *, file_format) -> dict
        {"segments_written": int, "files_merged": int}

Raises ValidationError on column mismatch, MERGE_FAILED on structural error.
The caller (FileMergerService) re-runs GenericFileParser.validate() against
the output to catch anything we missed.
"""

from __future__ import annotations

import logging
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Iterable, List, Set

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .file_helpers import (
    CorruptFileError,
    ValidationError,
    detect_xliff_version,
    load_xml,
    sniff_encoding,
)
from .generic_parser import MQ_NSMAP, NSMAP_12, NSMAP_20, SDL_NSMAP

logger = logging.getLogger(__name__)


SUPPORTED_MERGE_FORMATS = {"csv", "xlsx", "xliff", "mqxliff", "sdlxliff"}


def merge_files(
    input_paths: List[Path],
    output_path: Path,
    *,
    file_format: str,
) -> dict:
    """Merge *input_paths* into *output_path*. All paths must already exist.

    Returns ``{"segments_written": int, "files_merged": int}``.
    """
    if file_format not in SUPPORTED_MERGE_FORMATS:
        raise ValidationError(
            f"Format {file_format!r} not supported for merging",
            details={"supported": sorted(SUPPORTED_MERGE_FORMATS)},
        )
    if len(input_paths) < 2:
        raise ValidationError(
            "Merge requires at least 2 input files",
            details={"received": len(input_paths)},
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    if file_format == "csv":
        rows = _merge_csv(input_paths, output_path)
    elif file_format == "xlsx":
        rows = _merge_xlsx(input_paths, output_path)
    elif file_format == "mqxliff":
        rows = _merge_xliff_like(input_paths, output_path, nsmap=MQ_NSMAP, version="1.2")
    elif file_format == "sdlxliff":
        # SDL Trados XLIFF — XLIFF 1.2 with the SDL namespace. The trans-unit
        # `id` is the cross-trans-unit identifier we renumber on collision;
        # SDL's per-segment <sdl:seg id="N"> and <mrk mid="N"> are scoped
        # inside each trans-unit and travel along with the deepcopy.
        rows = _merge_xliff_like(input_paths, output_path, nsmap=SDL_NSMAP, version="1.2")
    else:  # xliff (.xliff / .xlf / .mxliff — version auto-detected)
        rows = _merge_xliff_like(input_paths, output_path, nsmap=None, version=None)

    return {"segments_written": rows, "files_merged": len(input_paths)}


# ----------------------------------------------------------------------------- #
# CSV                                                                           #
# ----------------------------------------------------------------------------- #


def _merge_csv(paths: List[Path], output: Path) -> int:
    """Concat CSV / TSV files; reject if column headers don't match across files.

    Delimiter is derived from the input extension: `.tsv` -> tab, anything else
    (typically `.csv`) -> comma. Strict same-extension validation upstream
    guarantees all inputs share the same delimiter, and the output is written
    with the same delimiter so the result round-trips through the parser.
    """
    delimiter = "\t" if paths[0].suffix.lower() == ".tsv" else ","
    encoding = sniff_encoding(paths[0])
    try:
        base = pd.read_csv(paths[0], dtype=str, encoding=encoding, delimiter=delimiter)
    except UnicodeDecodeError as exc:
        raise CorruptFileError(
            f"Cannot decode {paths[0].name} as {encoding!r}: {exc}",
            details={"file": paths[0].name, "encoding": encoding},
        ) from exc
    except pd.errors.ParserError as exc:
        raise CorruptFileError(
            f"Malformed CSV {paths[0].name}: {exc}",
            details={"file": paths[0].name},
        ) from exc

    base_cols = list(base.columns)
    frames = [base]

    for idx, path in enumerate(paths[1:], start=1):
        try:
            df = pd.read_csv(path, dtype=str, encoding=encoding, delimiter=delimiter)
        except UnicodeDecodeError as exc:
            raise CorruptFileError(
                f"Cannot decode {path.name} as {encoding!r}: {exc}",
                details={"file": path.name, "encoding": encoding},
            ) from exc
        except pd.errors.ParserError as exc:
            raise CorruptFileError(
                f"Malformed CSV {path.name}: {exc}",
                details={"file": path.name},
            ) from exc

        if list(df.columns) != base_cols:
            raise ValidationError(
                f"Column mismatch: {path.name} has different columns than {paths[0].name}",
                details={
                    "error_code_hint": "COLUMN_MISMATCH",
                    "file_index": idx,
                    "file_name": path.name,
                    "expected_columns": base_cols,
                    "got_columns": list(df.columns),
                },
            )
        frames.append(df)

    merged = pd.concat(frames, ignore_index=True)
    merged.to_csv(output, index=False, encoding="utf-8", sep=delimiter)
    logger.info("CSV/TSV merge: %d files -> %d rows -> %s", len(paths), len(merged), output)
    return int(len(merged))


# ----------------------------------------------------------------------------- #
# XLSX                                                                          #
# ----------------------------------------------------------------------------- #


def _merge_xlsx(paths: List[Path], output: Path) -> int:
    """Copy first file as template, append data rows from the rest.

    Header row of every file must match the base file's header row exactly.
    Only the first sheet is merged; additional sheets in source files are ignored.
    """
    try:
        shutil.copy2(paths[0], output)
        wb = load_workbook(output)
    except InvalidFileException as exc:
        raise CorruptFileError(
            f"Invalid xlsx {paths[0].name}: {exc}",
            details={"file": paths[0].name},
        ) from exc

    try:
        ws = wb[wb.sheetnames[0]]
        base_header = _xlsx_header_row(ws)
        if not base_header:
            raise ValidationError(
                f"{paths[0].name} has no header row in the first sheet",
                details={"file": paths[0].name},
            )

        next_row = ws.max_row + 1
        rows_appended = ws.max_row - 1  # exclude header

        for idx, path in enumerate(paths[1:], start=1):
            try:
                src_wb = load_workbook(path, read_only=True, data_only=True)
            except InvalidFileException as exc:
                raise CorruptFileError(
                    f"Invalid xlsx {path.name}: {exc}",
                    details={"file": path.name},
                ) from exc

            try:
                src_ws = src_wb[src_wb.sheetnames[0]]
                src_header = _xlsx_header_row(src_ws)
                if src_header != base_header:
                    raise ValidationError(
                        f"Column mismatch: {path.name} headers differ from {paths[0].name}",
                        details={
                            "error_code_hint": "COLUMN_MISMATCH",
                            "file_index": idx,
                            "file_name": path.name,
                            "expected_columns": base_header,
                            "got_columns": src_header,
                        },
                    )
                for row in src_ws.iter_rows(min_row=2, values_only=True):
                    if all(v is None for v in row):
                        continue
                    for col_idx, value in enumerate(row, start=1):
                        ws.cell(row=next_row, column=col_idx, value=value)
                    next_row += 1
                    rows_appended += 1
            finally:
                src_wb.close()

        wb.save(output)
    finally:
        wb.close()

    logger.info("XLSX merge: %d files -> %d data rows -> %s", len(paths), rows_appended, output)
    return rows_appended


def _xlsx_header_row(ws) -> List[str]:
    """First row of *ws* as a list of stringified header values (None -> '')."""
    for row in ws.iter_rows(min_row=1, max_row=1, values_only=True):
        return ["" if v is None else str(v) for v in row]
    return []


# ----------------------------------------------------------------------------- #
# XLIFF / MQXLIFF                                                               #
# ----------------------------------------------------------------------------- #


def _merge_xliff_like(
    paths: List[Path],
    output: Path,
    *,
    nsmap: dict | None,
    version: str | None,
) -> int:
    """Append <trans-unit> / <unit> elements from later files into the first file's body.

    *nsmap* / *version* override auto-detection (used for mqxliff which is always 1.2 in MQ namespace).
    Otherwise the first file's XLIFF version is auto-detected and used as the merge mode.
    """
    base_tree = load_xml(paths[0])
    base_root = base_tree.getroot()
    detected_version = version or detect_xliff_version(base_root)

    if detected_version == "2.0":
        active_nsmap = nsmap or NSMAP_20
        ns_prefix = "xliff"
        unit_xpath = f".//{ns_prefix}:unit"
        unit_xpath_bare = ".//unit"
        host_xpath = f".//{ns_prefix}:file"
        host_xpath_bare = ".//file"
    else:
        active_nsmap = nsmap or NSMAP_12
        ns_prefix = "ns"
        unit_xpath = f".//{ns_prefix}:trans-unit"
        unit_xpath_bare = ".//trans-unit"
        host_xpath = f".//{ns_prefix}:body"
        host_xpath_bare = ".//body"

    host = base_root.find(host_xpath, namespaces=active_nsmap)
    if host is None:
        host = base_root.find(host_xpath_bare)
    if host is None:
        raise ValidationError(
            f"{paths[0].name} has no XLIFF host element (<body> for 1.2, <file> for 2.0)",
            details={"file": paths[0].name, "version": detected_version},
        )

    existing_ids: Set[str] = set()
    base_units = host.findall(unit_xpath, namespaces=active_nsmap)
    if not base_units:
        base_units = host.findall(unit_xpath_bare)
    for u in base_units:
        seg_id = u.attrib.get("id", "").strip()
        if seg_id:
            existing_ids.add(seg_id)

    next_numeric_id = _next_numeric_id(existing_ids)

    appended = 0
    for path in paths[1:]:
        sub_tree = load_xml(path)
        sub_root = sub_tree.getroot()
        sub_units = sub_root.findall(unit_xpath, namespaces=active_nsmap)
        if not sub_units:
            sub_units = sub_root.findall(unit_xpath_bare)
        for u in sub_units:
            cloned = deepcopy(u)
            old_id = cloned.attrib.get("id", "").strip()
            if not old_id or old_id in existing_ids:
                new_id = str(next_numeric_id)
                cloned.attrib["id"] = new_id
                existing_ids.add(new_id)
                next_numeric_id += 1
            else:
                existing_ids.add(old_id)
            host.append(cloned)
            appended += 1

    base_tree.write(
        str(output),
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=True,
    )
    total_segments = len(existing_ids)
    logger.info(
        "XLIFF-like merge (%s): %d files -> %d total segments (%d appended) -> %s",
        detected_version,
        len(paths),
        total_segments,
        appended,
        output,
    )
    return total_segments


def _next_numeric_id(existing_ids: Iterable[str]) -> int:
    """Smallest integer strictly greater than any all-digit id in *existing_ids*; min 1."""
    numeric = [int(x) for x in existing_ids if x.isdigit()]
    return (max(numeric) + 1) if numeric else 1
