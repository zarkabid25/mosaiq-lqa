from django.apps import AppConfig


class AudibleS3Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audible_s3"
    verbose_name = "Audible S3 Integration"
