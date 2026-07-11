"""
Scorecard Service
Generates per-error Excel scorecards for each LQA workflow stage.

Sheet 1 – Overview   : Summary dashboard with quality metrics
Sheet 2 – Error Details : One row per error (not per segment)
"""

import io
import logging
import re
from typing import Dict, List, Any, Optional, Tuple
from abc import ABC, abstractmethod
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.merge import MergedCellRange

from apps.jobs.models import Job
from apps.lqa.models import (
    AIProcessingResult,
    AIProcessingQueue,
    FirstReview,
    Translation,
    Reviewer2,
    Arbitrator,
)
from apps.term_base.models import TermBaseMatch

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# Shared helpers
# ──────────────────────────────────────────────────────────────────────────────

_ACTION_LABELS: Dict[str, str] = {
    "accept":  "Accepted",
    "reject":  "Rejected",
    "edit":    "Edited",
    "pending": "Pending",
    "":        "Pending",
}

# Strip numeric tag placeholders (`<1>`, `</2>`) from human-facing scorecard
# columns. The placeholders are useful inside the AI prompt to signal tag
# positions, but reviewers reading the scorecard see them as noise.
_PLACEHOLDER_STRIP_RE = re.compile(r"</?\d+>")


def _strip_placeholders(text: Any) -> str:
    """Remove `<N>` / `</N>` numeric tag placeholders and collapse the
    surrounding whitespace. Used only for display in scorecard rows; the
    underlying AI / parser data is untouched.
    """
    if not text:
        return ""
    cleaned = _PLACEHOLDER_STRIP_RE.sub("", str(text))
    return re.sub(r"\s+", " ", cleaned).strip()


