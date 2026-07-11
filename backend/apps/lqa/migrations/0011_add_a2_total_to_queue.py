from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("lqa", "0010_aiprocessingqueue_a1_checkpoint_a2_checkpoint"),
    ]

    operations = [
        migrations.AddField(
            model_name="aiprocessingqueue",
            name="a2_total",
            field=models.IntegerField(
                default=0,
                help_text="Total error segments Agent-2 needs to review",
            ),
        ),
    ]
