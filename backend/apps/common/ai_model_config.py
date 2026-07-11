"""
Central AI model configuration loader.
Reads ai_models.yml from the project root.

Usage:
    from apps.common.ai_model_config import get_models, get_default_model, get_aliases

    get_models("openai")          # ["gpt-5.4", "gpt-5.4-pro", ...]
    get_default_model("openai")   # "gpt-5.4"
    get_aliases("anthropic")      # {"claude-sonnet-4.5": "claude-sonnet-4-6", ...}
    get_all_models()              # {"openai": [...], "anthropic": [...], "google": [...]}
"""

import yaml
from functools import lru_cache
from pathlib import Path

_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "ai_models.yml"


@lru_cache(maxsize=1)
def _load() -> dict:
    with open(_CONFIG_PATH) as f:
        return yaml.safe_load(f)


def get_models(provider: str) -> list:
    """Return model list for a provider."""
    return _load()["providers"][provider]["models"]


def get_default_model(provider: str) -> str:
    """Return the default model ID for a provider."""
    return _load()["providers"][provider]["default"]


def get_aliases(provider: str) -> dict:
    """Return alias → API model ID mapping for a provider."""
    return _load()["providers"].get(provider, {}).get("aliases", {})


def get_all_models() -> dict:
    """Return {provider: [models]} for all providers."""
    cfg = _load()
    return {p: cfg["providers"][p]["models"] for p in cfg["providers"]}