def _drop_empty_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Hide rows whose `source_text` AND `target_text` are both empty after the
    placeholder strip — these are pure-placeholder trans-units that the AI
    pipeline saved as "Untranslated Error" markers before the v2 parser filter
    was in place. New jobs filter these at parse time; this guard cleans up
    the display for jobs processed before the parser fix landed.
    """
    return [r for r in rows if r.get("source_text") or r.get("target_text")]

# Valid dropdown choices shown in the Action column
ACTION_DROPDOWN_VALUES = "Accepted,Rejected,Edited"

# Excel fill colours for Action cell
_ACTION_FILLS: Dict[str, str] = {
    "Accepted": "C8E6C9",   # light green
    "Rejected": "FFCDD2",   # light red
    "Edited":   "FFF9C4",   # light yellow
    "Pending":  "F5F5F5",   # light grey
}


def _fmt_action(raw: str) -> str:
    """Map internal action code → human-readable label."""
    if raw is None:
        return "Pending"
    return _ACTION_LABELS.get(str(raw).lower(), str(raw).title())


def _resolve_action(per_error_action: str, overall_action: str) -> str:
    """
    Return the effective action for a single error slot.

    Priority:
      1. per_error_action if it was explicitly set (not pending/empty)
      2. overall_action as fallback (the segment-level decision)
      3. "pending" if neither is set

    This handles the common case where the frontend saves the overall segment
    action (FirstReview.action = 'accept') without populating the individual
    per-error action fields (action_1/2/3 stay 'pending').
    """
    raw = per_error_action or ""
    if raw.lower() not in ("pending", ""):
        return raw  # per-error action was explicitly set – use it
    # Fall back to segment-level action
    return overall_action if overall_action and overall_action.lower() != "pending" else "pending"


_RATIONALE_FALLBACK = "Rationale not available"


def _resolve_rationale(ai_result, idx: int, first_review=None, reviewer2=None, arbitrator=None) -> str:
    """
    Extract the rationale for error slot *idx* (1-3), prioritising later-stage
    edits over earlier ones:
      Arbitrator → Reviewer2 → FirstReview → AI per-error → AI legacy
    """
    # Arbitrator rationale (single field, not per-error)
    if arbitrator is not None:
        arb_val = getattr(arbitrator, "arbitrator_rationale", None)
        if arb_val and str(arb_val).strip():
            return str(arb_val).strip()

    # Reviewer2 rationale (single field, not per-error)
    if reviewer2 is not None:
        r2_val = getattr(reviewer2, "reviewer2_rationale", None)
        if r2_val and str(r2_val).strip():
            return str(r2_val).strip()

    # FirstReview per-error rationale (edited by reviewer)
    if first_review is not None:
        fr_value = getattr(first_review, f"rationale_{idx}", None)
        if fr_value and str(fr_value).strip():
            return str(fr_value).strip()

    # AI per-error rationale (original)
    if ai_result is not None:
        value = getattr(ai_result, f"rationale_{idx}", None)
        if value and str(value).strip():
            return str(value).strip()

    # Legacy single rationale field
    if ai_result is not None:
        legacy = getattr(ai_result, "rationale", None)
        if legacy and str(legacy).strip():
            return str(legacy).strip()

    return _RATIONALE_FALLBACK


def _fmt_tb(matches: list) -> str:
    """Format a list of TermBaseMatch objects as a readable string."""
    if not matches:
        return "No matches"
    lines = ["TB matches:"]
    for m in matches:
        lines.append(f"  • Source term: {m.matched_source}")
        lines.append(f"    Target term: {m.matched_target}")
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────────────────────
# Abstract base
# ──────────────────────────────────────────────────────────────────────────────

class ScorecardGenerator(ABC):
    """Base class for all stage-specific scorecard generators."""

    stage_name: str = "LQA Scorecard"
    stage_label: str = ""
    stage_desc: str = ""
    quality_stage_key: Optional[str] = None

    # ── subclass contract ────────────────────────────────────────────────────

    @abstractmethod
    def get_headers(self) -> List[str]:
        """Column headers for the Error Details sheet."""

    @abstractmethod
    def get_data(self, job: Job) -> List[Dict[str, Any]]:
        """
        Return a flat list of *per-error* dicts for the job.
        Each dict represents ONE error (a segment may contribute 1–3 dicts).

        Required keys in every dict:
            segment_id, source_text, target_text, tb_matches (str),
            edited_target, category, severity, rationale, action (display label)
        """

    @abstractmethod
    def format_row(self, item: Dict[str, Any]) -> List[str]:
        """Convert a per-error dict → list of cell values (same order as get_headers)."""

    # ── metrics ─────────────────────────────────────────────────────────────

    def _calculate_summary_metrics(self, data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Aggregate quality metrics from the per-error data list.
        Works for all stages because each item is a single error with an 'action' field.
        """
        segments_seen: set = set()
        errors_by_category: Dict[str, int] = {}
        confirmed_by_category: Dict[str, int] = {}
        errors_by_severity: Dict[str, int] = {}
        confirmed_by_severity: Dict[str, int] = {}
        action_counts: Dict[str, int] = {"Accepted": 0, "Rejected": 0, "Modified": 0, "Pending": 0}

        for item in data:
            seg_id = item.get("segment_id")
            category = item.get("category", "")
            severity = item.get("severity", "")
            action = item.get("action", "Pending")

            if seg_id is not None:
                segments_seen.add(seg_id)

            if not category:
                continue

            errors_by_category[category] = errors_by_category.get(category, 0) + 1
            if severity:
                errors_by_severity[severity] = errors_by_severity.get(severity, 0) + 1

            action_counts[action] = action_counts.get(action, 0) + 1

            if action in ("Accepted", "Modified"):
                confirmed_by_category[category] = confirmed_by_category.get(category, 0) + 1
                if severity:
                    confirmed_by_severity[severity] = confirmed_by_severity.get(severity, 0) + 1

        # For AI stage (all Pending) treat all detected errors as "confirmed" for display
        all_pending = all(item.get("action") == "Pending" for item in data if item.get("category"))
        if all_pending and data:
            confirmed_errors = sum(1 for item in data if item.get("category"))
            confirmed_by_category = dict(errors_by_category)
            confirmed_by_severity = dict(errors_by_severity)
        else:
            confirmed_errors = action_counts["Accepted"] + action_counts["Modified"]

        return {
            "unique_segments": len(segments_seen),
            "segments_with_errors": len(segments_seen),  # data only contains error rows
            "total_detected_errors": sum(1 for item in data if item.get("category")),
            "confirmed_errors": confirmed_errors,
            "rejected_errors": action_counts.get("Rejected", 0),
            "action_counts": action_counts,
            "errors_by_category": errors_by_category,
            "confirmed_by_category": confirmed_by_category,
            "errors_by_severity": errors_by_severity,
            "confirmed_by_severity": confirmed_by_severity,
        }

    # ── Excel generation ─────────────────────────────────────────────────────

    def generate_excel_content(self, job: Job) -> bytes:
        """Build the two-sheet Excel workbook and return raw bytes."""
        try:
            headers = self.get_headers()
            data    = self.get_data(job)

            # Pre-compute column letters so the Overview sheet can write live formulas
            # that reference the Error Details sheet.
            def _col(name):
                try:
                    return get_column_letter(headers.index(name) + 1)
                except ValueError:
                    return None

            action_col_letter   = _col("Action")
            category_col_letter = _col("Category")
            severity_col_letter = _col("Severity")
            segment_col_letter  = _col("Segment_ID")
            last_data_row       = max(len(data) + 1, 2)   # row 1 = header

            wb = Workbook()

            overview_ws = wb.active
            overview_ws.title = "Overview"
            self._create_overview_sheet(
                overview_ws, job, data,
                action_col_letter=action_col_letter,
                category_col_letter=category_col_letter,
                severity_col_letter=severity_col_letter,
                segment_col_letter=segment_col_letter,
                last_data_row=last_data_row,
            )

            self._add_validation_sheet(wb)
            details_ws = wb.create_sheet(title="Error Details")
            self._create_details_sheet(
                details_ws, headers, data,
                action_col_letter=action_col_letter,
                last_data_row=last_data_row,
            )

            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            logger.info(f"Generated Excel scorecard for job {job.id} ({len(data)} error rows)")
            return buf.getvalue()

        except Exception as exc:
            logger.error(f"Error generating Excel for job {job.id}: {exc}")
            raise

    def generate_excel_response(self, job: Job, filename: str = None) -> StreamingHttpResponse:
        if not filename:
            ts = timezone.now().strftime("%Y%m%d_%H%M%S")
            filename = f"scorecard_{job.id}_{ts}.xlsx"

        # Generate INSIDE the stream so Django can send response headers to the browser
        # BEFORE generation starts.  The browser sees Content-Disposition: attachment
        # immediately (download tab opens at T=0); bytes arrive when generation finishes.
        def _stream():
            content = self.generate_excel_content(job)   # runs lazily, after headers sent
            buf = io.BytesIO(content)
            while True:
                chunk = buf.read(65536)
                if not chunk:
                    break
                yield chunk

        resp = StreamingHttpResponse(
            _stream(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp

    # ── CSV (kept for backward-compat) ───────────────────────────────────────

    def generate_csv_content(self, job: Job) -> str:
        import csv
        headers = self.get_headers()
        data = self.get_data(job)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(headers)
        for item in data:
            writer.writerow(self.format_row(item))
        content = out.getvalue()
        out.close()
        return content

    def generate_csv_response(self, job: Job, filename: str = None) -> StreamingHttpResponse:
        if not filename:
            ts = timezone.now().strftime("%Y%m%d_%H%M%S")
            filename = f"scorecard_{job.id}_{ts}.csv"

        def _stream():
            content = self.generate_csv_content(job)
            yield content.encode("utf-8")

        resp = StreamingHttpResponse(_stream(), content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp

    # ── Sheet builders ───────────────────────────────────────────────────────

    def _add_validation_sheet(self, wb) -> None:
        """
        Create a hidden '_Validation' sheet that supplies the dropdown lists
        for Action, Severity, and Category columns in Error Details.

        Using a named-range reference (' _Validation'!$A$2:$A$4) instead of an
        inline comma-separated string keeps the dropdown arrows visible in all
        Excel/LibreOffice versions.
        """
        ws = wb.create_sheet(title="_Validation")

        # Column A – Action choices
        ws.cell(row=1, column=1, value="Action")
        for i, val in enumerate(["Accepted", "Rejected", "Edited"], 2):
            ws.cell(row=i, column=1, value=val)

        # Column B – Severity choices
        ws.cell(row=1, column=2, value="Severity")
        for i, val in enumerate(["Critical", "Major", "Minor"], 2):
            ws.cell(row=i, column=2, value=val)

        # Column C – Category choices (common LQA error categories)
        ws.cell(row=1, column=3, value="Category")
        categories = [
            "Accuracy", "Fluency", "Terminology", "Style",
            "Grammar", "Punctuation", "Consistency", "Completeness", "Other",
        ]
        for i, val in enumerate(categories, 2):
            ws.cell(row=i, column=3, value=val)

        ws.sheet_state = "hidden"

    def _create_overview_sheet(
        self, ws, job: Job, data: List[Dict[str, Any]],
        action_col_letter: str = None,
        category_col_letter: str = None,
        severity_col_letter: str = None,
        segment_col_letter: str = None,
        last_data_row: int = 1000,
    ) -> None:
        """
        Overview sheet: matches the sample scorecard layout.
        Left panel  → sample metrics (segments, words, errors).
        Right panel → quality score (WEP, EPT, score, pass/fail).
        Below       → action breakdown, error by category, error by severity.

        Action counts use live Excel formulas referencing 'Error Details' so
        that when the user changes the Action dropdown in that sheet the totals
        update automatically without re-downloading.
        """
        from django.utils import timezone as tz

        # ── style constants ──────────────────────────────────────────────────
        WHITE       = "FFFFFF"
        DARK_BLUE   = "1F4E78"
        MID_BLUE    = "2E75B6"
        SLATE       = "2E4057"
        LABEL_BG    = "D9E1F2"
        VALUE_BG    = "FAFAFA"
        CAT_BG      = "EEF4FF"
        GREEN_PASS  = "375623"
        RED_FAIL    = "C00000"
        ORANGE_WARN = "ED7D31"

        def _fill(hex_col: str) -> PatternFill:
            return PatternFill(start_color=hex_col, end_color=hex_col, fill_type="solid")

        def _font(bold=False, size=10, color="1F2D3D", italic=False):
            return Font(bold=bold, size=size, color=color, italic=italic)

        thin_border = Border(
            left=Side(style="thin", color="B0BEC5"),
            right=Side(style="thin", color="B0BEC5"),
            top=Side(style="thin", color="B0BEC5"),
            bottom=Side(style="thin", color="B0BEC5"),
        )
        thick_border = Border(
            left=Side(style="medium", color=DARK_BLUE),
            right=Side(style="medium", color=DARK_BLUE),
            top=Side(style="medium", color=DARK_BLUE),
            bottom=Side(style="medium", color=DARK_BLUE),
        )
        center  = Alignment(horizontal="center", vertical="center", wrap_text=True)
        left_al = Alignment(horizontal="left",   vertical="center", wrap_text=True)

        NUM_COLS = 8

        # ── helper closures ──────────────────────────────────────────────────
        def merge_row(r, value, font, fill, height=None):
            c = ws.cell(row=r, column=1, value=value)
            c.font = font; c.fill = fill; c.alignment = center; c.border = thick_border
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NUM_COLS)
            if height:
                ws.row_dimensions[r].height = height
            return r + 1

        def section_hdr(r, label):
            return merge_row(r, label, _font(bold=True, size=11, color=WHITE), _fill(MID_BLUE), height=22)

        def write_kv(r, c, label, value, vfill=None):
            lc = ws.cell(row=r, column=c,   value=label)
            lc.font = _font(bold=True); lc.fill = _fill(LABEL_BG)
            lc.alignment = left_al; lc.border = thin_border
            vc = ws.cell(row=r, column=c+1, value=value)
            vc.font = _font(); vc.fill = _fill(vfill or VALUE_BG)
            vc.alignment = center; vc.border = thin_border

        def tbl_hdr(r, col_labels):
            for i, h in enumerate(col_labels, 1):
                c = ws.cell(row=r, column=i, value=h)
                c.font = _font(bold=True); c.fill = _fill(LABEL_BG)
                c.alignment = center; c.border = thin_border
            return r + 1

        # ── load metrics ─────────────────────────────────────────────────────
        metrics = self._calculate_summary_metrics(data)

        quality_result = None
        if self.quality_stage_key:
            try:
                from apps.quality.models import QualityResult
                quality_result = QualityResult.objects.filter(
                    job=job, stage=self.quality_stage_key
                ).first()
            except Exception:
                pass

        # "Total Segments" = every segment the user selected for AI processing,
        # NOT just segments where errors were flagged.
        # Primary source: AIProcessingQueue.total_segments_count — the cached
        # segment count set at queue creation and refreshed during AI processing.
        # Fallback: metrics["unique_segments"] / AIProcessingResult count, which
        # preserves the pre-fix behavior for legacy jobs whose queue row
        # predates the cache so they don't suddenly show 0.
        _queue = AIProcessingQueue.objects.filter(job=job).first()
        total_job_segs = _queue.total_segments_count if (_queue and _queue.total_segments_count) else 0
        if not total_job_segs:
            total_job_segs = (
                metrics["unique_segments"]
                or AIProcessingResult.objects.filter(job=job).count()
            )
        total_words = getattr(job, "total_words_count", 0) or 0

        if quality_result:
            score         = quality_result.score_percent or 0.0
            is_pass       = quality_result.is_pass
            ept           = quality_result.ept or 0.0
            wep           = quality_result.wep or 0.0
            pass_threshold= float(getattr(quality_result.framework, "pass_threshold", 90) or 90)
            qr_details    = quality_result.details or {}
            total_errors  = qr_details.get("total_errors", metrics["confirmed_errors"])
        else:
            total_errors   = metrics["confirmed_errors"]
            segs_with_errs = metrics["segments_with_errors"]
            error_rate     = (segs_with_errs / total_job_segs * 100) if total_job_segs > 0 else 0
            score          = max(0.0, 100.0 - error_rate)
            if total_errors > 0 and score >= 100.0:
                score = 99.99
            is_pass        = score >= 90.0
            ept            = (total_errors / total_words * 1000) if total_words > 0 else 0.0
            wep            = ept
            pass_threshold = 90.0

        row = 1

        # ── title banner ─────────────────────────────────────────────────────
        row = merge_row(
            row,
            f"LQA QUALITY SCORECARD  —  {self.stage_name}",
            _font(bold=True, size=16, color=WHITE),
            _fill(DARK_BLUE),
            height=42,
        )
        if self.stage_desc:
            row = merge_row(row, self.stage_desc,
                            _font(italic=True, size=9, color=WHITE), _fill(SLATE), height=26)
        row = merge_row(
            row,
            f"Generated: {tz.now().strftime('%Y-%m-%d %H:%M UTC')}  |  Job #{job.id}: {job.name}",
            _font(italic=True, size=9, color=WHITE), _fill(MID_BLUE),
        )
        row += 1  # blank spacer

        # ── two-panel metric/score section ───────────────────────────────────
        # Left panel header
        lhdr = ws.cell(row=row, column=1, value="SAMPLE METRICS")
        lhdr.font = _font(bold=True, size=11, color=WHITE)
        lhdr.fill = _fill(MID_BLUE); lhdr.alignment = center; lhdr.border = thin_border
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)

        # Right panel header
        rhdr = ws.cell(row=row, column=5, value="QUALITY SCORE")
        rhdr.font = _font(bold=True, size=11, color=WHITE)
        rhdr.fill = _fill(MID_BLUE); rhdr.alignment = center; rhdr.border = thin_border
        ws.merge_cells(start_row=row, start_column=5, end_row=row, end_column=NUM_COLS)
        ws.row_dimensions[row].height = 22
        row += 1

        # ── Live-formula helpers (used here AND in Action Breakdown below) ──────
        def _action_formula(label: str):
            """Return a live COUNTIF formula string or a static int fallback."""
            if action_col_letter:
                rng = f"'Error Details'!${action_col_letter}$2:${action_col_letter}${last_data_row}"
                return f'=COUNTIF({rng},"{label}")'
            return metrics["action_counts"].get(label, 0)

        def _confirmed_formula():
            """Live count of Accepted + Edited, or static fallback."""
            if action_col_letter:
                rng = f"'Error Details'!${action_col_letter}$2:${action_col_letter}${last_data_row}"
                return f'=COUNTIF({rng},"Accepted")+COUNTIF({rng},"Edited")'
            return metrics["confirmed_errors"]

        confirmed_val = _confirmed_formula()

        # Row A – Total Segments | WEP (will be overwritten with live formula)
        row_a = row
        write_kv(row, 1, "Total Segments",         total_job_segs)
        write_kv(row, 5, "WEP (Confirmed Errors)",  f"{wep:.4f}")
        row += 1

        # Row B – Total Words | EPT (will be overwritten with live formula)
        row_b = row
        write_kv(row, 1, "Total Words (Source)",    total_words)
        write_kv(row, 5, "EPT (Errors/1000 wds)",   f"{ept:.4f}")
        row += 1

        # Row C – Segments with Errors | Score (will be overwritten with live formula)
        row_c = row
        write_kv(row, 1, "Segments with Errors",    metrics["segments_with_errors"])
        write_kv(row, 5, "Score",                    f"{score:.2f}%")
        row += 1

        # Row D – Confirmed errors (live COUNTIF) | PASS/FAIL result (live)
        row_d = row
        write_kv(row, 1, "Total Errors (Confirmed)", confirmed_val)

        verdict = "PASS" if is_pass else "FAIL"
        v_fill  = GREEN_PASS if is_pass else (ORANGE_WARN if score >= pass_threshold - 5 else RED_FAIL)
        badge_lbl = ws.cell(row=row, column=5, value="Result")
        badge_lbl.font = _font(bold=True); badge_lbl.fill = _fill(LABEL_BG)
        badge_lbl.alignment = left_al; badge_lbl.border = thin_border
        badge_val = ws.cell(row=row, column=6, value=verdict)
        badge_val.font = _font(bold=True, size=12, color=WHITE)
        badge_val.fill = _fill(v_fill); badge_val.alignment = center; badge_val.border = thick_border

        ws.cell(row=row, column=7, value="Pass Threshold").font = _font(bold=True)
        ws.cell(row=row, column=7).fill = _fill(LABEL_BG)
        ws.cell(row=row, column=7).alignment = left_al
        ws.cell(row=row, column=7).border = thin_border
        ws.cell(row=row, column=8, value=f"{pass_threshold:.0f}%").font = _font()
        ws.cell(row=row, column=8).fill = _fill(VALUE_BG)
        ws.cell(row=row, column=8).alignment = center
        ws.cell(row=row, column=8).border = thin_border
        row += 2  # data row + spacer

        # ── Override metric cells with live Excel formulas ─────────────────
        # All key metrics update automatically when the user changes Action
        # dropdowns in the Error Details sheet.
        if action_col_letter:
            wep_addr   = f"F{row_a}"
            words_addr = f"B{row_b}"
            score_addr = f"F{row_c}"
            segs_addr  = f"B{row_a}"   # Total Segments cell
            threshold_addr = f"H{row_d}"  # Pass Threshold cell
            action_rng = (
                f"'Error Details'!${action_col_letter}$2"
                f":${action_col_letter}${last_data_row}"
            )

            # WEP: live count of confirmed (Accepted + Edited) errors
            ws.cell(row=row_a, column=6).value = (
                f'=COUNTIF({action_rng},"Accepted")+COUNTIF({action_rng},"Edited")'
            )

            # EPT: live — updates as WEP changes
            ws.cell(row=row_b, column=6).value = (
                f'=IF({words_addr}>0,ROUND({wep_addr}/{words_addr}*1000,2),0)'
            )

            # Score and PASS/FAIL are kept as STATIC system values.
            # Excel formulas always evaluate on file open — there is no way
            # to defer them until the user edits something.  Putting a formula
            # here would immediately overwrite the correct system score with
            # an approximation, even before the user touches anything.
            # WEP, EPT, action counts, category/severity breakdowns are safe
            # as live formulas because they count the current data which IS
            # correct on initial download.

        # ── Action Breakdown (live formulas) ──────────────────────────────────
        row = section_hdr(row, f"ACTION BREAKDOWN  —  {self.stage_name.upper()}")
        row = section_hdr(row, "⚡ These counts update automatically when you change Action values in the Error Details sheet")

        action_display = [
            ("Accepted", "C8E6C9"),
            ("Rejected", "FFCDD2"),
            ("Edited",   "FFF9C4"),
            ("Pending",  "F5F5F5"),
        ]
        col = 1
        for label, fill_hex in action_display:
            if col > NUM_COLS - 1:
                break
            lc = ws.cell(row=row, column=col,   value=label)
            lc.font = _font(bold=True); lc.fill = _fill(LABEL_BG)
            lc.alignment = left_al; lc.border = thin_border
            vc = ws.cell(row=row, column=col+1, value=_action_formula(label))
            vc.font = _font(); vc.fill = _fill(fill_hex)
            vc.alignment = center; vc.border = thin_border
            col += 2
        row += 2  # data + spacer

        # ── Errors by Category ───────────────────────────────────────────────
        row = section_hdr(row, "ERRORS BY CATEGORY")
        row = tbl_hdr(row, ["Category", "Detected", "Confirmed", "Rejected", "% of Detected", "", "", ""])
        total_det = metrics["total_detected_errors"]
        # Live-formula ranges for Category and Action columns
        _cat_rng = (
            f"'Error Details'!${category_col_letter}$2:${category_col_letter}${last_data_row}"
            if category_col_letter else None
        )
        _act_rng_cat = (
            f"'Error Details'!${action_col_letter}$2:${action_col_letter}${last_data_row}"
            if action_col_letter else None
        )
        if metrics["errors_by_category"]:
            for cat in sorted(metrics["errors_by_category"]):
                det  = metrics["errors_by_category"][cat]
                conf = metrics["confirmed_by_category"].get(cat, 0)
                rej  = det - conf
                pct  = f"{(det / total_det * 100):.1f}%" if total_det > 0 else "0.0%"
                if _cat_rng and _act_rng_cat:
                    _c = cat.replace('"', '""')   # escape embedded quotes
                    # Detected: live count of errors in this category
                    det = f'=COUNTIF({_cat_rng},"{_c}")'
                    conf = (
                        f'=COUNTIFS({_cat_rng},"{_c}",{_act_rng_cat},"Accepted")'
                        f'+COUNTIFS({_cat_rng},"{_c}",{_act_rng_cat},"Edited")'
                    )
                    rej = f'=COUNTIFS({_cat_rng},"{_c}",{_act_rng_cat},"Rejected")'
                    # % of Detected: this category's detected / total detected errors
                    det_addr = f"B{row}"  # Detected cell for this row
                    total_det_formula = f"COUNTA({_cat_rng})"
                    pct = f'=IF({total_det_formula}>0,ROUND({det_addr}/{total_det_formula}*100,1)&"%","0.0%")'
                for ci, val in enumerate([cat, det, conf, rej, pct], 1):
                    c = ws.cell(row=row, column=ci, value=val)
                    c.font = _font(); c.fill = _fill(CAT_BG)
                    c.alignment = (center if ci > 1 else left_al); c.border = thin_border
                row += 1
        else:
            ws.cell(row=row, column=1, value="No errors detected").font = Font(italic=True, size=10)
            row += 1
        row += 1  # spacer

        # ── Errors by Severity ───────────────────────────────────────────────
        row = section_hdr(row, "ERRORS BY SEVERITY")
        row = tbl_hdr(row, ["Severity", "Detected", "Confirmed", "Weight", "Weighted Score", "", "", ""])
        sev_weights = {"Critical": 3, "Major": 2, "Minor": 1}
        sev_fills   = {
            "Critical": "FCE4E4",
            "Major":    "FFF3CD",
            "Minor":    "E8F5E9",
        }
        # Live-formula ranges for Severity and Action columns
        _sev_rng = (
            f"'Error Details'!${severity_col_letter}$2:${severity_col_letter}${last_data_row}"
            if severity_col_letter else None
        )
        _act_rng_sev = (
            f"'Error Details'!${action_col_letter}$2:${action_col_letter}${last_data_row}"
            if action_col_letter else None
        )
        if metrics["errors_by_severity"]:
            for sev in ["Critical", "Major", "Minor"]:
                if sev not in metrics["errors_by_severity"]:
                    continue
                det    = metrics["errors_by_severity"][sev]
                conf   = metrics["confirmed_by_severity"].get(sev, 0)
                wt     = sev_weights.get(sev, 1)
                wscore = conf * wt
                bg     = sev_fills.get(sev, VALUE_BG)
                if _sev_rng and _act_rng_sev:
                    # Detected: live count of errors with this severity
                    det = f'=COUNTIF({_sev_rng},"{sev}")'
                    conf = (
                        f'=COUNTIFS({_sev_rng},"{sev}",{_act_rng_sev},"Accepted")'
                        f'+COUNTIFS({_sev_rng},"{sev}",{_act_rng_sev},"Edited")'
                    )
                    # Weighted score references the Confirmed cell (col C = column 3)
                    wscore = f'={get_column_letter(3)}{row}*{wt}'
                for ci, val in enumerate([sev, det, conf, wt, wscore], 1):
                    c = ws.cell(row=row, column=ci, value=val)
                    c.font = _font(); c.fill = _fill(bg)
                    c.alignment = (center if ci > 1 else left_al); c.border = thin_border
                row += 1
        else:
            ws.cell(row=row, column=1, value="No errors detected").font = Font(italic=True, size=10)
            row += 1

        # ── column widths ─────────────────────────────────────────────────────
        for col_letter, width in {
            "A": 32, "B": 16, "C": 20, "D": 14,
            "E": 28, "F": 16, "G": 22, "H": 16,
        }.items():
            ws.column_dimensions[col_letter].width = width

    def _create_details_sheet(
        self, ws, headers: List[str], data: List[Dict[str, Any]],
        action_col_letter: str = None,
        last_data_row: int = None,
    ) -> None:
        """
        Error Details sheet: one row per error.

        Features:
        - Rows for the same segment share alternating background colour.
        - Cells that are identical for all errors in a segment (Source, Target,
          TB_Matches, Edited_Target, Segment_ID) are merged vertically.
        - The 'Action' column gets a dropdown from the hidden _Validation sheet.
        - FormulaRule conditional formatting on Action column so colours update
          live when the user changes the dropdown in the downloaded Excel file:
            green  = Accepted
            red    = Rejected
            yellow = Edited
        - Row 1 is frozen (freeze panes at A2).
        """
        hdr_font  = Font(bold=True, color="FFFFFF")
        hdr_fill  = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        thin_border = Border(
            left=Side(style="thin"),  right=Side(style="thin"),
            top=Side(style="thin"),   bottom=Side(style="thin"),
        )

        # Alternating segment colours (green / blue-tinted)
        seg_fills = [
            PatternFill(start_color="D4F4D4", end_color="D4F4D4", fill_type="solid"),
            PatternFill(start_color="E3F2FD", end_color="E3F2FD", fill_type="solid"),
        ]
        action_fills = {
            k: PatternFill(start_color=v, end_color=v, fill_type="solid")
            for k, v in _ACTION_FILLS.items()
        }
        value_font  = Font(size=10, color="1F2D3D")
        wrap_al     = Alignment(wrap_text=True, vertical="top")
        center_wrap = Alignment(wrap_text=True, vertical="center", horizontal="center")

        # Freeze header row
        ws.freeze_panes = "A2"

        # Write header row
        ws.row_dimensions[1].height = 30
        for col_num, hdr in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_num, value=hdr)
            cell.font = hdr_font; cell.fill = hdr_fill
            cell.alignment = hdr_align; cell.border = thin_border

        # Find the Action column index for initial static fill (FormulaRule will
        # override dynamically when the user edits the dropdown in Excel).
        action_col_idx = next(
            (i for i, h in enumerate(headers, 1) if h == "Action"), None
        )

        # Columns to merge vertically when consecutive rows share a segment
        _SHARED_HDR = {"Segment_ID", "Source", "Target", "TB_Matches", "Edited_Target"}
        shared_col_indices = [i for i, h in enumerate(headers, 1) if h in _SHARED_HDR]

        # Pre-seed max widths with header lengths — updated inline during write (no re-read pass)
        col_max_widths = [len(hdr) for hdr in headers]

        # Write error rows + track segment groups for vertical cell merging
        prev_seg_id   = None
        seg_color_idx = -1
        seg_start_row = 2
        seg_groups: List[Tuple[Any, int, int]] = []   # (seg_id, start_row, end_row)

        for row_num, item in enumerate(data, 2):
            seg_id = item.get("segment_id")
            if seg_id != prev_seg_id:
                if prev_seg_id is not None:
                    seg_groups.append((prev_seg_id, seg_start_row, row_num - 1))
                seg_color_idx = (seg_color_idx + 1) % 2
                prev_seg_id   = seg_id
                seg_start_row = row_num

            row_fill = seg_fills[seg_color_idx]
            row_data = self.format_row(item)

            for col_num, value in enumerate(row_data, 1):
                cell = ws.cell(row=row_num, column=col_num, value=value)
                cell.font      = value_font
                cell.border    = thin_border
                cell.alignment = wrap_al
                if action_col_idx and col_num == action_col_idx:
                    action = item.get("action", "Pending")
                    cell.fill = action_fills.get(action, row_fill)
                else:
                    cell.fill = row_fill
                # Track column width during write — avoids a second O(cols×rows) read pass
                if value:
                    first_line = str(value).split("\n")[0]
                    w = len(first_line)
                    if w > col_max_widths[col_num - 1]:
                        col_max_widths[col_num - 1] = w

        # Close last segment group
        if prev_seg_id is not None:
            seg_groups.append((prev_seg_id, seg_start_row, len(data) + 1))

        # ── Merge shared columns for segments with multiple errors ─────────────
        # openpyxl's merged_cells.add() calls __contains__ which is O(n) per add,
        # producing O(n²) total when merging thousands of ranges.
        # Bypass it by writing directly to the ranges set — same result, O(1) per merge.
        for _, start_r, end_r in seg_groups:
            if start_r < end_r:   # segment spans more than one error row
                for col_idx in shared_col_indices:
                    coord = f"{get_column_letter(col_idx)}{start_r}:{get_column_letter(col_idx)}{end_r}"
                    mcr = MergedCellRange(ws, coord)
                    ws.merged_cells.ranges.add(mcr)   # O(1) set insert, skips O(n) contains scan
                    ws._clean_merge_range(mcr)
                    # openpyxl clears alignment on merge — re-apply
                    ws.cell(row=start_r, column=col_idx).alignment = center_wrap

        # ── FormulaRule conditional formatting on Action column ───────────────
        # Formulas use an absolute-column / relative-row reference so that Excel
        # evaluates each row independently.  Colours update automatically when
        # the user picks a different value from the dropdown.
        eff_last = last_data_row if last_data_row else max(len(data) + 1, 2)
        if action_col_letter:
            action_range = f"{action_col_letter}2:{action_col_letter}{eff_last}"
            ws.conditional_formatting.add(
                action_range,
                FormulaRule(
                    formula=[f'${action_col_letter}2="Accepted"'],
                    fill=PatternFill(start_color="C8E6C9", end_color="C8E6C9", fill_type="solid"),
                ),
            )
            ws.conditional_formatting.add(
                action_range,
                FormulaRule(
                    formula=[f'${action_col_letter}2="Rejected"'],
                    fill=PatternFill(start_color="FFCDD2", end_color="FFCDD2", fill_type="solid"),
                ),
            )
            ws.conditional_formatting.add(
                action_range,
                FormulaRule(
                    formula=[f'${action_col_letter}2="Edited"'],
                    fill=PatternFill(start_color="FFF9C4", end_color="FFF9C4", fill_type="solid"),
                ),
            )

        # ── Dropdown validation on every "Action" column ─────────────────────
        for col_idx, hdr in enumerate(headers, 1):
            if hdr == "Action" or hdr.endswith("_Action"):
                col_letter = get_column_letter(col_idx)
                dv = DataValidation(
                    type="list",
                    formula1="_Validation!$A$2:$A$4",
                    allow_blank=True,
                    showDropDown=False,       # False = show the drop-arrow in Excel
                    showErrorMessage=True,
                    error="Choose: Accepted, Rejected or Edited",
                    errorTitle="Invalid value",
                )
                ws.add_data_validation(dv)
                dv.sqref = f"{col_letter}2:{col_letter}{eff_last}"

        # ── Auto-fit column widths (capped at 52 chars) ───────────────────────
        # Widths were tracked during the write loop above — no second pass needed.
        for col_num in range(1, len(headers) + 1):
            col_letter = get_column_letter(col_num)
            ws.column_dimensions[col_letter].width = min(col_max_widths[col_num - 1] + 2, 52)


