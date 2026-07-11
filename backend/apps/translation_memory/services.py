"""Services for the Translation Memory ("References") feature.

Three concerns live here, kept in one file to honor the project's
"2-3 files per feature" preference:

* :class:`TranslationMemoryFileService` — read the uploaded XLSX (header
  extraction at phase 1, full row load at phase 2 of the column-picker flow).
* :class:`TranslationMemoryMatchingService` — pre-AI prompt context builder
  (pre-filters TM rows by source overlap with the job's segments so the
  prompt size scales with file size, not TM size).
* :class:`TMSuppressionService` — post-AI exact-match suppression. For each
  segment whose ``(source, target)`` matches a TM ``(source, edited_target)``
  row, soft-flags the AI errors on ``AIProcessingResult`` so they're hidden
  from downstream stages and the "skip all stages" path still triggers
  correctly when every error is suppressed.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd
from django.db import transaction
from django.utils import timezone

from apps.translation_memory.models import (
    JobTranslationMemory,
    TranslationMemoryConfig,
    TranslationMemoryEntry,
)

logger = logging.getLogger(__name__)
# Dedicated logger for the per-job before/after report. Routed to
# logs/tm_suppression.log via the LOGGING config in settings.py so the
# report is easy to scan without tailing celery.log.
report_logger = logging.getLogger("apps.translation_memory.report")


# --------------------------------------------------------------------------- #
# Text normalization for exact TM matching                                     #
# --------------------------------------------------------------------------- #
#
# Real-world source files and TMs are full of "lookalike" punctuation variants
# — typographic apostrophes (’) vs ASCII ('), en/em-dashes (–—) vs hyphen (-),
# non-breaking spaces vs regular spaces, etc. Two strings that read identically
# to a human can differ at the byte level and fail strict `==`. We loosen the
# match by collapsing these variants before storage and before lookup so the
# AI doesn't get re-flagged on a translation the team already approved just
# because Word substituted a curly quote.
#
# Applied to both halves of the comparison:
#   * TranslationMemoryFileService.load_entries → normalizes TM rows at storage
#   * TMSuppressionService.apply_to_job        → normalizes AI segment text at lookup
#   * TranslationMemoryMatchingService.build_prompt_context → normalizes file
#                                                            segment sources
#
# NOTE: This change applies *going forward*. Existing TranslationMemoryEntry
# rows keep their old (whitespace-only) normalization until re-uploaded. The
# old rule was strict-exact; the new rule is strict-exact-after-NFKC — so
# anything that matched under the old rule still matches under the new one.

_PUNCT_NORMALIZE = str.maketrans({
    # Apostrophes / single quotes → ASCII '
    "‘": "'", "’": "'", "‚": "'", "′": "'",
    # Double quotes → ASCII "
    "“": '"', "”": '"', "„": '"', "″": '"',
    # Hyphens / dashes → ASCII -
    "‐": "-", "‑": "-", "‒": "-",
    "–": "-", "—": "-", "―": "-",
    # Various Unicode spaces → ASCII space
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
})


def normalize_for_tm_match(text: Optional[str]) -> str:
    """Normalize text for TM exact matching.

    Loosens the comparison around typographic variants that read identically
    to a human:

    * Unicode NFKC normalization (collapses fullwidth/halfwidth and other
      compatibility variants; relevant for CJK files).
    * Typographic apostrophes/quotes/dashes → ASCII equivalents.
    * Non-breaking / thin / narrow / hair / medium-math spaces → regular space.
    * Multiple consecutive whitespace → single space.
    * Leading/trailing whitespace trimmed.

    Case is preserved on purpose — translations are case-meaningful and we do
    NOT want "Hello" to match "hello".
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_PUNCT_NORMALIZE)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# --------------------------------------------------------------------------- #
# File reading                                                                #
# --------------------------------------------------------------------------- #


