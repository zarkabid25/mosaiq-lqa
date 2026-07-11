from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("jobs", "0005_remove_job_ai1_model_remove_job_ai2_model_and_more"),
    ]

    operations = [
        # Add ai_batch_size field (the critical performance fix —
        # getattr(job, "ai_batch_size", 50) already referenced this field
        # but it didn't exist, so every job ran at concurrency=50)
        migrations.AddField(
            model_name="job",
            name="ai_batch_size",
            field=models.IntegerField(
                default=300,
                help_text="Max concurrent LLM calls per agent pass (asyncio.Semaphore). Higher = faster but uses more API quota.",
            ),
        ),
        # Add ai_failure_reason field for model_failed status
        migrations.AddField(
            model_name="job",
            name="ai_failure_reason",
            field=models.TextField(
                blank=True,
                null=True,
                help_text="Reason for last AI model failure (model name, error message)",
            ),
        ),
        # Extend ai_processing_status max_length to accommodate new choices
        migrations.AlterField(
            model_name="job",
            name="ai_processing_status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("getting_ready", "Getting Ready"),
                    ("assigned", "Assigned"),
                    ("in-progress", "In Progress"),
                    ("completed", "Completed"),
                    ("failed", "Failed"),
                    ("skipped", "Skipped"),
                    ("paused", "Paused"),
                    ("model_failed", "Model Failed"),
                ],
                default="pending",
                help_text="Status of AI Processing stage",
                max_length=20,
            ),
        ),
    ]
