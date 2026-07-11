from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import List

import pandas as pd
from openpyxl import load_workbook

log = logging.getLogger(__name__)

def parse_file(  # <- unified name
    path: str | Path,
    *,
    source_column: str = "Source",
    target_column: str = "Target",
    sheet_name: str | int = 0,
    include_hidden: bool = True,
) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)

    # ― Step-1: quick load with pandas
    df_raw = pd.read_excel(path, sheet_name=sheet_name, dtype=str)

    # standardise names (strip BOM / whitespace, case-insensitive match)
    col_map = {c.strip(): c for c in df_raw.columns}
    try:
        src_col = col_map[source_column.strip()]
        trg_col = col_map[target_column.strip()]
    except KeyError:
        raise ValueError(
            f"Could not find '{source_column}' and/or '{target_column}' "
            f"in sheet {sheet_name!r}"
        ) from None

    df = df_raw[[src_col, trg_col]].copy()
    df.rename(columns={src_col: "Source", trg_col: "Target"}, inplace=True)

    # ― Step-2: drop hidden rows if asked
    if not include_hidden:
        wb = load_workbook(path, read_only=True)
        ws = wb[
            wb.sheetnames[sheet_name] if isinstance(sheet_name, int) else sheet_name
        ]
        keep: List[bool] = []
        for excel_row_idx, _ in enumerate(ws.iter_rows(values_only=True), start=1):
            if excel_row_idx == 1:  # header row
                continue
            row_dim = ws.row_dimensions.get(excel_row_idx)
            keep.append(not (row_dim and row_dim.hidden))

        df = df[keep].reset_index(drop=True)

    # ― Step-3: add Segment ID (1-based)
    df.insert(0, "Segment ID", range(1, len(df) + 1))
    log.info("Parsed %d rows from %s", len(df), path)
    return df

def create_original_target(
    df: pd.DataFrame,
    *,
    placeholder_col: str = "Edited Target",
    output_col: str = "Original Target",
) -> pd.DataFrame:

    new_df = df.copy()
    if placeholder_col not in new_df.columns:
        raise ValueError(f"{placeholder_col!r} column not present in DataFrame")

    new_df[output_col] = new_df[placeholder_col].fillna("").astype(str)
    return new_df

def insert_updated_targets(
    input_path: str | Path,
    output_path: str | Path,
    df: pd.DataFrame,
    *,
    target_column: str = "Target",
    sheet_name: str | int = 0,
    placeholder_col: str = "Original Target",
    **_ignored,
) -> None:

    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(input_path, output_path)

    wb = load_workbook(output_path)
    ws = wb[wb.sheetnames[sheet_name] if isinstance(sheet_name, int) else sheet_name]
    header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=False))
    col_idx = None
    for cell in header_row:
        if str(cell.value).strip() == target_column:
            col_idx = cell.column
            break
    if col_idx is None:
        raise ValueError(f"Column '{target_column}' not found in sheet")

    # write updates
    updated, skipped = 0, 0
    for _, row in df.iterrows():
        try:
            seg_id = int(row["Segment ID"])
        except (ValueError, KeyError):
            skipped += 1
            continue
        excel_row = seg_id + 1  # +1 for header
        ws.cell(row=excel_row, column=col_idx, value=row.get(placeholder_col, ""))
        updated += 1

    wb.save(output_path)
    log.info("Updated %d segments, skipped %d", updated, skipped)