class TranslationMemoryFileService:
    """Pure-read helpers around the uploaded TM file (XLSX in v1)."""

    SUPPORTED_EXTS = (".xlsx",)

    @classmethod
    def extract_headers(cls, file_path: str) -> List[str]:
        """Return the column headers from the TM file."""
        cls._validate_ext(file_path)
        sheet_name, header_row = cls._detect_data_location(file_path)
        df = pd.read_excel(
            file_path,
            dtype=str,
            sheet_name=sheet_name,
            header=header_row,
            nrows=0,
        )
        return [str(c) for c in df.columns.tolist()]

    @classmethod
    def read_dataframe(cls, file_path: str) -> pd.DataFrame:
        """Return the TM file as a string DataFrame.

        Auto-detects which sheet AND which row contains the column headers:

        1. Scorecard exports often have a title row ("LQA Quality
           Scorecard — AI Run …") above the real columns.
        2. Scorecards also frequently put a summary/metadata table on
           sheet 1 and the actual segment data on sheet 2.

        Both client and server use the same heuristic — for every
        (sheet, row) in the first ~8 rows of every sheet, score = unique
        non-empty cells; pick the highest-scoring pair.
        """
        cls._validate_ext(file_path)
        sheet_name, header_row = cls._detect_data_location(file_path)
        return pd.read_excel(
            file_path, dtype=str, sheet_name=sheet_name, header=header_row
        )

    @classmethod
    def _detect_data_location(cls, file_path: str) -> tuple:
        """Return ``(sheet_name, header_row_index)`` for the data table.

        Falls back to ``(0, 0)`` if no row in any sheet has more than one
        non-empty cell.
        """
        try:
            xls = pd.ExcelFile(file_path)
        except Exception:
            return (0, 0)

        best_sheet = xls.sheet_names[0] if xls.sheet_names else 0
        best_row = 0
        best_score = 0

        for sheet in xls.sheet_names:
            try:
                preview = pd.read_excel(
                    file_path,
                    dtype=str,
                    sheet_name=sheet,
                    header=None,
                    nrows=8,
                )
            except Exception:
                continue
            for idx in range(len(preview)):
                cells = [
                    str(c).strip()
                    for c in preview.iloc[idx].tolist()
                    if pd.notna(c) and str(c).strip()
                ]
                score = len(set(cells))
                if score > best_score:
                    best_score = score
                    best_sheet = sheet
                    best_row = idx
        return (best_sheet, best_row)

    @classmethod
    def _validate_ext(cls, file_path: str) -> None:
        ext = Path(file_path).suffix.lower()
        if ext not in cls.SUPPORTED_EXTS:
            raise ValueError(
                f"Unsupported translation memory file type: {ext!r} "
                f"(supported: {', '.join(cls.SUPPORTED_EXTS)})"
            )

    # ----------------------------------------------------------------- #
    # Phase 2: bulk-load entries                                        #
    # ----------------------------------------------------------------- #

    @classmethod
    def load_entries(
        cls,
        config: TranslationMemoryConfig,
        *,
        src_header: str,
        trg_header: str,
    ) -> int:
        """Read the TM file with the chosen columns and create
        ``TranslationMemoryEntry`` rows. Wipes any prior entries for this
        config so the column-picker is repeatable.

        Returns the number of entries created. Updates config flags on success.
        """
        if not config.file_path:
            raise ValueError("TM has no file_path; cannot load entries")
        df = cls.read_dataframe(config.file_path)

        if src_header not in df.columns or trg_header not in df.columns:
            raise ValueError(
                f"Column(s) not found: expected {src_header!r} and {trg_header!r}, "
                f"got {df.columns.tolist()}"
            )

        # Whitespace-trim, drop empty rows. Case is preserved (translations
        # are case-meaningful), but leading/trailing whitespace is noise.
        sources_raw = df[src_header].fillna("").astype(str).tolist()
        targets_raw = df[trg_header].fillna("").astype(str).tolist()

        with transaction.atomic():
            TranslationMemoryEntry.objects.filter(config=config).delete()

            entries: List[TranslationMemoryEntry] = []
            for src, trg in zip(sources_raw, targets_raw):
                # Loose-exact normalization: collapses typographic punctuation
                # variants (' vs ', – vs -, NBSP vs space, …) so a TM uploaded
                # from Word/Excel still matches a job file with ASCII chars.
                src_norm = normalize_for_tm_match(src)
                trg_norm = normalize_for_tm_match(trg)
                if not src_norm or not trg_norm:
                    continue
                if src_norm.lower() == "nan" or trg_norm.lower() == "nan":
                    continue
                entries.append(
                    TranslationMemoryEntry(
                        config=config,
                        source_normalized=src_norm,
                        edited_target_normalized=trg_norm,
                        source_raw=src,
                        edited_target_raw=trg,
                    )
                )

            TranslationMemoryEntry.objects.bulk_create(entries, batch_size=1000)

            config.src_header = src_header
            config.trg_header = trg_header
            config.entries_count = len(entries)
            config.is_processed = True
            config.processing_error = None
            config.save(
                update_fields=[
                    "src_header",
                    "trg_header",
                    "entries_count",
                    "is_processed",
                    "processing_error",
                    "updated_at",
                ]
            )

        logger.info(
            "TM %s: loaded %d entries (src=%r trg=%r)",
            config.id,
            len(entries),
            src_header,
            trg_header,
        )
        return len(entries)