# ──────────────────────────────────────────────────────────────────────────────
# Stage generators
# ──────────────────────────────────────────────────────────────────────────────

class AIResultsScorecardGenerator(ScorecardGenerator):
    """AI Processing stage — all detected errors, no human decisions yet."""

    stage_name        = "AI Processing"
    stage_label       = "ai_processing"
    stage_desc        = ("AI-detected errors are listed below. No reviewer actions "
                         "have been taken yet. All errors are candidates for review.")
    quality_stage_key = "ai_processing"

    def get_headers(self) -> List[str]:
        return [
            "Segment_ID", "Source", "Target", "TB_Matches", "Edited_Target",
            "Category", "Severity", "Rationale", "Action",
        ]

    def get_data(self, job: Job) -> List[Dict[str, Any]]:
        ai_results = (
            AIProcessingResult.objects.filter(job=job)
            .order_by("segment_order")
        )
        tb_map: Dict[int, list] = {}
        for m in TermBaseMatch.objects.filter(job=job):
            tb_map.setdefault(m.segment_order, []).append(m)

        data: List[Dict[str, Any]] = []
        for res in ai_results:
            tb_str = _fmt_tb(tb_map.get(res.segment_order, []))
            edited_target = res.edited_target or res.original_target or ""
            for idx in range(1, 4):
                category = getattr(res, f"error_{idx}_category", "") or ""
                severity = getattr(res, f"error_{idx}_severity", "") or ""
                if not category:
                    continue
                data.append({
                    "segment_id":   res.segment_order,
                    "source_text":  _strip_placeholders(res.original_source),
                    "target_text":  _strip_placeholders(res.original_target),
                    "tb_matches":   tb_str,
                    "edited_target": _strip_placeholders(edited_target),
                    "category":     category,
                    "severity":     severity,
                    "rationale":    _resolve_rationale(res, idx),
                    "action":       "Pending",
                })
        data = _drop_empty_rows(data)
        logger.info(f"AI scorecard: {len(data)} error rows for job {job.id}")
        return data

    def format_row(self, item: Dict[str, Any]) -> List[str]:
        return [
            str(item["segment_id"]),
            item["source_text"],
            item["target_text"],
            item["tb_matches"],
            item["edited_target"],
            item["category"],
            item["severity"],
            item["rationale"],
            item["action"],
        ]


