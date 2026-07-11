import logging
import json
import asyncio
from typing import List, Dict, Any
import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential

from .base_provider import BaseLLMProvider
from apps.common.ai_model_config import get_models, get_default_model

logger = logging.getLogger(__name__)


class GeminiProvider(BaseLLMProvider):

    def __init__(self, api_key: str):
        """
        Initialize Gemini provider

        Args:
            api_key: Google AI API key
        """
        self.api_key = api_key
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        """Initialize Gemini client"""
        try:
            genai.configure(api_key=self.api_key)
            logger.info("Gemini client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini client: {str(e)}")
            raise

    async def process_batch(
        self, prompts: List[Dict[str, str]], config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:

        try:
            results = []

            # Process prompts in batches to avoid rate limits
            batch_size = config.get("batch_size", 8)  # Gemini rate limits

            for i in range(0, len(prompts), batch_size):
                batch = prompts[i : i + batch_size]
                batch_results = await self._process_batch_chunk(batch, config)
                results.extend(batch_results)

                # Add delay between batches to respect rate limits
                if i + batch_size < len(prompts):
                    await asyncio.sleep(1.5)

            return results

        except Exception as e:
            logger.error(f"Error processing batch with Gemini: {str(e)}")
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

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def _process_single_prompt(
        self, prompt: Dict[str, str], config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Process a single prompt with Google Gemini"""
        try:
            # Get model
            model_name = config.get("model", get_default_model("google"))
            model = genai.GenerativeModel(model_name)

            # Prepare system and user messages for Gemini
            system_message = prompt.get("system", "")
            user_message = prompt.get("user", "")

            # Combine system and user messages for Gemini format
            if system_message:
                full_message = f"{system_message}\n\n{user_message}"
            else:
                full_message = user_message

            # Configure generation parameters
            generation_config = genai.types.GenerationConfig(
                temperature=config.get("temperature", 0.7),
                top_p=config.get("top_p", 1.0),
                top_k=config.get("top_k", 40),
                max_output_tokens=config.get("max_tokens", 2000),
            )

            # Call Gemini API
            response = await asyncio.to_thread(
                model.generate_content,
                full_message,
                generation_config=generation_config,
            )

            # Extract response
            response_text = response.text

            # Extract JSON from response
            try:
                json_response = self.extract_json_response(response_text)
                return {
                    "success": True,
                    "response": json_response,
                    "raw_response": response_text,
                    "tokens_used": (
                        response.usage_metadata.total_token_count
                        if hasattr(response, "usage_metadata")
                        else 0
                    ),
                    "model": model_name,
                }
            except Exception as json_error:
                logger.warning(
                    f"Failed to extract JSON from response: {str(json_error)}"
                )
                return {
                    "success": True,
                    "response": {"raw_text": response_text},
                    "raw_response": response_text,
                    "tokens_used": (
                        response.usage_metadata.total_token_count
                        if hasattr(response, "usage_metadata")
                        else 0
                    ),
                    "model": model_name,
                    "json_error": str(json_error),
                }

        except Exception as e:
            logger.error(f"Error processing single prompt with Gemini: {str(e)}")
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

        # Validate model name
        valid_models = get_models("google")

        if config.get("model") not in valid_models:
            logger.warning(f"Model {config.get('model')} may not be supported")

        return True

    def get_provider_info(self) -> Dict[str, Any]:

        return {
            "name": "Google Gemini",
            "description": "Google Gemini models for LQA processing",
            "supported_models": get_models("google"),
            "features": [
                "JSON response extraction",
                "Batch processing",
                "Rate limiting",
                "Retry logic",
                "Multimodal support",
            ],
        }
