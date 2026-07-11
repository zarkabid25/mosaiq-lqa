from django.contrib import admin
from .models import AIProvider, DEFAULT_PROVIDER_MODELS, ModelPricing


@admin.register(AIProvider)
class AIProviderAdmin(admin.ModelAdmin):
    list_display = ("provider", "get_provider_display", "is_exceeded", "models_count", "has_api_key")
    list_filter = ("provider", "is_exceeded")
    search_fields = ("provider",)
    ordering = ("provider",)

    fieldsets = (
        ("Provider Information", {"fields": ("provider",)}),
        ("API Configuration", {"fields": ("api_base_url", "encrypted_api_key")}),
        ("Status", {"fields": ("is_exceeded",)}),
    )

    def models_count(self, obj):
        """Get models count from DEFAULT_PROVIDER_MODELS."""
        models = DEFAULT_PROVIDER_MODELS.get(obj.provider.lower(), [])
        return len(models)
    models_count.short_description = "Models Count"

    def has_api_key(self, obj):
        """Check if provider has an API key."""
        return bool(obj.encrypted_api_key)
    has_api_key.boolean = True
    has_api_key.short_description = "Has API Key"


@admin.register(ModelPricing)
class ModelPricingAdmin(admin.ModelAdmin):
    list_display = (
        "provider",
        "model_name",
        "input_cost_per_million",
        "output_cost_per_million",
        "context_window",
        "source",
        "last_updated_from_source",
    )
    list_filter = ("provider", "source")
    search_fields = ("model_name",)
    ordering = ("provider", "model_name")
    readonly_fields = ("created_at", "updated_at")

    fieldsets = (
        ("Model", {"fields": ("provider", "model_name")}),
        ("Pricing (USD per 1M tokens)", {"fields": ("input_cost_per_million", "output_cost_per_million", "cache_creation_cost_per_million", "cache_read_cost_per_million")}),
        ("Capabilities", {"fields": ("context_window", "max_output_tokens")}),
        ("Metadata", {"fields": ("source", "last_updated_from_source", "created_at", "updated_at")}),
    )
