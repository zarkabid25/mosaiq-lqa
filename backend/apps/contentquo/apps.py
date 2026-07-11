from django.apps import AppConfig


class ContentQuoConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.contentquo"
    verbose_name = "ContentQuo Integration"

    def ready(self):
        # Connect the terminal-state Job signal that fires outbound webhooks.
        from . import signals  # noqa: F401