# --------------------------------------------------------------------------- #
# Pre-AI: prompt context                                                       #
# --------------------------------------------------------------------------- #


class TranslationMemoryMatchingService:
    """Builds the TM context string injected into the AI prompt.

    Rather than dumping the whole TM (which can be 100k+ rows) into the
    prompt, we pre-filter to only the TM rows whose source actually appears
    in the file being analyzed. The post-AI suppression task is the safety
    net for any rows that didn't make it into the prompt.
    """

    @classmethod
    def build_prompt_context(cls, job, segment_sources: Optional[list] = None) -> str:
        """Return formatted TM rows whose source matches a segment in *job*.

        ``segment_sources`` — explicit list of source strings to match against
        (used by the AI processing pipeline, which holds segments in
        ``context_data["segments_data"]`` rather than the ``LQASegment``
        table). When omitted, falls back to ``LQASegment.objects.filter(job=job)``.

        Empty string when no TM is attached or no matches are found — the
        prompt template falls back to "No translation memory matches found."
        in that case.
        """
        job_id = getattr(job, "id", "?")
        link = (
            JobTranslationMemory.objects.filter(job=job, is_active=True)
            .select_related("config")
            .first()
        )
        if not link or not link.config or link.config.is_deleted:
            logger.info(
                "TM prompt-context: job=%s — no TM attached, prompt context empty",
                job_id,
            )
            return ""

        if segment_sources is None:
            from apps.lqa.models import LQASegment
            segment_sources = list(
                LQASegment.objects.filter(job=job).values_list(
                    "source_text", flat=True
                )
            )

        # Normalize file segment sources the same way TM rows were stored, so
        # typographic-punctuation differences between the file and the TM
        # don't break the match. (Only TMs uploaded after this change have
        # the new normalization stored — old entries still use plain strip().)
        normalized_sources = {normalize_for_tm_match(s) for s in segment_sources if s}
        normalized_sources.discard("")
        if not normalized_sources:
            logger.info(
                "TM prompt-context: job=%s tm=%s — job has no segments, skipping",
                job_id,
                link.config_id,
            )
            return ""

        matches = list(
            TranslationMemoryEntry.objects.filter(
                config=link.config,
                source_normalized__in=normalized_sources,
            ).values("source_raw", "edited_target_raw")
        )
        if not matches:
            logger.info(
                "TM prompt-context: job=%s tm=%s — 0 of %d job sources overlap "
                "with %d TM entries; prompt context empty",
                job_id,
                link.config_id,
                len(normalized_sources),
                link.config.entries_count,
            )
            return ""

        lines = ["Translation Memory (consistency reference):"]
        for m in matches:
            lines.append(f"- {m['source_raw']} → {m['edited_target_raw']}")
        rendered = "\n".join(lines)
        logger.info(
            "TM prompt-context: job=%s tm=%s — feeding %d matched rows into AI "
            "prompt (job_sources=%d, tm_entries=%d, prompt_chars=%d)",
            job_id,
            link.config_id,
            len(matches),
            len(normalized_sources),
            link.config.entries_count,
            len(rendered),
        )
        return rendered


# --------------------------------------------------------------------------- #
# Post-AI: error suppression                                                   #
# --------------------------------------------------------------------------- #


