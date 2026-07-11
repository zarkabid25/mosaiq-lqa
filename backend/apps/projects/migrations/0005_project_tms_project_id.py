from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0004_merge"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="tms_project_id",
            field=models.CharField(
                blank=True,
                db_index=True,
                help_text=(
                    "External TMS project identifier (e.g. M-Editor's projectId). "
                    "Null for non-M-Editor projects. Used to resolve incoming "
                    "M-Editor requests to internal Project rows."
                ),
                max_length=64,
                null=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="project",
            constraint=models.UniqueConstraint(
                condition=models.Q(("tms_project_id__isnull", False)),
                fields=("tms_project_id",),
                name="unique_tms_project_id_when_present",
            ),
        ),
    ]
