"""
Add processing log report field to Job and actor/agent_identifier fields to JobLog.
Also extends JobLog.step choices with lifecycle events.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("jobs", "0009_add_percentage_and_number_of_words"),
    ]

    operations = [
        migrations.AddField(
            model_name="job",
            name="processing_log_report",
            field=models.FileField(
                blank=True,
                help_text="Path to the generated processing log report file",
                null=True,
                upload_to="job_reports/",
            ),
        ),
        migrations.AddField(
            model_name="joblog",
            name="actor",
            field=models.ForeignKey(
                blank=True,
                help_text="User who triggered this action (start, pause, resume, etc.)",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="acted_logs",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="joblog",
            name="agent_identifier",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Which AI agent: agent1, agent2, or system",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="joblog",
            name="step",
            field=models.CharField(
                blank=True,
                choices=[
                    ("config", "Configuration Loading"),
                    ("parsing", "File Parsing"),
                    ("filtering", "Applying Filters"),
                    ("termbase", "Termbase Processing"),
                    ("style_guide", "Style Guide Loading"),
                    ("agent1", "First LQA Pass"),
                    ("agent2", "Review Pass"),
                    ("output", "Output Generation"),
                    ("finalize", "Finalization"),
                    ("error_recovery", "Error Recovery"),
                    ("cleanup", "Cleanup"),
                    ("job_initiated", "Job Initiated"),
                    ("job_queued", "Job Queued"),
                    ("job_started", "Job Processing Started"),
                    ("job_paused", "Job Paused"),
                    ("job_resumed", "Job Resumed"),
                    ("job_completed", "Job Completed"),
                    ("job_failed", "Job Failed"),
                    ("job_cancelled", "Job Cancelled"),
                    ("model_switched", "AI Model Switched"),
                    ("checkpoint_saved", "Checkpoint Saved"),
                    ("progress_saved", "Progress Saved to DB"),
                    ("report_generated", "Report Generated"),
                ],
                max_length=50,
            ),
        ),
    ]
