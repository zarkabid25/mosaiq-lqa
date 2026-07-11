"""
Repair the AIProvider.created_by schema drift.

Migration `0006_remove_aiproviderapikey_created_by_and_more` declared the
`AIProvider.created_by` foreign key using ``SeparateDatabaseAndState``
with an empty ``database_operations`` list — telling Django to update its
internal state but to *not* add the column to the database, on the
assumption that someone had already added it via manual SQL on the
production DB. That assumption was true for existing dev / prod DBs (the
column was there from a deleted earlier migration or manual ALTER), but
it created a time bomb for any *fresh* database: a brand-new test or CI
DB has no `created_by_id` column, and any insert / select on the
AIProvider table fails with::

    column "created_by_id" of relation "ai_providers" does not exist

This migration repairs the drift with a single idempotent
``ADD COLUMN IF NOT EXISTS`` statement:

- Existing DBs (column already present): no-op.
- Fresh DBs (column missing): the column is added as plain
  ``BIGINT NULL``. Django's ORM treats the field as a FK regardless of
  whether a DB-level FK constraint exists, which matches what the
  existing prod DB has today.

We intentionally do NOT add a FK constraint or index here, because doing
so would diverge from the production schema (which has neither). If the
team later decides to add the FK constraint + index, that should be a
separate, explicit migration.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("ai_providers", "0010_aiprovider_uuid"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            # Django's state already has `created_by` from 0006, so no
            # state ops are needed here — we only patch the database.
            state_operations=[],
            database_operations=[
                migrations.RunSQL(
                    sql=(
                        "ALTER TABLE ai_providers "
                        "ADD COLUMN IF NOT EXISTS created_by_id BIGINT NULL;"
                    ),
                    reverse_sql=(
                        "ALTER TABLE ai_providers "
                        "DROP COLUMN IF EXISTS created_by_id;"
                    ),
                ),
            ],
        ),
    ]
