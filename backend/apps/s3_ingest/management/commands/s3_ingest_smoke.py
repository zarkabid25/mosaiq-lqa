"""`manage.py s3_ingest_smoke <bucket_url> [--region X] [--limit N]`

Ops tool for the customer-onboarding flow: after a customer adds our
role to their bucket policy, support runs this to confirm read access.

Lists the first N supported keys via the same code path the list view
uses, so behavior matches what the customer will see in the modal.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from apps.s3_ingest.exceptions import S3IngestError
from apps.s3_ingest.services import s3_client
from apps.s3_ingest.services.url_parser import parse_bucket_url


class Command(BaseCommand):
    help = "Verify read access to a customer bucket by listing the first N supported keys."

    def add_arguments(self, parser):
        parser.add_argument(
            "bucket_url",
            help="s3:// or https:// URL to the bucket (optionally with a prefix).",
        )
        parser.add_argument(
            "--region",
            default=None,
            help="Override the region; otherwise inferred from the URL or get_bucket_location.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=5,
            help="Maximum number of keys to print (default: 5).",
        )

    def handle(self, *args, **options):
        try:
            bucket, prefix, url_region = parse_bucket_url(options["bucket_url"])
        except S3IngestError as exc:
            raise CommandError(f"{exc.code}: {exc.message}") from exc

        region = options["region"] or url_region
        limit = max(1, int(options["limit"]))

        try:
            files = s3_client.list_supported_files(
                bucket, prefix, region=region
            )
        except S3IngestError as exc:
            raise CommandError(f"{exc.code}: {exc.message}") from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"OK: read access to s3://{bucket}/{prefix} confirmed."
            )
        )
        self.stdout.write(f"Listed {len(files)} supported keys "
                          f"(showing first {min(limit, len(files))}):")
        for entry in files[:limit]:
            self.stdout.write(
                f"  - {entry.key}  size={entry.size}  modified={entry.modified.isoformat()}"
            )