class TMSuppressionService:
    """Walks ``AIProcessingResult`` rows for a job and flags AI errors as
    TM-suppressed when the segment's ``(source, target)`` exact-matches a
    TM ``(source, edited_target)`` row.

    Idempotent: only flips ``is_tm_suppressed`` from False → True; never
    un-suppresses. Safe to re-run.
    """

    @classmethod
    def apply_to_job(cls, job) -> Dict[str, int]:
        """Returns ``{"suppressed_count", "rows_touched", "ai_rows_seen"}``.

        ``suppressed_count`` = number of individual error slots flagged
        (a segment with 2 errors that both match counts as 2).
        ``rows_touched`` = number of ``AIProcessingResult`` rows updated.
        ``ai_rows_seen`` = total error-bearing AI rows scanned.

        Matches against ``AIProcessingResult.original_source`` /
        ``original_target`` (the values the AI agents saw at scoring time),
        not ``LQASegment`` — the active AI flow holds segments only in
        ``context_data`` and persists them straight to ``AIProcessingResult``.

        Side effect: writes a structured before/after report to
        ``logs/tm_suppression.log`` (via the ``apps.translation_memory.report``
        logger) so non-engineers can audit what the TM step did per job.
        """
        job_id = getattr(job, "id", "?")
        link = (
            JobTranslationMemory.objects.filter(job=job, is_active=True)
            .select_related("config")
            .first()
        )
        if not link or not link.config or link.config.is_deleted:
            logger.info(
                "TM suppression for job %s: no TM attached, skipping",
                job_id,
            )
            cls._write_report(
                job_id=job_id,
                tm=None,
                ai_rows_seen=0,
                ai_errors_before=0,
                rescued=[],
                not_rescued=[],
                ai_errors_after=0,
            )
            return {"suppressed_count": 0, "rows_touched": 0, "ai_rows_seen": 0}

        target_to_entry, source_to_targets_raw = cls._build_lookup(link.config)
        if not target_to_entry:
            logger.info(
                "TM suppression for job %s: TM %s has no entries, skipping",
                job_id,
                link.config_id,
            )
            cls._write_report(
                job_id=job_id,
                tm=link.config,
                ai_rows_seen=0,
                ai_errors_before=0,
                rescued=[],
                not_rescued=[],
                ai_errors_after=0,
            )
            return {"suppressed_count": 0, "rows_touched": 0, "ai_rows_seen": 0}

        from apps.lqa.models import AIProcessingResult

        ai_results = list(
            AIProcessingResult.objects.filter(job=job, is_deleted=False)
        )

        # Pre-pass: count error-bearing AI rows BEFORE any suppression. This
        # is the "before" half of the report. A row is error-bearing if any
        # error_N_category is non-empty AND not already TM-suppressed.
        ai_errors_before = sum(
            1
            for ai in ai_results
            if cls._row_has_active_error(ai)
        )

        suppressed = 0
        rows_touched = 0
        ai_rows_seen = 0
        rescued: List[Dict] = []      # AI flagged AND TM rescued
        not_rescued: List[Dict] = []  # AI flagged AND TM did NOT rescue
        now = timezone.now()

        with transaction.atomic():
            for ai in ai_results:
                ai_rows_seen += 1

                # Snapshot the errors AI raised on this row BEFORE we mutate
                # anything — needed for the report's "what AI flagged" section.
                ai_errors_snapshot = cls._snapshot_errors(ai)
                if not ai_errors_snapshot:
                    continue  # not an error-bearing row, nothing to suppress

                # Target-only matching (per client spec). Source is computed
                # for the report context but is NOT part of the match decision.
                src_norm = normalize_for_tm_match(ai.original_source)
                trg_norm = normalize_for_tm_match(ai.original_target)
                tm_entry_id = target_to_entry.get(trg_norm) if trg_norm else None

                if tm_entry_id is None:
                    # AI flagged this segment, but the file's target doesn't
                    # equal any approved edited_target in the TM — error stays.
                    reason, tm_targets_raw = cls._explain_no_tm_match(
                        src_norm, trg_norm, source_to_targets_raw, link.config_id
                    )
                    not_rescued.append(
                        {
                            "segment_order": ai.segment_order,
                            "source": ai.original_source or "",
                            "target": ai.original_target or "",
                            "ai_errors": ai_errors_snapshot,
                            "reason": reason,
                            # The TM's approved translation(s) for this source.
                            # Informational only (source isn't part of match) —
                            # if the source IS in the TM, surfacing the TM's
                            # target lets reviewers see what was approved.
                            "tm_edited_targets": tm_targets_raw,
                        }
                    )
                    continue

                changed_fields: List[str] = []
                slots_suppressed = 0
                for n in (1, 2, 3):
                    cat = getattr(ai, f"error_{n}_category", "") or ""
                    if cat and not getattr(ai, f"error_{n}_is_tm_suppressed", False):
                        setattr(ai, f"error_{n}_is_tm_suppressed", True)
                        setattr(ai, f"error_{n}_suppressed_by_tm_id", tm_entry_id)
                        setattr(ai, f"error_{n}_tm_suppressed_at", now)
                        changed_fields.extend(
                            [
                                f"error_{n}_is_tm_suppressed",
                                f"error_{n}_suppressed_by_tm_id",
                                f"error_{n}_tm_suppressed_at",
                            ]
                        )
                        slots_suppressed += 1
                if changed_fields:
                    changed_fields.append("updated_at")
                    ai.save(update_fields=changed_fields)
                    rows_touched += 1
                    suppressed += slots_suppressed
                    rescued.append(
                        {
                            "segment_order": ai.segment_order,
                            "source": ai.original_source or "",
                            "target": ai.original_target or "",
                            "errors_suppressed": slots_suppressed,
                            "tm_entry_id": tm_entry_id,
                            "ai_errors": ai_errors_snapshot,
                        }
                    )

        ai_errors_after = ai_errors_before - rows_touched

        logger.info(
            "TM suppression for job %s tm=%s: ai_rows_seen=%d suppressed_errors=%d "
            "rows_touched=%d (tm_entries=%d)",
            job_id,
            link.config_id,
            ai_rows_seen,
            suppressed,
            rows_touched,
            len(target_to_entry),
        )
        cls._write_report(
            job_id=job_id,
            tm=link.config,
            ai_rows_seen=ai_rows_seen,
            ai_errors_before=ai_errors_before,
            rescued=rescued,
            not_rescued=not_rescued,
            ai_errors_after=ai_errors_after,
        )
        return {
            "suppressed_count": suppressed,
            "rows_touched": rows_touched,
            "ai_rows_seen": ai_rows_seen,
        }

    # ------------------------------------------------------------------ #
    # Reporting                                                          #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _row_has_active_error(ai) -> bool:
        """True if the AI row has at least one non-suppressed error slot."""
        for n in (1, 2, 3):
            cat = getattr(ai, f"error_{n}_category", "") or ""
            if cat and not getattr(ai, f"error_{n}_is_tm_suppressed", False):
                return True
        return False

    @staticmethod
    def _snapshot_errors(ai) -> List[Dict]:
        """Return a list of error dicts the AI raised on this row.

        Reads ``error_N_category`` / ``error_N_severity`` / ``rationale_N``
        for each populated slot. Excludes slots that are already TM-suppressed
        (those were rescued in a prior run; not relevant for *this* report).
        """
        out = []
        for n in (1, 2, 3):
            cat = (getattr(ai, f"error_{n}_category", "") or "").strip()
            if not cat:
                continue
            if getattr(ai, f"error_{n}_is_tm_suppressed", False):
                continue
            out.append(
                {
                    "slot": n,
                    "category": cat,
                    "severity": (getattr(ai, f"error_{n}_severity", "") or "").strip(),
                    "rationale": (getattr(ai, f"rationale_{n}", "") or "").strip(),
                }
            )
        return out

    @staticmethod
    def _explain_no_tm_match(
        src_norm: str,
        trg_norm: str,
        source_to_targets_raw: Dict[str, List[str]],
        tm_id: int,
    ) -> Tuple[str, List[str]]:
        """Why didn't this AI-flagged segment get rescued by the TM?

        Target-only matching: suppression depends only on whether the file's
        target equals an approved edited_target. The source is informational —
        we use it to enrich the explanation, not to make the match decision.

        Returns ``(reason, tm_edited_targets_raw)``:
          * ``reason`` — plain-English explanation for the report.
          * ``tm_edited_targets_raw`` — the TM's approved translation(s) for
            this source (if the source happens to be in the TM). Empty list
            if the source isn't in the TM, OR if both are missing.

        Three cases the report distinguishes:
          1. AI row has no source/target text at all (rare).
          2. The source IS in the TM (so there's an approved translation we
             can show) but the file's target doesn't equal it.
          3. The source isn't in the TM at all — no approved translation to
             reference; the file's target just isn't anywhere in the TM
             targets either.
        """
        if not src_norm or not trg_norm:
            return ("AI row was missing source or target text", [])

        if src_norm in source_to_targets_raw:
            return (
                "File's target doesn't equal any TM edited_target — the "
                "team-approved translation for this source (shown below) "
                "differs from what's in the file",
                list(source_to_targets_raw[src_norm]),
            )
        return (
            "File's target doesn't equal any TM edited_target, and the "
            "source itself isn't in the reference",
            [],
        )

    @classmethod
    def _write_report(
        cls,
        *,
        job_id,
        tm,
        ai_rows_seen: int,
        ai_errors_before: int,
        rescued: List[Dict],
        not_rescued: List[Dict],
        ai_errors_after: int,
    ) -> None:
        """Emit a multi-line, plain-English report to the TM suppression log.

        Aimed at non-engineers (project managers, clients) — explains what
        AI flagged, what TM matched, and why each segment was or wasn't
        rescued, without requiring DB access.
        """
        rule = "=" * 72
        sub = "─" * 72
        lines: List[str] = ["", rule]
        lines.append(f"TRANSLATION MEMORY REPORT  —  Job #{job_id}")
        lines.append(rule)

        if tm is None:
            lines.append("Reference used: (none attached — TM step skipped)")
        else:
            lines.append(
                f"Reference used: {tm.name!r}  (id={tm.id}, {tm.entries_count} entries)"
            )

        lines.append("")
        lines.append("SUMMARY")
        lines.append(f"  Segments processed by AI       : {ai_rows_seen}")
        lines.append(f"  Errors AI flagged (BEFORE TM)  : {ai_errors_before}")
        lines.append(
            f"  Errors rescued by Translation Memory : {len(rescued)} "
            f"segments  ({sum(r['errors_suppressed'] for r in rescued)} error slot(s))"
        )
        lines.append(
            f"  Errors remaining for human review (AFTER TM): {ai_errors_after}"
        )

        lines.append("")
        lines.append("HOW THIS WORKS")
        lines.append(
            "  1. AI scored each segment and flagged the ones it thinks have errors."
        )
        lines.append(
            "  2. For every flagged segment, TM checked whether the file's"
        )
        lines.append(
            "     target equals any of the TM's 'edited_target' values"
        )
        lines.append(
            "     (after normalizing typographic apostrophes, dashes, etc.)."
        )
        lines.append(
            "  3. If the file's target matches a team-approved edited_target,"
        )
        lines.append(
            "     the AI error is suppressed. The source is shown for context"
        )
        lines.append(
            "     but isn't part of the match decision."
        )

        # ------ Rescued segments ------
        if rescued:
            lines.append("")
            lines.append(sub)
            lines.append(
                f"RESCUED  —  TM removed AI errors on {len(rescued)} segment(s)"
            )
            lines.append(sub)
            lines.append("")
            lines.append(
                "  Match rule: file's target == TM 'edited_target' (exact, "
                "after typographic-variant normalization). Source is shown "
                "for context only."
            )
            for i, r in enumerate(rescued, 1):
                lines.append("")
                lines.append(f"  [{i}] Segment #{r['segment_order']}")
                lines.append(
                    f"      Source (in file)               : {r['source']}"
                )
                lines.append(
                    f"      Target (in file)               : {r['target']}"
                )
                lines.append("      AI flagged this as:")
                for err in r.get("ai_errors", []):
                    lines.append(
                        f"        • Category: {err['category'] or '—'}"
                        f"   Severity: {err['severity'] or '—'}"
                    )
                    if err.get("rationale"):
                        lines.append(f"          Reasoning: {err['rationale']}")
                lines.append(
                    f"      Matched TM entry               : "
                    f"row #{r['tm_entry_id']}"
                )
                lines.append(
                    f"        TM 'edited_target' (= file target)  : "
                    f"{r['target']}"
                )
                lines.append(
                    "      → ERROR SUPPRESSED — file's target equals a "
                    "team-approved 'edited_target' in the TM"
                )

        # ------ Still-flagged segments ------
        if not_rescued:
            lines.append("")
            lines.append(sub)
            lines.append(
                f"NOT RESCUED  —  {len(not_rescued)} segment(s) still need human review"
            )
            lines.append(sub)
            for i, r in enumerate(not_rescued, 1):
                lines.append("")
                lines.append(f"  [{i}] Segment #{r['segment_order']}")
                lines.append(
                    f"      Source (in file)               : {r['source']}"
                )
                lines.append(
                    f"      Target (in file)               : {r['target']}"
                )
                # When the source IS in the TM but the target differs, surface
                # the team-approved translation(s) so reviewers can spot the
                # diff at a glance instead of opening the TM file. Multiple
                # entries can share a source — list them all.
                tm_edited_targets = r.get("tm_edited_targets") or []
                if tm_edited_targets:
                    if len(tm_edited_targets) == 1:
                        lines.append(
                            f"      TM 'edited_target' (approved)  : {tm_edited_targets[0]}"
                        )
                    else:
                        lines.append(
                            f"      TM 'edited_target' (approved)  : (multiple TM entries share this source)"
                        )
                        for idx, et in enumerate(tm_edited_targets, 1):
                            lines.append(f"        [{idx}] {et}")
                lines.append("      AI flagged this as:")
                for err in r.get("ai_errors", []):
                    lines.append(
                        f"        • Category: {err['category'] or '—'}"
                        f"   Severity: {err['severity'] or '—'}"
                    )
                    if err.get("rationale"):
                        lines.append(f"          Reasoning: {err['rationale']}")
                lines.append(
                    f"      Why no TM rescue: {r.get('reason', '—')}"
                )

        lines.append("")
        lines.append(rule)
        report_logger.info("\n".join(lines))

    # ------------------------------------------------------------------ #
    # Helpers                                                            #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _build_lookup(
        config: TranslationMemoryConfig,
    ) -> Tuple[Dict[str, int], Dict[str, List[str]]]:
        """Build the lookup structures the suppression + report passes need.

        Returns ``(target_to_entry, source_to_targets_raw)``:

        * ``target_to_entry``: ``{edited_target_norm: entry_id}`` — the primary
          lookup. Suppression fires when the file's target (normalized) is in
          this dict, **regardless of the source**. When multiple TM entries
          share the same edited_target (different sources mapping to the same
          translation), the first one we see wins as the audit FK target.
        * ``source_to_targets_raw``: ``{source_norm: [edited_target_raw, ...]}`` —
          a secondary index used by the report to surface the team-approved
          translation(s) for a source as context — even though source is no
          longer part of the match decision.

        **Match rule** (decided by the client): target-only. If the file's
        normalized target equals any TM ``edited_target_normalized``, the
        AI errors on that segment are suppressed. Source is informational —
        not part of the equality check. Means a common short target (e.g.
        ``"Bonjour"``) will rescue any segment that happens to translate to
        that phrase, even from an unrelated source.

        **Read-time re-normalization**: we run ``normalize_for_tm_match`` on
        the stored ``*_normalized`` columns when reading them, so old TM
        entries (uploaded before the typographic-tolerance change) benefit
        without a re-upload or DB backfill.
        """
        target_to_entry: Dict[str, int] = {}
        source_to_targets_raw: Dict[str, List[str]] = {}
        for e in TranslationMemoryEntry.objects.filter(config=config).only(
            "id",
            "source_normalized",
            "edited_target_normalized",
            "edited_target_raw",
        ):
            src = normalize_for_tm_match(e.source_normalized)
            trg = normalize_for_tm_match(e.edited_target_normalized)
            # First entry wins if multiple TM rows share the same edited_target.
            target_to_entry.setdefault(trg, e.id)
            source_to_targets_raw.setdefault(src, []).append(e.edited_target_raw)
        return target_to_entry, source_to_targets_raw
