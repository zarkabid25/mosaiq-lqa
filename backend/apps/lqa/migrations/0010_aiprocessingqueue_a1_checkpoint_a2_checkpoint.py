from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("lqa", "0009_add_edit_to_error_actions"),
    ]

    operations = [
        migrations.AddField(
            model_name="aiprocessingqueue",
            name="a1_checkpoint",
            field=models.IntegerField(
                default=0,
                help_text="Count of Agent-1 segments completed (DB fallback for resume)",
            ),
        ),
        migrations.AddField(
            model_name="aiprocessingqueue",
            name="a2_checkpoint",
            field=models.IntegerField(
                default=0,
                help_text="Count of Agent-2 segments completed (DB fallback for resume)",
            ),
        ),
    ]
