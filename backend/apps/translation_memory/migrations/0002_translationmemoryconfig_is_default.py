from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("translation_memory", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="translationmemoryconfig",
            name="is_default",
            field=models.BooleanField(
                db_index=True,
                default=False,
                help_text=(
                    "If True, this TM is pre-selected in the job-creation wizard "
                    "for jobs matching (client, source_language, target_language). "
                    "At most one default per scope; setting True transparently "
                    "unsets the previous default in the same scope."
                ),
            ),
        ),
        migrations.AddConstraint(
            model_name="translationmemoryconfig",
            constraint=models.UniqueConstraint(
                fields=("client", "source_language", "target_language"),
                condition=Q(is_default=True, is_deleted=False),
                name="tm_one_default_per_scope",
            ),
        ),
    ]
