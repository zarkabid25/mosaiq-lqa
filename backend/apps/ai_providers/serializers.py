from rest_framework import serializers
from apps.ai_providers.models import AIProvider, DEFAULT_PROVIDER_MODELS, AIProviderChoices, ModelPricing


class AIProviderListSerializer(serializers.ModelSerializer):
    """Serializer for listing AI providers (without sensitive data)."""
    
    provider_display = serializers.CharField(source="get_provider_display", read_only=True)
    models = serializers.SerializerMethodField()
    models_count = serializers.SerializerMethodField()

    class Meta:
        model = AIProvider
        fields = [
            "id",
            "uuid",
            "provider",
            "provider_display",
            "models",
            "models_count",
            "api_base_url",
            "is_exceeded",
        ]
        read_only_fields = ["uuid"]

    def get_models(self, obj):
        """Get models from DEFAULT_PROVIDER_MODELS based on provider value."""
        return DEFAULT_PROVIDER_MODELS.get(obj.provider.lower(), [])

    def get_models_count(self, obj):
        models = DEFAULT_PROVIDER_MODELS.get(obj.provider.lower(), [])
        return len(models)


class DefaultModelsSerializer(serializers.Serializer):
    """Serializer for returning default models per provider."""
    
    provider = serializers.CharField()
    models = serializers.ListField(child=serializers.CharField())


class AIProviderDetailSerializer(serializers.ModelSerializer):
    """Serializer for AI provider details (includes masked API key indicator)."""
    
    provider_display = serializers.CharField(source="get_provider_display", read_only=True)
    has_api_key = serializers.SerializerMethodField()
    models = serializers.SerializerMethodField()
    models_count = serializers.SerializerMethodField()

    class Meta:
        model = AIProvider
        fields = [
            "id",
            "uuid",
            "provider",
            "provider_display",
            "models",
            "models_count",
            "api_base_url",
            "is_exceeded",
            "has_api_key",
        ]
        read_only_fields = ["uuid"]

    def get_has_api_key(self, obj):
        return bool(obj.encrypted_api_key)

    def get_models(self, obj):
        """Get models from DEFAULT_PROVIDER_MODELS based on provider value."""
        return DEFAULT_PROVIDER_MODELS.get(obj.provider.lower(), [])

    def get_models_count(self, obj):
        models = DEFAULT_PROVIDER_MODELS.get(obj.provider.lower(), [])
        return len(models)


class AIProviderCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating/updating AI providers.
    
    Request format:
    {
        "provider": "openai",  // Must be one of: openai, anthropic, google
        "api_key": "sk-xxx...",  // Will be encrypted
        "api_base_url": "https://api.openai.com/v1",  // Optional
        "is_exceeded": false  // Optional, default false
    }
    
    Note: Models are automatically retrieved from DEFAULT_PROVIDER_MODELS based on provider value.
    """
    
    api_key = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        allow_null=True,
        help_text="API key (will be encrypted before storage)",
    )

    class Meta:
        model = AIProvider
        fields = [
            "provider",
            "api_key",
            "api_base_url",
            "is_exceeded",
        ]

    def validate_provider(self, value):
        """Ensure provider is a valid choice."""
        if value not in AIProviderChoices.values:
            raise serializers.ValidationError(
                f"Invalid provider '{value}'. Must be one of: {', '.join(AIProviderChoices.values)}"
            )
        return value.lower()

    def create(self, validated_data):
        """Create a new AI provider."""
        api_key = validated_data.pop("api_key", None)
        
        # Set created_by from request context
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            validated_data["created_by"] = request.user

        provider = AIProvider.objects.create(**validated_data)
        
        if api_key:
            provider.set_api_key(api_key)
            provider.save(update_fields=["encrypted_api_key"])

        return provider

    def update(self, instance, validated_data):
        """Update an existing AI provider."""
        api_key = validated_data.pop("api_key", None)

        # Update fields
        for field, value in validated_data.items():
            setattr(instance, field, value)

        # Handle API key separately
        if api_key is not None:
            if api_key:
                instance.set_api_key(api_key)
            else:
                instance.encrypted_api_key = None

        instance.save()
        return instance


class AIProviderModelsSerializer(serializers.Serializer):
    """Serializer for getting models for a provider (read-only)."""
    
    provider = serializers.CharField()
    models = serializers.ListField(
        child=serializers.CharField(max_length=100),
        help_text="List of model names from DEFAULT_PROVIDER_MODELS",
    )


class AIProviderAPIKeySerializer(serializers.Serializer):
    """Serializer for updating just the API key."""

    api_key = serializers.CharField(
        required=True,
        help_text="New API key (will be encrypted)",
    )


class ModelPricingSerializer(serializers.ModelSerializer):
    """Serializer for model pricing list endpoint."""

    last_updated = serializers.DateTimeField(source="last_updated_from_source")

    class Meta:
        model = ModelPricing
        fields = [
            "id",
            "provider",
            "model_name",
            "input_cost_per_million",
            "output_cost_per_million",
            "cache_creation_cost_per_million",
            "cache_read_cost_per_million",
            "context_window",
            "max_output_tokens",
            "source",
            "last_updated",
        ]
