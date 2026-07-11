import logging
from typing import Dict, Any, Optional
from django.conf import settings

from .base_provider import BaseLLMProvider
from apps.common.ai_model_config import get_default_model
from .openai_provider import OpenAIProvider
from .anthropic_provider import AnthropicProvider
from .gemini_provider import GeminiProvider
from .bedrock_provider import BedrockProvider

logger = logging.getLogger(__name__)


class LLMProviderFactory:
    PROVIDERS = {
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "gemini": GeminiProvider,
        "bedrock": BedrockProvider,
    }

    @classmethod
    def create_provider(
        cls, provider_name: str, config: Dict[str, Any]
    ) -> Optional[BaseLLMProvider]:

        try:
            provider_class = cls.PROVIDERS.get(provider_name.lower())

            if not provider_class:
                logger.error(f"Unknown provider: {provider_name}")
                return None

            # Validate configuration
            if not provider_class().validate_config(config):
                logger.error(f"Invalid configuration for provider: {provider_name}")
                return None

            # Create provider instance
            if provider_name.lower() == "openai":
                return provider_class(
                    api_key=config["api_key"], organization=config.get("organization")
                )
            elif provider_name.lower() == "anthropic":
                return provider_class(api_key=config["api_key"])
            elif provider_name.lower() == "gemini":
                return provider_class(api_key=config["api_key"])
            elif provider_name.lower() == "bedrock":
                # Bedrock pulls bearer token, region, and default model ID from
                # settings (env-based). Anything passed in config overrides.
                return provider_class(
                    api_key=config.get("api_key", ""),
                    region=config.get("region", ""),
                    model_id=config.get("model", ""),
                )
            else:
                logger.error(f"Unsupported provider: {provider_name}")
                return None

        except Exception as e:
            logger.error(f"Error creating provider {provider_name}: {str(e)}")
            return None

    @classmethod
    def get_available_providers(cls) -> Dict[str, Dict[str, Any]]:

        providers_info = {}

        for name, provider_class in cls.PROVIDERS.items():
            try:
                # Create a temporary instance to get provider info
                temp_provider = provider_class()
                providers_info[name] = temp_provider.get_provider_info()
            except Exception as e:
                logger.warning(f"Could not get info for provider {name}: {str(e)}")
                providers_info[name] = {
                    "name": name.title(),
                    "description": f"{name.title()} provider",
                    "supported_models": [],
                    "features": [],
                }

        return providers_info

    @classmethod
    def get_provider_config(cls, provider_name: str) -> Dict[str, Any]:

        config = {}

        if provider_name.lower() == "openai":
            config = {
                "api_key": getattr(settings, "OPENAI_API_KEY", ""),
                "organization": getattr(settings, "OPENAI_ORGANIZATION", None),
                "model": getattr(settings, "OPENAI_MODEL", get_default_model("openai")),
                "temperature": getattr(settings, "OPENAI_TEMPERATURE", 0.7),
                "max_tokens": getattr(settings, "OPENAI_MAX_TOKENS", 2000),
                "batch_size": getattr(settings, "OPENAI_BATCH_SIZE", 50),
            }
        elif provider_name.lower() == "anthropic":
            config = {
                "api_key": getattr(settings, "ANTHROPIC_API_KEY", ""),
                "model": getattr(settings, "ANTHROPIC_MODEL", get_default_model("anthropic")),
                "temperature": getattr(settings, "ANTHROPIC_TEMPERATURE", 0.7),
                "max_tokens": getattr(settings, "ANTHROPIC_MAX_TOKENS", 2000),
                "batch_size": getattr(settings, "ANTHROPIC_BATCH_SIZE", 5),
            }
        elif provider_name.lower() == "gemini":
            config = {
                "api_key": getattr(settings, "GEMINI_API_KEY", ""),
                "model": getattr(settings, "GEMINI_MODEL", get_default_model("google")),
                "temperature": getattr(settings, "GEMINI_TEMPERATURE", 0.7),
                "max_tokens": getattr(settings, "GEMINI_MAX_TOKENS", 2000),
                "batch_size": getattr(settings, "GEMINI_BATCH_SIZE", 8),
            }
        elif provider_name.lower() == "bedrock":
            # api_key is read by the caller from AIProvider DB row (Fernet-
            # decrypted via the .api_key property), exactly like the other
            # providers. Only region / model / tuning settings come from env.
            config = {
                "api_key": "",  # caller fills this in from get_api_key()
                "region": getattr(settings, "BEDROCK_REGION", "us-east-1"),
                "model": getattr(
                    settings,
                    "BEDROCK_MODEL_ID",
                    get_default_model("bedrock"),
                ),
                "temperature": getattr(settings, "BEDROCK_TEMPERATURE", 0.7),
                "max_tokens": getattr(settings, "BEDROCK_MAX_TOKENS", 8000),
                "batch_size": getattr(settings, "BEDROCK_BATCH_SIZE", 5),
            }

        return config

    @classmethod
    def validate_provider_config(
        cls, provider_name: str, config: Dict[str, Any]
    ) -> bool:

        try:
            provider_class = cls.PROVIDERS.get(provider_name.lower())

            if not provider_class:
                return False

            return provider_class().validate_config(config)

        except Exception as e:
            logger.error(f"Error validating config for {provider_name}: {str(e)}")
            return False
