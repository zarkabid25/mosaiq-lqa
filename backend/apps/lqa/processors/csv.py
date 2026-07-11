import logging
import pandas as pd
from pathlib import Path

log = logging.getLogger(__name__)


def parse_file(
    path: str | Path,
    *,
    source_column: str = "Source",
    target_column: str = "Target",
    delimiter: str = ",",
    encoding: str = "utf-8",
    **kwargs,
) -> pd.DataFrame:

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)

    # Read CSV file
    df_raw = pd.read_csv(path, delimiter=delimiter, encoding=encoding, dtype=str)

    # Standardize column names
    col_map = {c.strip(): c for c in df_raw.columns}
    try:
        src_col = col_map[source_column.strip()]
        trg_col = col_map[target_column.strip()]
    except KeyError:
        raise ValueError(
            f"Could not find '{source_column}' and/or '{target_column}' " f"in CSV file"
        ) from None

    # Extract source and target columns
    df = df_raw[[src_col, trg_col]].copy()
    df.rename(columns={src_col: "Source", trg_col: "Target"}, inplace=True)

    # Add Segment ID (1-based)
    df.insert(0, "Segment ID", range(1, len(df) + 1))

    log.info("Parsed %d rows from %s", len(df), path)
    return df


def create_original_target(
    df: pd.DataFrame,
    *,
    placeholder_col: str = "Target",
    output_col: str = "Original Target",
) -> pd.DataFrame:

    df[output_col] = df[placeholder_col]
    return df


def insert_updated_targets(
    input_path: str | Path,
    output_path: str | Path,
    df: pd.DataFrame,
    *,
    target_column: str = "Target",
    delimiter: str = ",",
    encoding: str = "utf-8",
    **kwargs,
) -> None:

    original_df = pd.read_csv(input_path, delimiter=delimiter, encoding=encoding)

    if target_column in original_df.columns:
        original_df[target_column] = df["Target"].values

    original_df.to_csv(output_path, delimiter=delimiter, encoding=encoding, index=False)
    log.info("Updated targets saved to %s", output_path)
