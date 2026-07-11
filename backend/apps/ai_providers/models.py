from django.contrib.auth import get_user_model
from django.db import models

from apps.common.cipher import decrypt_string, encrypt_string
from apps.common.ai_model_config import get_all_models
from apps.common.identifiers import assign_uuid_if_missing
from apps.common.managers import SoftDeleteManager, AllObjectsManager

User = get_user_model()


# AI Provider Choices - Separate list for provider selection
class AIProviderChoices(models.TextChoices):
    OPENAI = "openai", "OpenAI"
    ANTHROPIC = "anthropic", "Anthropic"
    GOOGLE = "google", "Google AI"
    BEDROCK = "bedrock", "AWS Bedrock"


# Default models for each provider — sourced from ai_models.yml
DEFAULT_PROVIDER_MODELS = get_all_models()

class AIProvider(models.Model):
    """
    AI service provider.

    Stores provider (from choices) and encrypted API key.
    Models are retrieved from DEFAULT_PROVIDER_MODELS based on provider value.
    """

    uuid = models.CharField(
        max_length=8,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
        editable=False,
        help_text="Opaque 8-char base62 public identifier (auto-generated).",
    )

    # Provider - uses choices from AIProviderChoices
    provider = models.CharField(
        max_length=50,
        choices=AIProviderChoices.choices,
        unique=True,
        null=True, blank=True
    )

    # Encrypted API key
    encrypted_api_key = models.TextField(
        null=True,
        blank=True,
    )

    # API Configuration (optional)
    api_base_url = models.URLField(
        blank=True,
    )

    is_exceeded = models.BooleanField(
        default=False,
    )

    # Audit fields
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="User who created this provider",
    )

    class Meta:
        db_table = "ai_providers"



    @property
    def api_key(self):
        """Decrypt and return the API key."""
        if self.encrypted_api_key:
            try:
                return decrypt_string(self.encrypted_api_key)
            except Exception:
                return None
        return None

    def set_api_key(self, plaintext_key: str):
        """Encrypt and store the API key."""
        if plaintext_key:
            self.encrypted_api_key = encrypt_string(plaintext_key)
        else:
            self.encrypted_api_key = None

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)


class ModelPricing(models.Model):
    """
    Per-model pricing for AI cost estimation.

    Stores input/output cost per 1M tokens for each model.
    Updated daily via Celery beat task from LiteLLM pricing data.
    """

    provider = models.CharField(
        max_length=50,
        choices=AIProviderChoices.choices,
        db_index=True,
    )
    model_name = models.CharField(
        max_length=100,
        db_index=True,
    )
    input_cost_per_million = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        help_text="Cost in USD per 1M input tokens",
    )
    output_cost_per_million = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        help_text="Cost in USD per 1M output tokens",
    )
    cache_creation_cost_per_million = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
        help_text="Cost in USD per 1M tokens to write to prompt cache (typically 1.25x input)",
    )
    cache_read_cost_per_million = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
        help_text="Cost in USD per 1M tokens to read from prompt cache (typically 0.1x input)",
    )
    context_window = models.IntegerField(
        null=True,
        blank=True,
        help_text="Maximum context window size in tokens",
    )
    max_output_tokens = models.IntegerField(
        null=True,
        blank=True,
        help_text="Maximum output tokens per request",
    )
    source = models.CharField(
        max_length=50,
        default="litellm",
        help_text="Pricing data source (litellm or manual)",
    )
    last_updated_from_source = models.DateTimeField(
        help_text="When the pricing data was last fetched from source",
    )

    # Soft delete
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        db_table = "model_pricing"
        unique_together = ["provider", "model_name"]
        ordering = ["provider", "model_name"]

    def __str__(self):
        return f"{self.provider}/{self.model_name} (${self.input_cost_per_million}/${self.output_cost_per_million} per 1M)"


