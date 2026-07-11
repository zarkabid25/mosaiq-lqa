"""Backfill the 6 system taxonomy categories for every existing
non-deleted Client.

Classification: data migration (RunPython), additive, idempotent,
reversible.

Runtime estimate: ~24 INSERTs per client (6 categories + 18 subcategories).
At ~100s of clients this is sub-second; no batching needed. If the client
count ever exceeds ~10K, break into batches of 500 via .iterator(chunk_size).

Reversibility: reverse_code deletes ONLY system rows. Any custom rows
created by users post-deploy are preserved. To fully wipe taxonomy, drop
the tables via migrate taxonomy zero.

Snapshot requirement: not required — additive only, no destructive operations.

Rollout order: this migration must run BEFORE the frontend Taxonomy tab
ships. Otherwise the GET /taxonomy/categories/ endpoint returns an empty
list for existing clients and the FE has nothing to render.

Idempotency: skips any client that already has at least one row with
origin='system'. Safe to re-run.
"""

from django.db import migrations


DEFAULT_TAXONOMY: list[tuple[str, list[str]]] = [
    ("Accuracy", ["Mistranslation", "Omission", "Addition"]),
    ("Terminology", ["Inconsistent term", "Wrong term"]),
    ("Grammar", ["Syntax", "Agreement"]),
    ("Style", ["Register", "Awkward phrasing", "Tone"]),
    (
        "Locale conventions",
        ["Punctuation", "Date format", "Time format", "Number format"],
    ),
    ("Formatting", ["Whitespace", "Tags / markup"]),
]


def seed_existing_clients(apps, schema_editor):
    Client = apps.get_model("clients", "Client")
    TaxonomyCategory = apps.get_model("taxonomy", "TaxonomyCategory")
    TaxonomySubcategory = apps.get_model("taxonomy", "TaxonomySubcategory")

    for client in Client.objects.filter(is_deleted=False).iterator(chunk_size=500):
        if TaxonomyCategory.objects.filter(
            client=client, origin="system"
        ).exists():
            continue
        for cat_name, sub_names in DEFAULT_TAXONOMY:
            category = TaxonomyCategory.objects.create(
                client=client, name=cat_name, origin="system",
            )
            TaxonomySubcategory.objects.bulk_create(
                [
                    TaxonomySubcategory(
                        category=category, name=sub, origin="system",
                    )
                    for sub in sub_names
                ]
            )


def unseed_system_rows(apps, schema_editor):
    """Remove SYSTEM rows only. Custom rows users created are preserved."""
    TaxonomyCategory = apps.get_model("taxonomy", "TaxonomyCategory")
    TaxonomyCategory.objects.filter(origin="system").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("taxonomy", "0001_initial"),
        ("clients", "0005_client_tms_client_id"),
    ]

    operations = [
        migrations.RunPython(seed_existing_clients, reverse_code=unseed_system_rows),
    ]
