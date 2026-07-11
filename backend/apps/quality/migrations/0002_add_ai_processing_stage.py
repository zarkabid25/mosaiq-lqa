from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("quality", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="qualityresult",
            name="stage",
            field=models.CharField(
                choices=[
                    ("ai_processing", "ai_processing"),
                    ("translator", "translator"),
                    ("reviewer", "reviewer"),
                    ("arbitrator", "arbitrator"),
                ],
                max_length=16,
            ),
        ),
    ]