class FirstReviewScorecardGenerator(ScorecardGenerator):
    """First Review stage — R1's per-error accept / reject / edit decisions."""

    stage_name        = "First Review (Reviewer 1)"
    stage_label       = "first_review"
    stage_desc        = ("Reviewer 1 confirmed, rejected, or edited each AI-detected error. "
                         "Accepted and Modified errors count toward the quality score.")
    quality_stage_key = "reviewer_1"

    def get_headers(self) -> List[str]:
        return [
            "Segment_ID", "Source", "Target", "TB_Matches", "Edited_Target",
            "Category", "Severity", "Rationale", "Action",
        ]

    def get_data(self, job: Job) -> List[Dict[str, Any]]:
        ai_results = (
            AIProcessingResult.objects.filter(job=job)
            .order_by("segment_order")
        )
        fr_map: Dict[int, FirstReview] = {
            fr.segment_order: fr
            for fr in FirstReview.objects.filter(job=job)
        }
        tb_map: Dict[int, list] = {}
        for m in TermBaseMatch.objects.filter(job=job):
            tb_map.setdefault(m.segment_order, []).append(m)

        data: List[Dict[str, Any]] = []
        for res in ai_results:
            fr = fr_map.get(res.segment_order)
            tb_str = _fmt_tb(tb_map.get(res.segment_order, []))
            final_target = (
                (fr.get_final_target_text() if fr else None)
                or res.edited_target or res.original_target or ""
            )
            for idx in range(1, 4):
                if fr:
                    category   = getattr(fr, f"error_{idx}_category", "") or getattr(res, f"error_{idx}_category", "") or ""
                    severity   = getattr(fr, f"error_{idx}_severity", "") or getattr(res, f"error_{idx}_severity", "") or ""
                    per_action = getattr(fr, f"action_{idx}", "pending") or "pending"
                    raw_action = _resolve_action(per_action, fr.action or "pending")
                else:
                    category   = getattr(res, f"error_{idx}_category", "") or ""
                    severity   = getattr(res, f"error_{idx}_severity", "") or ""
                    raw_action = "pending"

                if not category:
                    continue

                data.append({
                    "segment_id":    res.segment_order,
                    "source_text":   _strip_placeholders(res.original_source),
                    "target_text":   _strip_placeholders(res.original_target),
                    "tb_matches":    tb_str,
                    "edited_target": _strip_placeholders(final_target),
                    "category":      category,
                    "severity":      severity,
                    "rationale":     _resolve_rationale(res, idx, first_review=fr),
                    "action":        _fmt_action(raw_action),
                })
        data = _drop_empty_rows(data)
        logger.info(f"R1 scorecard: {len(data)} error rows for job {job.id}")
        return data

    def format_row(self, item: Dict[str, Any]) -> List[str]:
        return [
            str(item["segment_id"]),
            item["source_text"],
            item["target_text"],
            item["tb_matches"],
            item["edited_target"],
            item["category"],
            item["severity"],
            item["rationale"],
            item["action"],
        ]


