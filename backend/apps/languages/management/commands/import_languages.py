import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.languages.choices.Language import REGION_CHOICES, TEXT_DIRECTION_CHOICES
from apps.languages.models import Language


class Command(BaseCommand):
    help = "Bulk import languages from a CSV file, adding only new records."

    def handle(self, *args, **options):
        path = Path(settings.BASE_DIR) / "resources" / "languages.csv"

        if not path.exists():
            raise CommandError(f"CSV file not found: {path}")

        required_columns = {
            "name",
            "native_name",
            "code",
            "client_code",
            "region",
            "direction",
        }

        created_count = 0
        skipped_existing = 0
        skipped_invalid = 0
        new_languages = []

        existing_codes = {
            value.casefold()
            for value in Language.objects.values_list("code", flat=True)
            if value
        }
        existing_client_codes = {
            value.casefold()
            for value in Language.objects.values_list("client_code", flat=True)
            if value
        }
        seen_codes = set()
        seen_client_codes = set()

        direction_lookup = {
            choice.value.casefold(): choice.value for choice in TEXT_DIRECTION_CHOICES
        }
        region_lookup = {
            choice.value.casefold(): choice.value for choice in REGION_CHOICES
        }
        default_direction = Language._meta.get_field("direction").default
        default_region = Language._meta.get_field("region").default

        with path.open(encoding="utf-8-sig", newline="") as csvfile:
            reader = csv.DictReader(csvfile)
            if not reader.fieldnames:
                raise CommandError("CSV file is empty or missing a header row.")

            missing_columns = required_columns - set(reader.fieldnames)
            if missing_columns:
                raise CommandError(
                    "CSV header missing required columns: "
                    + ", ".join(sorted(missing_columns))
                )

            for row_number, row in enumerate(reader, start=2):
                name = (row.get("name") or "").strip()
                native_name = (row.get("native_name") or "").strip()
                code = (row.get("code") or "").strip()
                client_code = (row.get("client_code") or "").strip()
                region = (row.get("region") or "").strip()
                direction = (row.get("direction") or "").strip()

                if not (name and native_name and code and client_code):
                    skipped_invalid += 1
                    self.stdout.write(
                        self.style.WARNING(
                            f"Row {row_number}: Missing required values, skipping."
                        )
                    )
                    continue

                code_key = code.casefold()
                client_code_key = client_code.casefold()

                if code_key in existing_codes or code_key in seen_codes:
                    skipped_existing += 1
                    continue

                if (
                    client_code_key in existing_client_codes
                    or client_code_key in seen_client_codes
                ):
                    skipped_existing += 1
                    continue

                if direction:
                    direction_normalized = direction_lookup.get(direction.casefold())
                    if not direction_normalized:
                        self.stdout.write(
                            self.style.WARNING(
                                f"Row {row_number}: Invalid direction '{direction}', using default '{default_direction}'."
                            )
                        )
                        direction = default_direction
                    else:
                        direction = direction_normalized
                else:
                    direction = default_direction

                if region:
                    region_normalized = region_lookup.get(region.casefold())
                    if not region_normalized:
                        self.stdout.write(
                            self.style.WARNING(
                                f"Row {row_number}: Invalid region '{region}', using default '{default_region}'."
                            )
                        )
                        region = default_region
                    else:
                        region = region_normalized
                else:
                    region = default_region

                new_languages.append(
                    Language(
                        name=name,
                        native_name=native_name,
                        code=code,
                        client_code=client_code,
                        region=region,
                        direction=direction,
                    )
                )

                seen_codes.add(code_key)
                seen_client_codes.add(client_code_key)

        if new_languages:
            Language.objects.bulk_create(new_languages)
            created_count = len(new_languages)

        self.stdout.write(
            self.style.SUCCESS(f"Imported {created_count} new language(s).")
        )
        self.stdout.write(
            f"Skipped {skipped_existing} existing and {skipped_invalid} invalid row(s)."
        )
