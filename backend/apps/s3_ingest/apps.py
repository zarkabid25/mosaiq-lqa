from django.apps import AppConfig


class S3IngestConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.s3_ingest"
    verbose_name = "S3 Ingest"
