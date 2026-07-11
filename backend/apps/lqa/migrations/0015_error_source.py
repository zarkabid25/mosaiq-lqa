"""Add ``error_source`` columns + composite indexes to AIProcessingResult,
FirstReview, Reviewer2, and Arbitrator.

Each column tracks where the error on that row came from:

  * ``AIProcessingResult.error_source``: ``"ai"`` if the row carries an
    AI-flagged error, ``""`` otherwise.
  * ``FirstReview.error_source``: ``"manual"`` only when this row carries
    error_*_category values AND the upstream AI row had **no** error. If
    the AI row already flagged the segment, the error stays attributed to
    AI (the reviewer is just operating on AI's pre-filled error fields).
  * ``Reviewer2.error_source``: same rule, walking up
    Reviewer2 → Translation → FirstReview → AIProcessingResult.
  * ``Arbitrator.error_source``: same rule, walking up
    Arbitrator → Reviewer2 → Translation → FirstReview → AIProcessingResult.

Backfill is a single SQL ``UPDATE`` per table — works on tables with
millions of rows without loading anything into Python.

``Translation`` is intentionally left out: it has no error_*_category
columns of its own (translators can't override errors), so its row source
is always implicitly inherited from upstream.
"""

from django.db import migrations, models


def _backfill_forward(apps, schema_editor):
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

    # AI rows: 'ai' iff has_error, else ''
    with cur() as c:
        c.execute(
            f"""
            UPDATE {ai_tbl}
            SET error_source = CASE WHEN has_error THEN 'ai' ELSE '' END
            """
        )

    # FirstReview rows: 'manual' only when this row has errors AND the
    # upstream AI row had no error (ai.has_error = false).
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

    # Reviewer2 rows: walk Reviewer2 → Translation → FirstReview → AI.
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

    # Arbitrator rows: walk Arbitrator → Reviewer2 → Translation → FR → AI.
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


def _backfill_reverse(apps, schema_editor):
    # Nothing to do — schema reverse drops the columns.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("lqa", "0014_aiprocessingresult_has_error"),
    ]

    operations = [
        # ── AIProcessingResult ────────────────────────────────────────────
        migrations.AddField(
            model_name="aiprocessingresult",
            name="error_source",
            field=models.CharField(
                blank=True,
                choices=[("ai", "AI"), ("", "None")],
                db_index=True,
                default="",
                help_text=(
                    "Origin of the error on this AI row: 'ai' if has_error "
                    "else ''. Manual reviewer overrides are tracked on the "
                    "review models."
                ),
                max_length=10,
            ),
        ),
        migrations.AddIndex(
            model_name="aiprocessingresult",
            index=models.Index(
                fields=["job", "error_source"],
                name="ai_proc_job_err_src_idx",
            ),
        ),
        # ── FirstReview ───────────────────────────────────────────────────
        migrations.AddField(
            model_name="firstreview",
            name="error_source",
            field=models.CharField(
                blank=True,
                choices=[("manual", "Manual"), ("", "None")],
                db_index=True,
                default="",
                help_text=(
                    "'manual' if the reviewer authored any of "
                    "error_*_category on this row; otherwise empty (the "
                    "cascaded error came from AI)."
                ),
                max_length=10,
            ),
        ),
        # ── Reviewer2 ─────────────────────────────────────────────────────
        migrations.AddField(
            model_name="reviewer2",
            name="error_source",
            field=models.CharField(
                blank=True,
                choices=[("manual", "Manual"), ("", "None")],
                db_index=True,
                default="",
                help_text=(
                    "'manual' if Reviewer2 authored any of "
                    "reviewer2_error_*_category on this row; otherwise empty "
                    "(the error cascades from upstream)."
                ),
                max_length=10,
            ),
        ),
        migrations.AddIndex(
            model_name="reviewer2",
            index=models.Index(
                fields=["job", "error_source"],
                name="r2_job_err_src_idx",
            ),
        ),
        # ── Arbitrator ────────────────────────────────────────────────────
        migrations.AddField(
            model_name="arbitrator",
            name="error_source",
            field=models.CharField(
                blank=True,
                choices=[("manual", "Manual"), ("", "None")],
                db_index=True,
                default="",
                help_text=(
                    "'manual' if the Arbitrator authored any of "
                    "arbitrator_error_*_category on this row; otherwise empty "
                    "(the error cascades from upstream)."
                ),
                max_length=10,
            ),
        ),
        migrations.AddIndex(
            model_name="arbitrator",
            index=models.Index(
                fields=["job", "error_source"],
                name="arb_job_err_src_idx",
            ),
        ),
        # ── Backfill all four columns ─────────────────────────────────────
        migrations.RunPython(_backfill_forward, _backfill_reverse),
    ]
