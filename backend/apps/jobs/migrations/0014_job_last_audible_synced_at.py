from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0013_job_uuid_slug'),
    ]

    operations = [
        migrations.AddField(
            model_name='job',
            name='last_audible_synced_at',
            field=models.DateTimeField(
                blank=True,
                db_index=True,
                help_text=(
                    "Timestamp of the last successful outbound sync to the MQM "
                    "Audible partner. Stamped by mqm_audible_apis.tasks."
                    "_handle_partner_response on 2xx for job-scoped "
                    "notifications. Used by the MQM Audible dashboard to drive "
                    "the 'Last synced' + 'Connected' chips."
                ),
                null=True,
            ),
        ),
    ]
