"""Backfill `uuid` (and `slug` where the model has one) on all target rows.

Uses `bulk_update` so no `pre_save` / `post_save` signals fire — important
because the Job pipeline has signals (e.g. TB-matching enqueue) that would
otherwise produce false-positive side effects on a one-shot backfill.

Default mode is idempotent: skips rows where the relevant fields are already
set. `--force` rewrites every row's slug (uuid is preserved across `--force`
since uuids are stable public identifiers).

`all_objects` is used throughout so soft-deleted rows are populated too.
"""

from django.core.management.base import BaseCommand
from django.db import IntegrityError
from django.db.models import Q

from apps.ai_providers.models import AIProvider
from apps.clients.models import Client
from apps.common.identifiers import (
    _unfiltered_manager,
    generate_unique_slug,
    generate_uuid,
)
from apps.jobs.models import Job
from apps.lqa.models import FileUpload
from apps.projects.models import Project
from apps.quality.models import QualityFramework
from apps.style_guide.models import StyleGuideConfig
from apps.term_base.models import TermBaseConfig
from apps.translation_memory.models import TranslationMemoryConfig
from apps.users.models import CustomUser


# (model_cls, slug_source_attr_or_None)
# slug_source_attr is None for uuid-only models.
MODEL_SPECS = {
    "client":     (Client, "name"),
    "project":    (Project, "project_name"),
    "job":        (Job, "name"),
    "fileupload": (FileUpload, "file_name"),
    "user":       (CustomUser, None),
    "termbase":   (TermBaseConfig, None),
    "styleguide": (StyleGuideConfig, None),
    "tm":         (TranslationMemoryConfig, None),
    "quality":    (QualityFramework, None),
    "aiprovider": (AIProvider, None),
}

UUID_ATTEMPTS = 5


class Command(BaseCommand):
    help = "Backfill uuid (and slug where applicable) via bulk_update — bypasses signals."

    def add_arguments(self, parser):
        parser.add_argument(
            "--model",
            choices=list(MODEL_SPECS.keys()) + ["all"],
            default="all",
            help="Which entity to backfill (default: all).",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=500,
            help="Rows per bulk_update / log line (default: 500).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Compute identifiers without writing.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help=(
                "Regenerate slug for every row (uuid is preserved). "
                "Without this flag, only rows with a NULL uuid (or NULL slug, "
                "where applicable) are touched."
            ),
        )

    def handle(self, *args, **options):
        keys = (
            list(MODEL_SPECS.keys())
            if options["model"] == "all"
            else [options["model"]]
        )
        for key in keys:
            model_cls, slug_source = MODEL_SPECS[key]
            self._backfill(
                model_cls,
                slug_source,
                options["batch_size"],
                options["dry_run"],
                options["force"],
            )

    def _row_filter(self, force, has_slug):
        if force:
            return Q()
        if has_slug:
            return Q(uuid__isnull=True) | Q(slug__isnull=True)
        return Q(uuid__isnull=True)

    def _backfill(self, model_cls, slug_source, batch_size, dry_run, force):
        has_slug = slug_source is not None
        label = model_cls.__name__.lower()
        base_filter = self._row_filter(force, has_slug)
        total = _unfiltered_manager(model_cls).filter(base_filter).count()

        if total == 0:
            self.stdout.write(self.style.SUCCESS(f"[{label}] nothing to backfill"))
            return

        self.stdout.write(
            f"[{label}] {total} rows to process (dry_run={dry_run}, force={force})"
        )

        # Pre-fetch uuids already in this table so we never re-issue one.
        existing_uuids = set(
            u for u in _unfiltered_manager(model_cls).values_list("uuid", flat=True) if u
        )

        update_fields = ["uuid"] + (["slug"] if has_slug else [])

        processed = 0
        last_logged = 0
        last_pk = None
        while True:
            qs = _unfiltered_manager(model_cls).filter(base_filter)
            if last_pk is not None:
                qs = qs.filter(pk__gt=last_pk)
            batch = list(qs.order_by("pk")[:batch_size])
            if not batch:
                break

            for instance in batch:
                if not instance.uuid:
                    instance.uuid = self._fresh_uuid(existing_uuids, label)
                if has_slug and (force or not instance.slug):
                    source = getattr(instance, slug_source) or ""
                    instance.slug = generate_unique_slug(source, instance.uuid)

            if not dry_run:
                _unfiltered_manager(model_cls).bulk_update(batch, update_fields)

            processed += len(batch)
            last_pk = batch[-1].pk
            if processed - last_logged >= batch_size or processed >= total:
                self.stdout.write(f"[{label}] {processed}/{total}")
                last_logged = processed

        self.stdout.write(self.style.SUCCESS(f"[{label}] done — processed={processed}"))

    def _fresh_uuid(self, existing_uuids, label):
        for _ in range(UUID_ATTEMPTS):
            candidate = generate_uuid()
            if candidate not in existing_uuids:
                existing_uuids.add(candidate)
                return candidate
        raise IntegrityError(
            f"nanoid collision could not be resolved after {UUID_ATTEMPTS} attempts "
            f"for {label}"
        )
