#!/usr/bin/env python
"""Generate ``scripts/fixtures/en_fr_50_segments.xliff``.

A 50-segment EN -> FR XLIFF 1.2 fixture for the S3 ingest local-dev
flow. Source pairs live in ``_fixture_pairs.py`` so this stays aligned
with the matching XLSX fixture.

Re-runnable: overwrites the output each time.
"""

from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).parent))
from _fixture_pairs import PAIRS  # noqa: E402


OUTPUT = Path(__file__).parent / "fixtures" / "en_fr_50_segments.xliff"


def main() -> int:
    units = []
    for i, (src, tgt) in enumerate(PAIRS, start=1):
        units.append(
            f"      <trans-unit id=\"{i}\">\n"
            f"        <source>{escape(src)}</source>\n"
            f"        <target>{escape(tgt)}</target>\n"
            f"      </trans-unit>"
        )

    body = "\n".join(units)
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">\n'
        '  <file source-language="en" target-language="fr" '
        'datatype="plaintext" original="en_fr_50_segments.txt">\n'
        '    <body>\n'
        f"{body}\n"
        '    </body>\n'
        '  </file>\n'
        '</xliff>\n'
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(doc, encoding="utf-8")
    print(f"[generate-xliff] Wrote {len(PAIRS)} segments to {OUTPUT}")
    print(f"[generate-xliff] Size: {OUTPUT.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