class TranslatorScorecardGenerator(ScorecardGenerator):
    """Translator Review stage — per-error agree / disagree decisions."""

    stage_name        = "Translator Review"
    stage_label       = "translator"
    stage_desc        = ("Translator reviewed errors confirmed by Reviewer 1. "
                         "Score is inherited from R1. Disputed errors go to Reviewer 2.")
    quality_stage_key = "translator"

    def get_headers(self) -> List[str]:
        return [
            "Segment_ID", "Source", "Target", "TB_Matches", "Edited_Target",
            "Category", "Severity", "Rationale",
            "Reviewer1_Action", "Action", "Comment",
        ]

    def get_data(self, job: Job) -> List[Dict[str, Any]]:
        translations = (
            Translation.objects.filter(job=job)
            .select_related("job", "first_review", "first_review__ai_processing_result")
            .order_by("segment_order")
        )
        tb_map: Dict[int, list] = {}
        for m in TermBaseMatch.objects.filter(job=job):
            tb_map.setdefault(m.segment_order, []).append(m)

        data: List[Dict[str, Any]] = []
        for trans in translations:
            fr       = trans.first_review
            ai_res   = fr.ai_processing_result if fr else None
            tb_str   = _fmt_tb(tb_map.get(trans.segment_order, []))
            comment  = trans.comment or ""

            final_target = (
                trans.get_final_target_text()
                or (fr.get_final_target_text() if fr else None)
                or (ai_res.edited_target if ai_res else None)
                or (ai_res.original_target if ai_res else "")
                or ""
            )

            for idx in range(1, 4):
                if fr:
                    r1_per      = getattr(fr,     f"action_{idx}", "pending") or "pending"
                    r1_raw      = _resolve_action(r1_per, fr.action or "pending")
                elif ai_res:
                    r1_raw      = "pending"
                else:
                    continue

                # Only include errors R1 confirmed (accepted or edited)
                if r1_raw not in ("accept", "edit"):
                    continue

                # Use Translation's get_final methods to pick up edited values
                # (cascades: Translation → FirstReview → AI)
                method_cat = f"get_final_error_{idx}_category"
                method_sev = f"get_final_error_{idx}_severity"
                category = (
                    getattr(trans, method_cat)() if hasattr(trans, method_cat)
                    else (getattr(fr, f"error_{idx}_category", "") if fr else "") or ""
                )
                if not category and fr:
                    category = getattr(fr, f"error_{idx}_category", "") or ""
                if not category and ai_res:
                    category = getattr(ai_res, f"error_{idx}_category", "") or ""

                severity = (
                    getattr(trans, method_sev)() if hasattr(trans, method_sev)
                    else (getattr(fr, f"error_{idx}_severity", "") if fr else "") or ""
                )
                if not severity and fr:
                    severity = getattr(fr, f"error_{idx}_severity", "") or ""
                if not severity and ai_res:
                    severity = getattr(ai_res, f"error_{idx}_severity", "") or ""

                if not category:
                    continue

                rationale   = _resolve_rationale(ai_res, idx, first_review=fr)
                t_per       = getattr(trans, f"action_{idx}", "pending") or "pending"
                t_raw       = _resolve_action(t_per, trans.action or "pending")

                data.append({
                    "segment_id":    trans.segment_order,
                    "source_text":   _strip_placeholders(ai_res.original_source if ai_res else ""),
                    "target_text":   _strip_placeholders(ai_res.original_target if ai_res else ""),
                    "tb_matches":    tb_str,
                    "edited_target": _strip_placeholders(final_target),
                    "category":      category,
                    "severity":      severity,
                    "rationale":     rationale,
                    "r1_action":     _fmt_action(r1_raw),
                    "action":        _fmt_action(t_raw),
                    "comment":       comment,
                })
        data = _drop_empty_rows(data)
        logger.info(f"Translator scorecard: {len(data)} error rows for job {job.id}")
        return data

    def format_row(self, item: Dict[str, Any]) -> List[str]:
        return [
            str(item["segment_id"]),
            item["source_text"],
            item["target_text"],
            item["tb_matches"],
            item["edited_target"],
            item["category"],
            item["severity"],
            item["rationale"],
            item.get("r1_action", ""),
            item["action"],
            item.get("comment", ""),
        ]


