from django.apps import AppConfig


class MqmAudibleApisConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.mqm_audible_apis"
    # Preserve the historical app_label so existing migrations + DB tables
    # (e.g. ``external_api_keys`` and other ``external_api_*`` tables) keep
    # resolving without a destructive schema rewrite. The folder rename is
    # purely a Python-import-path change.
    label = "external_api"
    verbose_name = "MQM Audible APIs (inbound HMAC + outbound notifications)"
