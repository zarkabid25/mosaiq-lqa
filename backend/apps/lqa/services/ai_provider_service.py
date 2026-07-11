"""
AI Provider Service
Integrates with MosAIQ-LQA LLM providers for AI processing
"""

import asyncio
import json
import logging
from typing import Dict, List, Any, Optional
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from apps.ai_providers.models import AIProvider, DEFAULT_PROVIDER_MODELS
from apps.jobs.models import Job

logger = logging.getLogger(__name__)


class AIProviderService:
    """
    Service for handling AI provider interactions
    """

    @classmethod
    def get_ai_config(cls, job: Job, ai_pass: int) -> Dict[str, Any]:
        """
        Get AI configuration for a specific pass

        Args:
            job: Job object
            ai_pass: 1 for first pass, 2 for second pass

        Returns:
            Dict with AI configuration
        """
        try:
            if ai_pass == 1:
                provider = job.ai1_provider
                model_name = job.ai1_model_name
            elif ai_pass == 2:
                provider = job.ai2_provider
                model_name = job.ai2_model_name
            else:
                raise ValueError(f"Invalid AI pass: {ai_pass}")

            if not provider:
                raise ValueError(
                    f"AI provider not configured for pass {ai_pass}"
                )

            if not model_name:
                raise ValueError(
                    f"AI model name not configured for pass {ai_pass}"
                )

            return {
                "provider": provider,
                "model_name": model_name,
                "api_key": provider.api_key,
                "provider_name": provider.provider,
                "base_url": provider.api_base_url,
                "temperature": 0.0,  # Default temperature
                "max_tokens": 8000,  # Default max tokens
            }

        except Exception as e:
            logger.error(
                f"Error getting AI config for job {job.id}, pass {ai_pass}: {str(e)}"
            )
            raise

    @classmethod
    def call_ai_provider_sync(
        cls,
        provider_config: Dict[str, Any],
        prompt_parts: List[Dict[str, str]],
    ) -> List[Dict[str, Any]]:
        """Synchronous provider call for testing without asyncio"""
        provider_name = provider_config["provider_name"].lower()
        model_name = provider_config["model_name"]

        if "openai" in provider_name or "gpt" in model_name.lower():
            from apps.lqa.llm.openai_provider import OpenAIProvider

            provider = OpenAIProvider(
                api_key=provider_config["api_key"],
                config={"model": model_name},
            )
        elif "anthropic" in provider_name or "claude" in model_name.lower():
            from apps.lqa.llm.anthropic_provider import AnthropicProvider

            provider = AnthropicProvider(
                api_key=provider_config["api_key"],
                config={"model": model_name},
            )
        elif "google" in provider_name or "gemini" in model_name.lower():
            from apps.lqa.llm.gemini_provider import GeminiProvider

            provider = GeminiProvider(
                api_key=provider_config["api_key"],
                config={"model": model_name},
            )
        else:
            raise ValueError(f"Unsupported provider: {provider_name}")

        # Prepare prompts
        prompts = [{"prompt": part["content"]} for part in prompt_parts]

        # Run synchronously
        import asyncio

        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        results = loop.run_until_complete(
            provider.process_batch(prompts, {"model": model_name})
        )

        return results

    @classmethod
    async def call_ai_provider_async(
        cls,
        provider_config: Dict[str, Any],
        prompt_parts: List[Dict[str, str]],
    ) -> List[Dict[str, Any]]:
        """Asynchronous provider call"""
        provider_name = provider_config["provider_name"].lower()
        model_name = provider_config["model_name"]

        if "openai" in provider_name or "gpt" in model_name.lower():
            from apps.lqa.llm.openai_provider import OpenAIProvider

            provider = OpenAIProvider(
                api_key=provider_config["api_key"],
                config={"model": model_name},
            )
        elif "anthropic" in provider_name or "claude" in model_name.lower():
            from apps.lqa.llm.anthropic_provider import AnthropicProvider

            provider = AnthropicProvider(
                api_key=provider_config["api_key"],
                config={"model": model_name},
            )
        elif "google" in provider_name or "gemini" in model_name.lower():
            from apps.lqa.llm.gemini_provider import GeminiProvider

            provider = GeminiProvider(
                api_key=provider_config["api_key"],
                config={"model": model_name},
            )
        else:
            raise ValueError(f"Unsupported provider: {provider_name}")

        # Prepare prompts
        prompts = [{"prompt": part["content"]} for part in prompt_parts]

        results = await provider.process_batch(prompts, {"model": model_name})

        return results

    @classmethod
    def get_provider_for_model(cls, model_name: str) -> Optional[AIProvider]:
        """
        Get the provider for a given model name.
        
        Args:
            model_name: Name of the model (e.g., 'gpt-4', 'claude-opus-4.5')
            
        Returns:
            AIProvider object if found, None otherwise
        """
        model_lower = model_name.lower()
        
        # Determine provider type from model name
        if any(tok in model_lower for tok in ("gpt", "o1", "o3", "o4")):
            provider_name = "openai"
        elif "claude" in model_lower:
            provider_name = "anthropic"
        elif "gemini" in model_lower:
            provider_name = "google"
        else:
            return None
        
        # Try to find provider by provider value
        provider = AIProvider.objects.filter(
            provider__iexact=provider_name
        ).first()
        
        return provider

    @classmethod
    def validate_model_for_provider(cls, provider: AIProvider, model_name: str) -> bool:
        """
        Check if a model name is valid for a provider.
        
        Args:
            provider: AIProvider object
            model_name: Name of the model
            
        Returns:
            True if valid, False otherwise
        """
        if not provider:
            return True  # Allow if no provider defined
        
        models = DEFAULT_PROVIDER_MODELS.get(provider.provider.lower(), [])
        if not models:
            return True  # Allow if no models list defined
        
        return model_name in models


class AIProviderError(Exception):
    """Custom exception for AI provider errors"""

    pass


class RateLimitError(Exception):
    """Custom exception for rate limit errors"""

    pass


class AIProviderConnectionError(Exception):
    """Custom exception for connection errors"""

    pass