class Reviewer2ScorecardGenerator(ScorecardGenerator):
    """
    Reviewer 2 (Reconciliation) stage.
    Includes:
      - Translator-agreed errors (action = Accepted, inherited)
      - Disputed errors with R2's per-error hold / release decision
    """

    stage_name        = "Reviewer 2 (Reconciliation)"
    stage_label       = "reviewer2"
    stage_desc        = ("Reviewer 2 resolved disputes between Reviewer 1 and the Translator. "
                         "Score includes translator-agreed errors plus errors upheld by R2.")
    quality_stage_key = "reviewer_2"

    def get_headers(self) -> List[str]:
        return [
            "Segment_ID", "Source", "Target", "TB_Matches", "Edited_Target",
            "Category", "Severity", "Rationale", "Error_Status",
            "Reviewer1_Action", "Translator_Action", "Action",
            "Translator_Comment", "Reviewer2_Comment",
        ]

    def get_data(self, job: Job) -> List[Dict[str, Any]]:
        first_reviews = (
            FirstReview.objects.filter(job=job, is_deleted=False)
            .select_related("ai_processing_result")
            .order_by("segment_order")
        )
        trans_by_fr: Dict[int, Translation] = {
            t.first_review_id: t
            for t in Translation.objects.filter(job=job, is_deleted=False)
            if t.first_review_id
        }
        r2_by_trans: Dict[int, Reviewer2] = {
            r2.translation_id: r2
            for r2 in Reviewer2.objects.filter(
                translation__first_review__job=job, is_deleted=False
            )
            if r2.translation_id
        }
        tb_map: Dict[int, list] = {}
        for m in TermBaseMatch.objects.filter(job=job):
            tb_map.setdefault(m.segment_order, []).append(m)

        data: List[Dict[str, Any]] = []
        for fr in first_reviews:
            ai_res = fr.ai_processing_result
            trans  = trans_by_fr.get(fr.id)
            r2     = r2_by_trans.get(trans.id) if trans else None
            tb_str = _fmt_tb(tb_map.get(fr.segment_order, []))

            final_target = fr.get_final_target_text() or ""
            if r2:
                final_target = r2.get_final_target_text() or final_target

            t_comment  = trans.comment if trans else ""
            r2_comment = r2.comments   if r2    else ""

            for idx in range(1, 4):
                r1_per  = getattr(fr, f"action_{idx}", "pending") or "pending"
                r1_raw  = _resolve_action(r1_per, fr.action or "pending")
                if r1_raw not in ("accept", "edit"):
                    continue

                # Resolve category / severity — cascade: R2 → Translation → FirstReview → AI
                method_cat = f"get_final_error_{idx}_category"
                method_sev = f"get_final_error_{idx}_severity"
                if r2 and hasattr(r2, method_cat):
                    category = getattr(r2, method_cat)() or ""
                elif trans and hasattr(trans, method_cat):
                    category = getattr(trans, method_cat)() or ""
                elif hasattr(fr, method_cat):
                    category = getattr(fr, method_cat)() or ""
                else:
                    category = getattr(fr, f"error_{idx}_category", "") or ""
                if not category and ai_res:
                    category = getattr(ai_res, f"error_{idx}_category", "") or ""

                if r2 and hasattr(r2, method_sev):
                    severity = getattr(r2, method_sev)() or ""
                elif trans and hasattr(trans, method_sev):
                    severity = getattr(trans, method_sev)() or ""
                elif hasattr(fr, method_sev):
                    severity = getattr(fr, method_sev)() or ""
                else:
                    severity = getattr(fr, f"error_{idx}_severity", "") or ""
                if not severity and ai_res:
                    severity = getattr(ai_res, f"error_{idx}_severity", "") or ""

                if not category:
                    continue

                rationale = _resolve_rationale(ai_res, idx, first_review=fr, reviewer2=r2)
                t_per     = getattr(trans, f"action_{idx}", "pending") if trans else "pending"
                t_raw     = _resolve_action(t_per or "pending", trans.action or "pending") if trans else "pending"
                r2_per    = getattr(r2, f"action_{idx}", "pending") if r2 else "pending"
                r2_raw    = _resolve_action(r2_per or "pending", r2.action or "pending") if r2 else "pending"

                # Determine status and display action
                if t_raw == "accept":
                    status         = "Confirmed (Translator agreed)"
                    display_action = "Accepted"
                elif t_raw == "reject" and r2_raw in ("reject", "edit"):
                    status         = "Confirmed (R2 upheld)"
                    display_action = _fmt_action(r2_raw)
                elif t_raw == "reject" and r2_raw == "accept":
                    status         = "Resolved (R2 released)"
                    display_action = "Rejected"
                else:
                    status         = "Pending"
                    display_action = "Pending"

                data.append({
                    "segment_id":        fr.segment_order,
                    "source_text":       _strip_placeholders(ai_res.original_source if ai_res else ""),
                    "target_text":       _strip_placeholders(ai_res.original_target if ai_res else ""),
                    "tb_matches":        tb_str,
                    "edited_target":     _strip_placeholders(final_target),
                    "category":          category,
                    "severity":          severity,
                    "rationale":         rationale,
                    "error_status":      status,
                    "r1_action":         _fmt_action(r1_raw),
                    "translator_action": _fmt_action(t_raw),
                    "action":            display_action,
                    "translator_comment": t_comment or "",
                    "reviewer2_comment":  r2_comment or "",
                })

        data = _drop_empty_rows(data)
        logger.info(f"R2 scorecard: {len(data)} error rows for job {job.id}")
        return data

    def format_row(self, item: Dict[str, Any]) -> List[str]:
        return [
            str(item["segment_id"]),
            item["source_text"],
            item["target_text"],
            item["tb_matches"],
            item["edited_target"],
            item["category"],
            item["severity"],
            item["rationale"],
            item.get("error_status", ""),
            item.get("r1_action", ""),
            item.get("translator_action", ""),
            item["action"],
            item.get("translator_comment", ""),
            item.get("reviewer2_comment", ""),
        ]


