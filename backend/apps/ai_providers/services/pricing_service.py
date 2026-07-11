"""
Pricing Service
Fetches and manages AI model pricing data from LiteLLM's open-source database.
"""

import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import requests
import yaml
from django.conf import settings
from django.utils import timezone
from pathlib import Path

from apps.ai_providers.models import AIProviderChoices, ModelPricing
from apps.common.ai_model_config import get_all_models, get_default_model

logger = logging.getLogger(__name__)

SEED_FILE_PATH = Path(__file__).resolve().parent.parent.parent.parent / "resources" / "pricing_seed.yml"

PROVIDER_KEY_PREFIXES = {
    "anthropic": ["claude-", "anthropic/"],
    "openai": ["gpt-", "openai/", "o1-", "o3-", "o4-"],
    "google": ["gemini/", "gemini-"],
    "bedrock": ["bedrock/", "us.anthropic.", "us.amazon.", "eu.anthropic.", "eu.amazon."],
}


class PricingService:
    """Handles fetching, parsing, and storing AI model pricing data."""

    @classmethod
    def fetch_and_update_pricing(cls) -> Dict[str, int]:
        """
        Fetch latest pricing from LiteLLM and upsert into the database.

        Returns:
            Dict with keys: updated, created, skipped, errors
        """
        stats = {"updated": 0, "created": 0, "skipped": 0, "errors": []}
        active_models = get_all_models()
        now = timezone.now()

        pricing_data = cls._fetch_litellm_pricing()
        if pricing_data is None:
            logger.warning("LiteLLM fetch failed, falling back to seed file.")
            pricing_data = cls._load_seed_pricing()

        if not pricing_data:
            stats["errors"].append("No pricing data available from any source.")
            return stats

        for provider, model_list in active_models.items():
            for model_name in model_list:
                try:
                    price_entry = cls._find_model_pricing(
                        pricing_data, provider, model_name
                    )
                    if not price_entry:
                        stats["skipped"] += 1
                        logger.debug(
                            "No pricing found for %s/%s", provider, model_name
                        )
                        continue

                    costs = cls._extract_costs(price_entry)

                    _, created = ModelPricing.objects.update_or_create(
                        provider=provider,
                        model_name=model_name,
                        defaults={
                            "input_cost_per_million": costs["input"],
                            "output_cost_per_million": costs["output"],
                            "cache_creation_cost_per_million": costs["cache_creation"],
                            "cache_read_cost_per_million": costs["cache_read"],
                            "context_window": costs["context_window"],
                            "max_output_tokens": costs["max_output"],
                            "source": "litellm",
                            "last_updated_from_source": now,
                            "is_deleted": False,
                        },
                    )

                    if created:
                        stats["created"] += 1
                    else:
                        stats["updated"] += 1

                    logger.info(
                        "%s %s/%s: input=$%s/1M, output=$%s/1M, cache_read=$%s/1M",
                        "Created" if created else "Updated",
                        provider,
                        model_name,
                        costs["input"],
                        costs["output"],
                        costs["cache_read"],
                    )
                except Exception as e:
                    error_msg = f"{provider}/{model_name}: {str(e)}"
                    stats["errors"].append(error_msg)
                    logger.exception("Error processing pricing for %s", error_msg)

        logger.info(
            "Pricing update complete: %d created, %d updated, %d skipped, %d errors",
            stats["created"],
            stats["updated"],
            stats["skipped"],
            len(stats["errors"]),
        )
        return stats

    @classmethod
    def get_all_pricing(cls) -> List[ModelPricing]:
        """Return all active model pricing records."""
        return list(ModelPricing.objects.all().order_by("provider", "model_name"))

    @classmethod
    def get_pricing_for_models(
        cls, model_names: List[str]
    ) -> Dict[str, ModelPricing]:
        """
        Get pricing records for specific model names.

        Returns:
            Dict mapping model_name -> ModelPricing instance
        """
        records = ModelPricing.objects.filter(model_name__in=model_names)
        return {r.model_name: r for r in records}

    @classmethod
    def get_pricing_by_provider(cls, provider: str) -> List[ModelPricing]:
        """Return pricing records for a specific provider."""
        return list(
            ModelPricing.objects.filter(provider=provider).order_by("model_name")
        )

    @classmethod
    def get_default_model_pricing(cls) -> Dict[str, Optional[ModelPricing]]:
        """Return pricing for the default model of each provider."""
        result = {}
        for provider in AIProviderChoices.values:
            try:
                default_model = get_default_model(provider)
                result[provider] = ModelPricing.objects.filter(
                    provider=provider, model_name=default_model
                ).first()
            except (KeyError, Exception):
                result[provider] = None
        return result

    # ── Private Methods ──────────────────────────────────────────────

    @classmethod
    def _fetch_litellm_pricing(cls) -> Optional[dict]:
        """Fetch pricing JSON from LiteLLM GitHub repository."""
        try:
            url = settings.LITELLM_PRICING_URL
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            data = response.json()
            logger.info(
                "Fetched LiteLLM pricing data: %d entries", len(data)
            )
            return data
        except requests.RequestException as e:
            logger.error("Failed to fetch LiteLLM pricing: %s", e)
            return None
        except ValueError as e:
            logger.error("Failed to parse LiteLLM pricing JSON: %s", e)
            return None

    @classmethod
    def _load_seed_pricing(cls) -> Optional[dict]:
        """Load fallback pricing from the seed YAML file."""
        if not SEED_FILE_PATH.exists():
            logger.warning("Seed pricing file not found: %s", SEED_FILE_PATH)
            return None
        try:
            with open(SEED_FILE_PATH) as f:
                seed_data = yaml.safe_load(f)
            return cls._convert_seed_to_litellm_format(seed_data)
        except Exception as e:
            logger.error("Failed to load seed pricing: %s", e)
            return None

    @classmethod
    def _convert_seed_to_litellm_format(cls, seed_data: dict) -> dict:
        """Convert seed YAML format to LiteLLM-compatible dict."""
        result = {}
        for provider, models in seed_data.get("providers", {}).items():
            for model in models.get("models", []):
                model_name = model["name"]
                entry = {
                    "input_cost_per_token": model["input_cost_per_million"] / 1_000_000,
                    "output_cost_per_token": model["output_cost_per_million"] / 1_000_000,
                    "max_input_tokens": model.get("context_window"),
                    "max_tokens": model.get("max_output_tokens"),
                    "litellm_provider": provider,
                }
                if model.get("cache_creation_cost_per_million") is not None:
                    entry["cache_creation_input_token_cost"] = model["cache_creation_cost_per_million"] / 1_000_000
                if model.get("cache_read_cost_per_million") is not None:
                    entry["cache_read_input_token_cost"] = model["cache_read_cost_per_million"] / 1_000_000
                result[model_name] = entry
        return result

    @classmethod
    def _find_model_pricing(
        cls, pricing_data: dict, provider: str, model_name: str
    ) -> Optional[dict]:
        """
        Find pricing entry for a model in the LiteLLM data.

        LiteLLM uses various key formats:
          - Direct: "claude-sonnet-4-6"
          - Prefixed: "anthropic/claude-sonnet-4-6"
          - Provider-specific: "gemini/gemini-2.5-flash"
        """
        lookup_keys = cls._generate_lookup_keys(provider, model_name)

        for key in lookup_keys:
            if key in pricing_data:
                entry = pricing_data[key]
                if cls._has_valid_pricing(entry):
                    return entry

        return None

    @classmethod
    def _generate_lookup_keys(cls, provider: str, model_name: str) -> List[str]:
        """
        Generate possible lookup keys for a model in LiteLLM data.

        LiteLLM uses inconsistent key formats:
          - "claude-sonnet-4-6" (bare)
          - "anthropic/claude-sonnet-4-6" (slash prefix)
          - "anthropic.claude-sonnet-4-6" (dot prefix — Bedrock style)
          - "gemini/gemini-2.5-flash" (slash prefix for Google)
          - "bedrock/anthropic.claude-3-5-haiku-20241022-v1:0" (Bedrock Claude)
          - "bedrock/amazon.nova-lite-v1:0" (Bedrock Nova)
        """
        keys = [
            model_name,
            f"{provider}/{model_name}",
            f"{provider}.{model_name}",
        ]

        if provider == "google":
            keys.extend([
                f"gemini/{model_name}",
                f"vertex_ai/{model_name}",
            ])

        if provider == "bedrock":
            # Our IDs carry a cross-region inference profile prefix (us. / eu.)
            # which LiteLLM's catalogue doesn't use. Strip it for lookups.
            import re
            stripped = re.sub(r"^(us|eu)\.", "", model_name)
            keys.extend([
                f"bedrock/{stripped}",
                stripped,
                f"bedrock/{model_name}",
            ])

        return keys

    @classmethod
    def _has_valid_pricing(cls, entry: dict) -> bool:
        """Check if a pricing entry has the required cost fields."""
        return (
            "input_cost_per_token" in entry
            and "output_cost_per_token" in entry
            and entry["input_cost_per_token"] is not None
            and entry["output_cost_per_token"] is not None
        )

    @classmethod
    def _extract_costs(cls, entry: dict) -> Dict[str, Any]:
        """
        Extract and convert costs from a LiteLLM pricing entry.

        LiteLLM stores cost per token; we store cost per 1M tokens.
        Includes cache pricing if available.
        """
        to_million = Decimal("1000000")

        input_cost = Decimal(str(entry["input_cost_per_token"])) * to_million
        output_cost = Decimal(str(entry["output_cost_per_token"])) * to_million

        cache_creation = None
        if entry.get("cache_creation_input_token_cost") is not None:
            cache_creation = Decimal(str(entry["cache_creation_input_token_cost"])) * to_million

        cache_read = None
        if entry.get("cache_read_input_token_cost") is not None:
            cache_read = Decimal(str(entry["cache_read_input_token_cost"])) * to_million

        context_window = entry.get("max_input_tokens") or entry.get("max_tokens")
        max_output = entry.get("max_output_tokens") or entry.get("max_tokens")

        return {
            "input": input_cost,
            "output": output_cost,
            "cache_creation": cache_creation,
            "cache_read": cache_read,
            "context_window": int(context_window) if isinstance(context_window, (int, float)) else None,
            "max_output": int(max_output) if isinstance(max_output, (int, float)) else None,
        }
