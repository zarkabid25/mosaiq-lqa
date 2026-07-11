#!/usr/bin/env python
"""Generate ``scripts/fixtures/en_fr_50_segments.xlsx``.

Companion to ``generate_xliff_fixture.py`` — same 50 EN -> FR pairs,
written as a two-column XLSX (``Source`` | ``Target``) on the default
sheet. Header row in row 1, data starting at row 2 — matches the layout
the v2 GenericFileParser expects for tabular formats.

Re-runnable: overwrites the output each time.
"""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).parent))
from _fixture_pairs import PAIRS  # noqa: E402


OUTPUT = Path(__file__).parent / "fixtures" / "en_fr_50_segments.xlsx"


def main() -> int:
    wb = Workbook()
    ws = wb.active
    ws.title = "Translations"

    ws.append(["Source", "Target"])
    for src, tgt in PAIRS:
        ws.append([src, tgt])

    # Set explicit column widths so the file opens cleanly in Excel /
    # the FE preview. Cosmetic, not load-bearing for the parser.
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 42

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUTPUT)
    print(f"[generate-xlsx] Wrote {len(PAIRS)} rows to {OUTPUT}")
    print(f"[generate-xlsx] Size: {OUTPUT.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
