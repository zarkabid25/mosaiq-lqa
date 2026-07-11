from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clients", "0004_client_uuid_slug"),
    ]

    operations = [
        migrations.AddField(
            model_name="client",
            name="tms_client_id",
            field=models.CharField(
                blank=True,
                db_index=True,
                help_text=(
                    "External TMS client identifier (e.g. M-Editor's clientId). "
                    "Null for non-M-Editor clients. Used to resolve incoming "
                    "M-Editor requests to internal Client rows."
                ),
                max_length=64,
                null=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="client",
            constraint=models.UniqueConstraint(
                condition=models.Q(("tms_client_id__isnull", False)),
                fields=("tms_client_id",),
                name="unique_tms_client_id_when_present",
            ),
        ),
    ]