class ArbitratorScorecardGenerator(ScorecardGenerator):
    """
    Arbitrator (Final Decision) stage.
    Includes:
      - Translator-agreed errors (Accepted, inherited)
      - R2-resolved errors
      - Errors escalated to arbitration with Arbitrator's final decision
    """

    stage_name        = "Arbitrator (Final Decision)"
    stage_label       = "arbitrator"
    stage_desc        = ("Arbitrator made final decisions on disputed errors. "
                         "Score includes translator-agreed errors plus arbitrator-confirmed errors.")
    quality_stage_key = "arbitrator"

    def get_headers(self) -> List[str]:
        return [
            "Segment_ID", "Source", "Target", "TB_Matches", "Edited_Target",
            "Category", "Severity", "Rationale", "Error_Status",
            "Reviewer1_Action", "Translator_Action", "Reviewer2_Action", "Action",
            "Translator_Comment", "Reviewer2_Comment", "Arbitrator_Comment",
        ]

    def get_data(self, job: Job) -> List[Dict[str, Any]]:
        first_reviews = (
            FirstReview.objects.filter(job=job, is_deleted=False)
            .select_related("ai_processing_result")
            .order_by("segment_order")
        )
        trans_by_fr: Dict[int, Translation] = {
            t.first_review_id: t
            for t in Translation.objects.filter(job=job, is_deleted=False)
            if t.first_review_id
        }
        r2_by_trans: Dict[int, Reviewer2] = {
            r2.translation_id: r2
            for r2 in Reviewer2.objects.filter(
                translation__first_review__job=job, is_deleted=False
            )
            if r2.translation_id
        }
        arb_by_r2: Dict[int, Arbitrator] = {
            arb.reviewer2_review_id: arb
            for arb in Arbitrator.objects.filter(job=job, is_deleted=False)
            if arb.reviewer2_review_id
        }
        tb_map: Dict[int, list] = {}
        for m in TermBaseMatch.objects.filter(job=job):
            tb_map.setdefault(m.segment_order, []).append(m)

        data: List[Dict[str, Any]] = []
        for fr in first_reviews:
            ai_res  = fr.ai_processing_result
            trans   = trans_by_fr.get(fr.id)
            r2      = r2_by_trans.get(trans.id) if trans else None
            arb     = arb_by_r2.get(r2.id)      if r2    else None
            tb_str  = _fmt_tb(tb_map.get(fr.segment_order, []))

            final_target = fr.get_final_target_text() or ""
            if r2:
                final_target = r2.get_final_target_text() or final_target
            if arb:
                final_target = arb.get_final_target_text() or final_target

            t_comment   = trans.comment    if trans else ""
            r2_comment  = r2.comments      if r2    else ""
            arb_comment = arb.comments     if arb   else ""

            for idx in range(1, 4):
                r1_per  = getattr(fr, f"action_{idx}", "pending") or "pending"
                r1_raw  = _resolve_action(r1_per, fr.action or "pending")
                if r1_raw not in ("accept", "edit"):
                    continue

                # Resolve category / severity — cascade: Arb → R2 → Translation → FirstReview → AI
                method_cat = f"get_final_error_{idx}_category"
                method_sev = f"get_final_error_{idx}_severity"
                if arb and hasattr(arb, method_cat):
                    category = getattr(arb, method_cat)() or ""
                elif r2 and hasattr(r2, method_cat):
                    category = getattr(r2, method_cat)() or ""
                elif trans and hasattr(trans, method_cat):
                    category = getattr(trans, method_cat)() or ""
                elif hasattr(fr, method_cat):
                    category = getattr(fr, method_cat)() or ""
                else:
                    category = getattr(fr, f"error_{idx}_category", "") or ""
                if not category and ai_res:
                    category = getattr(ai_res, f"error_{idx}_category", "") or ""

                if arb and hasattr(arb, method_sev):
                    severity = getattr(arb, method_sev)() or ""
                elif r2 and hasattr(r2, method_sev):
                    severity = getattr(r2, method_sev)() or ""
                elif trans and hasattr(trans, method_sev):
                    severity = getattr(trans, method_sev)() or ""
                elif hasattr(fr, method_sev):
                    severity = getattr(fr, method_sev)() or ""
                else:
                    severity = getattr(fr, f"error_{idx}_severity", "") or ""
                if not severity and ai_res:
                    severity = getattr(ai_res, f"error_{idx}_severity", "") or ""

                if not category:
                    continue

                rationale = _resolve_rationale(ai_res, idx, first_review=fr, reviewer2=r2, arbitrator=arb)
                t_per     = getattr(trans, f"action_{idx}", "pending") if trans else "pending"
                t_raw     = _resolve_action(t_per or "pending", trans.action or "pending") if trans else "pending"
                r2_per    = getattr(r2, f"action_{idx}", "pending") if r2 else "pending"
                r2_raw    = _resolve_action(r2_per or "pending", r2.action or "pending") if r2 else "pending"
                arb_per   = getattr(arb, f"action_{idx}", "pending") if arb else "pending"
                arb_raw   = _resolve_action(arb_per or "pending", arb.action or "pending") if arb else "pending"

                # Determine final status and display action
                if t_raw == "accept":
                    status         = "Confirmed (Translator agreed)"
                    display_action = "Accepted"
                elif t_raw == "reject" and r2_raw == "accept":
                    status         = "Resolved (R2 released)"
                    display_action = "Rejected"
                elif t_raw == "reject" and r2_raw in ("reject", "edit") and arb_raw in ("accept", "edit"):
                    status         = "Confirmed (Arbitrator upheld)"
                    display_action = _fmt_action(arb_raw)
                elif t_raw == "reject" and r2_raw in ("reject", "edit") and arb_raw == "reject":
                    status         = "Resolved (Arbitrator released)"
                    display_action = "Rejected"
                else:
                    status         = "Pending"
                    display_action = "Pending"

                data.append({
                    "segment_id":          fr.segment_order,
                    "source_text":         _strip_placeholders(ai_res.original_source if ai_res else ""),
                    "target_text":         _strip_placeholders(ai_res.original_target if ai_res else ""),
                    "tb_matches":          tb_str,
                    "edited_target":       _strip_placeholders(final_target),
                    "category":            category,
                    "severity":            severity,
                    "rationale":           rationale,
                    "error_status":        status,
                    "r1_action":           _fmt_action(r1_raw),
                    "translator_action":   _fmt_action(t_raw),
                    "r2_action":           _fmt_action(r2_raw),
                    "action":              display_action,
                    "translator_comment":  t_comment  or "",
                    "reviewer2_comment":   r2_comment or "",
                    "arbitrator_comment":  arb_comment or "",
                })

        data = _drop_empty_rows(data)
        logger.info(f"Arbitrator scorecard: {len(data)} error rows for job {job.id}")
        return data

    def format_row(self, item: Dict[str, Any]) -> List[str]:
        return [
            str(item["segment_id"]),
            item["source_text"],
            item["target_text"],
            item["tb_matches"],
            item["edited_target"],
            item["category"],
            item["severity"],
            item["rationale"],
            item.get("error_status", ""),
            item.get("r1_action", ""),
            item.get("translator_action", ""),
            item.get("r2_action", ""),
            item["action"],
            item.get("translator_comment", ""),
            item.get("reviewer2_comment", ""),
            item.get("arbitrator_comment", ""),
        ]


