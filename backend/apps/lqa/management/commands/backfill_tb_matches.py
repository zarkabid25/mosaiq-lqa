"""
Management command to backfill term base matching for all jobs that have a
term base assigned but zero TermBaseMatch records.

Usage:
    # Local (files on disk):
    python manage.py backfill_tb_matches --sync
    python manage.py backfill_tb_matches --job-ids 265 266 --sync
    python manage.py backfill_tb_matches --dry-run

    # Remote (files on production server, run from local pointing at prod DB):
    python manage.py backfill_tb_matches --media-url https://mosaiq-lqa.argosmultilingual.com --sync
"""

import io
import tempfile
from pathlib import Path

import pandas as pd
import requests
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from apps.jobs.models import Job
from apps.jobs.services.term_base_matching_service import TermBaseMatchingService
from apps.jobs.tasks import run_term_base_matching
from apps.term_base.models import TermBaseMatch


class Command(BaseCommand):
    help = "Backfill term base matching for jobs that have a term base but no matches."

    def add_arguments(self, parser):
        parser.add_argument(
            "--job-ids",
            nargs="+",
            type=int,
            help="Only process specific job IDs (default: all eligible jobs)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show which jobs would be processed without actually running matching",
        )
        parser.add_argument(
            "--sync",
            action="store_true",
            help="Run matching synchronously instead of queuing Celery tasks",
        )
        parser.add_argument(
            "--media-url",
            type=str,
            help=(
                "Base URL of the production server to download files from "
                "(e.g. https://mosaiq-lqa.argosmultilingual.com). "
                "Use this when running locally against a remote DB whose files "
                "are not on the local disk."
            ),
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        sync = options["sync"]
        job_ids = options.get("job_ids")
        media_url = (options.get("media_url") or "").rstrip("/")

        qs = Job.objects.filter(
            term_base_id__isnull=False,
            is_deleted=False,
        ).select_related("term_base", "file_upload")

        if job_ids:
            qs = qs.filter(id__in=job_ids)

        eligible = []
        skipped = []

        for job in qs:
            tb = job.term_base

            if not tb.is_processed or not tb.dataframe_backup:
                skipped.append((job.id, job.name, f"TB {tb.id} ({tb.name}) not processed / empty"))
                continue

            backup = tb.dataframe_backup
            if len(backup) <= 1:
                first = backup[0] if backup else {}
                key = list(first.keys())[0] if first else ""
                if key.isdigit():
                    skipped.append((job.id, job.name, f"TB {tb.id} ({tb.name}) corrupted data: {first}"))
                    continue

            if not job.file_upload or not job.source_column:
                skipped.append((job.id, job.name, "missing file_upload or source_column"))
                continue

            existing = TermBaseMatch.objects.filter(job_id=job.id, is_deleted=False).count()
            if existing > 0:
                skipped.append((job.id, job.name, f"already has {existing} matches"))
                continue

            eligible.append(job)

        self.stdout.write(f"\nEligible jobs: {len(eligible)}")
        self.stdout.write(f"Skipped jobs:  {len(skipped)}\n")

        for job_id, name, reason in skipped:
            self.stdout.write(self.style.WARNING(f"  SKIP  Job {job_id} ({name}): {reason}"))

        if not eligible:
            self.stdout.write(self.style.SUCCESS("\nNothing to do."))
            return

        self.stdout.write("")
        for job in eligible:
            tb = job.term_base
            self.stdout.write(
                f"  {'[DRY RUN] ' if dry_run else ''}Job {job.id} ({job.name}) "
                f"← TB {tb.id} ({tb.name}, {len(tb.dataframe_backup)} terms)"
            )

            if dry_run:
                continue

            if not sync:
                run_term_base_matching.delay(job.id)
                self.stdout.write("    → queued")
                continue

            # --- Synchronous path ---
            if media_url:
                result = self._run_with_remote_file(job, media_url)
            else:
                result = run_term_base_matching(job.id)

            if result.get("success"):
                self.stdout.write(self.style.SUCCESS(
                    f"    → ✓ {result.get('matches_count', 0)} matches stored"
                ))
            else:
                self.stdout.write(self.style.ERROR(
                    f"    → ✗ {result.get('error') or result.get('reason', 'unknown error')}"
                ))

        if not dry_run:
            action = "Ran" if sync else "Queued"
            self.stdout.write(self.style.SUCCESS(f"\n{action} TB matching for {len(eligible)} job(s)."))
            if not sync:
                self.stdout.write("  Monitor Celery workers for results.")

    def _run_with_remote_file(self, job, media_url: str) -> dict:
        """Download the job file from the remote server and run matching inline."""
        file_name = job.file_upload.file_source.name  # e.g. file_uploads/foo.xlsx
        url = f"{media_url}/media/{file_name}"

        try:
            self.stdout.write(f"    → downloading {url}")
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
        except Exception as e:
            return {"success": False, "error": f"Failed to download file: {e}"}

        suffix = Path(job.file_upload.file_name).suffix.lower()
        try:
            if suffix in [".xlsx", ".xls"]:
                df_raw = pd.read_excel(io.BytesIO(resp.content), dtype=str)
            elif suffix in [".csv", ".tsv"]:
                delimiter = "\t" if suffix == ".tsv" else ","
                df_raw = pd.read_csv(io.StringIO(resp.text), delimiter=delimiter, dtype=str)
            else:
                return {"success": False, "error": f"Unsupported file type: {suffix}"}
        except Exception as e:
            return {"success": False, "error": f"Failed to parse file: {e}"}

        col_map = {c.strip(): c for c in df_raw.columns}
        src_key = job.source_column.strip()
        if src_key not in col_map:
            return {"success": False, "error": f"Source column '{src_key}' not in file"}

        src_col = col_map[src_key]
        segments_data = [
            {"segment_order": idx, job.source_column: "" if pd.isna(val) else str(val)}
            for idx, val in enumerate(df_raw[src_col].tolist(), start=1)
        ]

        if not segments_data:
            return {"success": False, "error": "No segments built from file"}

        try:
            return TermBaseMatchingService.match_job_segments(
                job_id=job.id, segments_data=segments_data
            )
        except Exception as e:
            return {"success": False, "error": str(e)}
