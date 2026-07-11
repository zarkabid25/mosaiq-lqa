"""Re-run the ``error_source`` backfill with the corrected rule.

Migration 0015 originally set ``error_source = "manual"`` on any review row
whose ``error_*_category`` slots were filled — but the form pre-populates
those slots with the AI's findings, so taking *any* action on an AI-flagged
segment wrongly flipped the source to ``"manual"``.

The corrected rule (matches the model ``save()`` methods): a review row is
``"manual"`` only when it carries errors **and** the upstream AI row had no
error. If the AI row already flagged the segment, the row stays ``""`` so
the serializer cascade attributes the error to ``"ai"``.

This migration is data-only — it re-runs the same SQL 0015 now ships with,
but reapplies it to DBs that already ran the older incorrect backfill.
"""

from django.db import migrations


def _fix_forward(apps, schema_editor):
    AIProcessingResult = apps.get_model("lqa", "AIProcessingResult")
    FirstReview = apps.get_model("lqa", "FirstReview")
    Translation = apps.get_model("lqa", "Translation")
    Reviewer2 = apps.get_model("lqa", "Reviewer2")
    Arbitrator = apps.get_model("lqa", "Arbitrator")

    ai_tbl = AIProcessingResult._meta.db_table
    fr_tbl = FirstReview._meta.db_table
    t_tbl = Translation._meta.db_table
    r2_tbl = Reviewer2._meta.db_table
    arb_tbl = Arbitrator._meta.db_table

    cur = schema_editor.connection.cursor

    with cur() as c:
        c.execute(
            f"""
            UPDATE {fr_tbl} fr
            SET error_source = CASE WHEN (
                (
                    COALESCE(NULLIF(fr.error_1_category, ''), NULL) IS NOT NULL
                    OR COALESCE(NULLIF(fr.error_2_category, ''), NULL) IS NOT NULL
                    OR COALESCE(NULLIF(fr.error_3_category, ''), NULL) IS NOT NULL
                )
                AND COALESCE((
                    SELECT ai.has_error
                    FROM {ai_tbl} ai
                    WHERE ai.id = fr.ai_processing_result_id
                ), false) = false
            ) THEN 'manual' ELSE '' END
            """
        )

    with cur() as c:
        c.execute(
            f"""
            UPDATE {r2_tbl} r2
            SET error_source = CASE WHEN (
                (
                    COALESCE(NULLIF(r2.reviewer2_error_1_category, ''), NULL) IS NOT NULL
                    OR COALESCE(NULLIF(r2.reviewer2_error_2_category, ''), NULL) IS NOT NULL
                    OR COALESCE(NULLIF(r2.reviewer2_error_3_category, ''), NULL) IS NOT NULL
                )
                AND COALESCE((
                    SELECT ai.has_error
                    FROM {t_tbl} t
                    JOIN {fr_tbl} fr ON fr.id = t.first_review_id
                    JOIN {ai_tbl} ai ON ai.id = fr.ai_processing_result_id
                    WHERE t.id = r2.translation_id
                ), false) = false
            ) THEN 'manual' ELSE '' END
            """
        )

    with cur() as c:
        c.execute(
            f"""
            UPDATE {arb_tbl} arb
            SET error_source = CASE WHEN (
                (
                    COALESCE(NULLIF(arb.arbitrator_error_1_category, ''), NULL) IS NOT NULL
                    OR COALESCE(NULLIF(arb.arbitrator_error_2_category, ''), NULL) IS NOT NULL
                    OR COALESCE(NULLIF(arb.arbitrator_error_3_category, ''), NULL) IS NOT NULL
                )
                AND COALESCE((
                    SELECT ai.has_error
                    FROM {r2_tbl} r2
                    JOIN {t_tbl} t ON t.id = r2.translation_id
                    JOIN {fr_tbl} fr ON fr.id = t.first_review_id
                    JOIN {ai_tbl} ai ON ai.id = fr.ai_processing_result_id
                    WHERE r2.id = arb.reviewer2_review_id
                ), false) = false
            ) THEN 'manual' ELSE '' END
            """
        )


def _fix_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("lqa", "0015_error_source"),
    ]

    operations = [
        migrations.RunPython(_fix_forward, _fix_reverse),
    ]