# ──────────────────────────────────────────────────────────────────────────────
# Main service façade
# ──────────────────────────────────────────────────────────────────────────────

class ScorecardService:
    """Entry point for scorecard generation — called from API views."""

    _generators: Dict[str, type] = {
        "ai_results":          AIResultsScorecardGenerator,
        "first_review_results": FirstReviewScorecardGenerator,
        "translator_results":  TranslatorScorecardGenerator,
        "reviewer2_results":   Reviewer2ScorecardGenerator,
        "arbitrator_results":  ArbitratorScorecardGenerator,
    }

    @classmethod
    def get_available_types(cls) -> List[str]:
        return list(cls._generators.keys())

    @classmethod
    def is_valid_type(cls, result_type: str) -> bool:
        return result_type in cls._generators

    @classmethod
    def generate_scorecard(
        cls, job_id: int, result_type: str, format_type: str = "csv"
    ) -> Tuple[bool, str, Optional[HttpResponse]]:
        """
        Generate and return an HTTP response for the scorecard download.

        Returns (success, message, response_or_None).
        """
        try:
            if not cls.is_valid_type(result_type):
                return (
                    False,
                    f"Unsupported result type: {result_type}. "
                    f"Available: {cls.get_available_types()}",
                    None,
                )
            try:
                job = Job.objects.get(id=job_id, is_deleted=False)
            except Job.DoesNotExist:
                return False, f"Job {job_id} not found", None

            generator = cls._generators[result_type]()
            ts        = timezone.now().strftime("%Y%m%d_%H%M%S")

            if format_type.lower() == "excel":
                filename = f"{result_type}_scorecard_{job_id}_{ts}.xlsx"
                response = generator.generate_excel_response(job, filename)
            else:
                filename = f"{result_type}_scorecard_{job_id}_{ts}.csv"
                response = generator.generate_csv_response(job, filename)

            return True, "Scorecard generated successfully", response

        except Exception as exc:
            msg = f"Error generating scorecard: {exc}"
            logger.error(msg)
            return False, msg, None

    @classmethod
    def get_scorecard_preview(
        cls, job_id: int, result_type: str, limit: int = 5
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Return a preview dict (headers + sample rows) without writing a file."""
        try:
            if not cls.is_valid_type(result_type):
                return False, f"Unsupported result type: {result_type}", None
            try:
                job = Job.objects.get(id=job_id, is_deleted=False)
            except Job.DoesNotExist:
                return False, f"Job {job_id} not found", None

            generator   = cls._generators[result_type]()
            headers     = generator.get_headers()
            all_data    = generator.get_data(job)
            sample_data = all_data[:limit]

            preview = {
                "headers":     headers,
                "sample_rows": [generator.format_row(item) for item in sample_data],
                "total_rows":  len(all_data),
                "preview_rows": len(sample_data),
                "job_info":    {"id": job.id, "name": job.name, "status": job.status},
            }
            return True, "Preview generated", preview

        except Exception as exc:
            msg = f"Error generating preview: {exc}"
            logger.error(msg)
            return False, msg, None
