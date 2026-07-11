"""Add denormalized ``has_error`` boolean to AIProcessingResult.

True iff any of ``error_1_category`` / ``error_2_category`` / ``error_3_category``
is non-empty. Indexed (composite with ``job``) so vendor-side filters can
hit the index instead of scanning rows.

The data migration backfills existing rows in a single SQL UPDATE so we don't
load every AIProcessingResult into Python — important for production datasets
that already have hundreds of thousands of rows.
"""

from django.db import migrations, models


def _backfill_has_error_forward(apps, schema_editor):
    AIProcessingResult = apps.get_model("lqa", "AIProcessingResult")
    table = AIProcessingResult._meta.db_table
    # Single UPDATE on the whole table — Postgres handles this efficiently
    # because we're flipping a fixed boolean off the same row.
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            f"""
            UPDATE {table}
            SET has_error = (
                COALESCE(NULLIF(error_1_category, ''), NULL) IS NOT NULL
                OR COALESCE(NULLIF(error_2_category, ''), NULL) IS NOT NULL
                OR COALESCE(NULLIF(error_3_category, ''), NULL) IS NOT NULL
            )
            """
        )


def _backfill_has_error_reverse(apps, schema_editor):
    # Nothing to do — the column itself is dropped by the schema reverse.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("lqa", "0013_remove_parse_error_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="aiprocessingresult",
            name="has_error",
            field=models.BooleanField(
                db_index=True,
                default=False,
                help_text=(
                    "Derived: True if any error_*_category slot is non-empty. "
                    "Kept in sync by save() and by explicit assignment in bulk paths."
                ),
            ),
        ),
        migrations.AddIndex(
            model_name="aiprocessingresult",
            index=models.Index(
                fields=["job", "has_error"],
                name="ai_proc_result_job_has_err_idx",
            ),
        ),
        migrations.RunPython(
            _backfill_has_error_forward,
            _backfill_has_error_reverse,
        ),
    ]
