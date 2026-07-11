"""Unit tests for `JobFileDataAPIView._read_file_data` segment numbering.

These exercise the file-parsing branch directly with a fake job object, so
they need no database — hence `SimpleTestCase`.

Regression context: the Full Context sidebar's "#" column rendered the file's
native XLIFF trans-unit ids ("t1", "t2", "t3") instead of a sequential number,
because the XLIFF branch put the "Segment ID" string into `segment_order`. The
review pipeline numbers XLIFF segments 1..N by parse-order position
(`JobStartService._add_segment_order`), so the file-data endpoint must use the
same 1-based row position. The native id is now surfaced separately as
`segment_id`.
"""

import os
import tempfile
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.jobs.views import JobFileDataAPIView, JobFileDataFilterAPIView

XLIFF_12 = """<?xml version="1.0" encoding="UTF-8"?>
<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">
  <file source-language="en" target-language="pl" datatype="plaintext" original="test">
    <body>
      <trans-unit id="t1"><source>First source segment.</source><target>Pierwszy.</target></trans-unit>
      <trans-unit id="t2"><source>Second source segment.</source><target>Drugi.</target></trans-unit>
      <trans-unit id="t3"><source>Third source segment.</source><target>Trzeci.</target></trans-unit>
    </body>
  </file>
</xliff>"""


def _write_temp(content, suffix):
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


class ReadFileDataXliffTests(SimpleTestCase):
    """The XLIFF branch must yield a numeric, 1-based segment_order."""

    def setUp(self):
        # job.source_column / target_column fall back to "source"/"target",
        # which the XLIFF branch maps onto the parser's "Source"/"Target".
        self.job = SimpleNamespace(source_column=None, target_column=None)

    def _read(self, view_cls, path):
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return view_cls()._read_file_data(path, self.job)["rows"]

    def test_segment_order_is_sequential_integer(self):
        for view_cls in (JobFileDataAPIView, JobFileDataFilterAPIView):
            path = _write_temp(XLIFF_12, ".xliff")
            rows = self._read(view_cls, path)
            orders = [r["segment_order"] for r in rows]
            self.assertEqual(orders, [1, 2, 3], msg=view_cls.__name__)
            self.assertTrue(
                all(isinstance(o, int) for o in orders),
                msg=f"{view_cls.__name__}: segment_order must be int, got {orders}",
            )

    def test_native_trans_unit_id_preserved_as_segment_id(self):
        path = _write_temp(XLIFF_12, ".xliff")
        rows = self._read(JobFileDataAPIView, path)
        self.assertEqual([r.get("segment_id") for r in rows], ["t1", "t2", "t3"])

    def test_source_and_target_text_extracted(self):
        path = _write_temp(XLIFF_12, ".xliff")
        rows = self._read(JobFileDataAPIView, path)
        self.assertEqual(rows[0]["source_text"], "First source segment.")
        self.assertEqual(rows[0]["target_text"], "Pierwszy.")


class ReadFileDataCsvTests(SimpleTestCase):
    """Guard rail: the CSV/XLSX branches were intentionally NOT changed."""

    def _read(self, path, job):
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return JobFileDataAPIView()._read_file_data(path, job)["rows"]

    def test_csv_without_segment_order_uses_row_position(self):
        job = SimpleNamespace(source_column="source", target_column="target")
        path = _write_temp("source,target\na,b\nc,d\n", ".csv")
        rows = self._read(path, job)
        self.assertEqual([r["segment_order"] for r in rows], [1, 2])

    def test_csv_with_segment_order_column_is_preserved(self):
        job = SimpleNamespace(source_column="source", target_column="target")
        path = _write_temp("segment_order,source,target\n10,a,b\n20,c,d\n", ".csv")
        rows = self._read(path, job)
        # File's own segment_order column wins (matches _add_segment_order skip).
        self.assertEqual([r["segment_order"] for r in rows], [10, 20])
