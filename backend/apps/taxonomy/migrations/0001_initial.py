import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("clients", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxonomyCategory",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=255)),
                (
                    "origin",
                    models.CharField(
                        choices=[("system", "System"), ("custom", "Custom")],
                        default="custom",
                        max_length=8,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "client",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="taxonomy_categories",
                        to="clients.client",
                    ),
                ),
            ],
            options={
                "db_table": "taxonomy_categories",
                "ordering": ["-origin", "id"],
            },
        ),
        migrations.CreateModel(
            name="TaxonomySubcategory",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=255)),
                (
                    "origin",
                    models.CharField(
                        choices=[("system", "System"), ("custom", "Custom")],
                        default="custom",
                        max_length=8,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "category",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="subcategories",
                        to="taxonomy.taxonomycategory",
                    ),
                ),
            ],
            options={
                "db_table": "taxonomy_subcategories",
                "ordering": ["-origin", "id"],
            },
        ),
        migrations.AddIndex(
            model_name="taxonomycategory",
            index=models.Index(
                fields=["client", "origin"],
                name="taxonomy_ca_client__a3a7d0_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="taxonomysubcategory",
            index=models.Index(
                fields=["category", "origin"],
                name="taxonomy_su_categor_c9a4b1_idx",
            ),
        ),
    ]
