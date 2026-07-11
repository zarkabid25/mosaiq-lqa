import asyncio
import json
import logging
from typing import List, Dict, Any

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from .base_provider import BaseLLMProvider
from apps.common.ai_model_config import get_models, get_default_model, get_aliases

logger = logging.getLogger(__name__)


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Claude API provider for LLM processing"""

    def __init__(self, api_key: str):
        """
        Initialize Anthropic provider

        Args:
            api_key: Anthropic API key
        """
        self.api_key = api_key
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        """Initialize Anthropic client"""
        try:
            self.client = anthropic.Anthropic(api_key=self.api_key)
            logger.info("Anthropic client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Anthropic client: {str(e)}")
            raise

    async def process_batch(
        self, prompts: List[Dict[str, str]], config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:

        try:
            results = []

            # Process prompts in batches to avoid rate limits
            batch_size = config.get("batch_size", 5)  # Claude has stricter rate limits

            for i in range(0, len(prompts), batch_size):
                batch = prompts[i : i + batch_size]
                batch_results = await self._process_batch_chunk(batch, config)
                results.extend(batch_results)

                # Add delay between batches to respect rate limits
                if i + batch_size < len(prompts):
                    await asyncio.sleep(2)  # Longer delay for Claude

            return results

        except Exception as e:
            logger.error(f"Error processing batch with Anthropic: {str(e)}")
            raise

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def _process_batch_chunk(
        self, prompts: List[Dict[str, str]], config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Process a chunk of prompts"""
        try:
            tasks = []

            for prompt in prompts:
                task = self._process_single_prompt(prompt, config)
                tasks.append(task)

            # Execute all tasks concurrently
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Handle any exceptions
            processed_results = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"Error processing prompt {i}: {str(result)}")
                    processed_results.append(
                        {"success": False, "error": str(result), "response": None}
                    )
                else:
                    processed_results.append(result)

            return processed_results

        except Exception as e:
            logger.error(f"Error processing batch chunk: {str(e)}")
            raise

    @staticmethod
    def _normalize_model_name(model_name: str) -> str:
        """
        Normalize model name to a valid Anthropic API model name.
        Alias mapping is driven by ai_models.yml — no hardcoding here.
        """
        _default = get_default_model("anthropic")

        if not model_name:
            return _default

        model_lower = model_name.lower().strip()
        model_mapping = get_aliases("anthropic")

        # Exact match in alias table
        if model_lower in model_mapping:
            normalized = model_mapping[model_lower]
            logger.info(f"Mapped model name '{model_name}' to '{normalized}'")
            return normalized

        # Already a versioned API name (contains a year)
        if any(yr in model_name for yr in ["2025", "2024", "2023", "2022"]):
            return model_name

        # Partial-name fallback using current defaults from yml
        models = get_models("anthropic")
        opus   = next((m for m in models if "opus"   in m), "claude-opus-4-6")
        sonnet = next((m for m in models if "sonnet" in m), _default)
        haiku  = next((m for m in models if "haiku"  in m), _default)

        if "opus" in model_lower:
            logger.warning(f"Model '{model_name}' not recognized, defaulting to {opus}")
            return opus
        elif "sonnet" in model_lower:
            logger.warning(f"Model '{model_name}' not recognized, defaulting to {sonnet}")
            return sonnet
        elif "haiku" in model_lower:
            logger.warning(f"Model '{model_name}' not recognized, defaulting to {haiku}")
            return haiku

        logger.warning(f"Model '{model_name}' not recognized, defaulting to {_default}")
        return _default

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def _process_single_prompt(
        self, prompt: Dict[str, str], config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Process a single prompt with Anthropic Claude"""
        try:
            # Prepare system and user messages for Claude
            system_message = prompt.get("system", "")
            user_message = prompt.get("user", "")

            # Combine system and user messages for Claude format
            if system_message:
                full_message = f"{system_message}\n\n{user_message}"
            else:
                full_message = user_message

            # Normalize model name to ensure it's a valid Anthropic API model name
            raw_model_name = config.get("model", get_default_model("anthropic"))
            normalized_model = AnthropicProvider._normalize_model_name(raw_model_name)

            # Call Anthropic API
            response = await asyncio.to_thread(
                self.client.messages.create,
                model=normalized_model,
                max_tokens=config.get("max_tokens", 2000),
                temperature=config.get("temperature", 0.7),
                top_p=config.get("top_p", 1.0),
                messages=[{"role": "user", "content": full_message}],
            )

            # Extract response
            response_text = response.content[0].text

            # Extract JSON from response
            try:
                json_response = self.extract_json_response(response_text)
                return {
                    "success": True,
                    "response": json_response,
                    "raw_response": response_text,
                    "tokens_used": response.usage.input_tokens
                    + response.usage.output_tokens,
                    "model": response.model,
                }
            except Exception as json_error:
                logger.warning(
                    f"Failed to extract JSON from response: {str(json_error)}"
                )
                return {
                    "success": True,
                    "response": {"raw_text": response_text},
                    "raw_response": response_text,
                    "tokens_used": response.usage.input_tokens
                    + response.usage.output_tokens,
                    "model": response.model,
                    "json_error": str(json_error),
                }

        except Exception as e:
            logger.error(f"Error processing single prompt with Anthropic: {str(e)}")
            raise

    def extract_json_response(self, response_text: str) -> Dict[str, Any]:

        try:
            # First try direct JSON parsing
            return json.loads(response_text)
        except json.JSONDecodeError:
            # Try to extract JSON from the response
            return self.extract_json_from_text(response_text)

    def validate_config(self, config: Dict[str, Any]) -> bool:

        required_fields = ["model", "api_key"]
        if not all(field in config for field in required_fields):
            return False

        # Validate model name (after normalization)
        model_name = config.get("model", "")
        normalized_model = AnthropicProvider._normalize_model_name(model_name)
        
        valid_models = list(get_aliases("anthropic").values()) + get_models("anthropic")

        if normalized_model not in valid_models:
            logger.warning(
                f"Model {model_name} (normalized to {normalized_model}) may not be supported. "
                f"Using it anyway, but API may reject it."
            )

        return True

    def get_provider_info(self) -> Dict[str, Any]:

        return {
            "name": "Anthropic",
            "description": "Anthropic Claude models for LQA processing",
            "supported_models": get_models("anthropic"),
            "model_aliases": get_aliases("anthropic"),
            "features": [
                "JSON response extraction",
                "Batch processing",
                "Rate limiting",
                "Retry logic",
                "High-quality reasoning",
            ],
        }
