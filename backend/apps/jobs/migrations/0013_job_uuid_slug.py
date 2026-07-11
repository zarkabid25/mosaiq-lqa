from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0012_job_translation_memory'),
    ]

    operations = [
        migrations.AddField(
            model_name='job',
            name='uuid',
            field=models.CharField(
                blank=True,
                db_index=True,
                editable=False,
                help_text='Opaque 8-char base62 public identifier (auto-generated).',
                max_length=8,
                null=True,
                unique=True,
            ),
        ),
        migrations.AddField(
            model_name='job',
            name='slug',
            field=models.SlugField(
                blank=True,
                help_text='Human-readable URL-safe slug (auto-generated from name).',
                max_length=120,
                null=True,
                unique=True,
            ),
        ),
    ]
