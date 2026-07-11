"""
Uniform API for the different file types (mqxliff, mxliff, sdlxliff, xlsx, csv, tsv, …).

Each backend module must export
    * parse_file(input_file)               -> pd.DataFrame
    * create_original_target(df, **kwargs)  -> pd.DataFrame
    * insert_updated_targets(input, output, df)

Router returns those three callables based on the file-name extension or the
explicit `type` string.
"""

from importlib import import_module
from pathlib import Path
from typing import Callable, Tuple

_MAP = {
    ".mqxliff": "mqxliff",
    ".mxliff": "mqxliff",
    ".sdlxliff": "sdlxliff",
    ".xtmxliff": "xtmxliff",  # XTM International XLIFF
    ".xliff": "xliff",  # Standard XLIFF format
    ".xlsx": "xlsx",
    ".csv": "csv",
    ".tsv": "csv",
}


def get_file_helpers(path, *, file_type=None):
    mod_name = file_type or _MAP.get(Path(path).suffix.lower())
    if not mod_name:
        raise ValueError(f"Unsupported file type: {path}")
    mod = import_module(f"apps.lqa.processors.{mod_name}")
    return mod.parse_file, mod.create_original_target, mod.insert_updated_targets
