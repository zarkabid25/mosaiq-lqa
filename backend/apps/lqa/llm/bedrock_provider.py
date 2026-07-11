"""
AWS Bedrock provider — Claude (Anthropic) and Nova (Amazon) via the unified
Converse API.

Wired differently from the other providers on purpose:

  * Auth = bearer token only (settings.AWS_BEARER_TOKEN_BEDROCK). No AWS access /
    secret keys, no SigV4 — Bedrock's long-term API key is a standalone credential.
  * Region lives in the endpoint URL (settings.BEDROCK_REGION), not in the
    credential.
  * Transport is direct HTTPS via aiohttp — we deliberately don't use boto3,
    since (a) we'd need a much newer version for AWS_BEARER_TOKEN_BEDROCK and
    (b) SigV4 isn't applicable with a bearer credential.

Most live execution still flows through `apps.lqa.utils.ai_utils.get_bedrock_LQA`
(the same shape as get_claude_LQA / get_gpt_LQA / get_gemini_LQA). This provider
class exists for parity with OpenAIProvider / AnthropicProvider / GeminiProvider
in code that introspects via the LLMProviderFactory.
"""

import json
import logging
from typing import Any, Dict, List

import aiohttp
from django.conf import settings
from tenacity import retry, stop_after_attempt, wait_exponential

from .base_provider import BaseLLMProvider
from apps.common.ai_model_config import get_aliases, get_default_model, get_models

logger = logging.getLogger(__name__)


class BedrockProvider(BaseLLMProvider):
    """AWS Bedrock Converse provider (Claude + Nova)."""

    def __init__(self, api_key: str = "", region: str = "", model_id: str = ""):
        """
        Args:
            api_key: bearer token. Caller must supply it — typically resolved
                     via the same get_api_key() flow as the other providers,
                     which decrypts AIProvider.encrypted_api_key.
            region:  AWS region. Defaults to settings.BEDROCK_REGION (config,
                     not credential — analogous to GEMINI_API_URL).
            model_id: default model ID. Defaults to settings.BEDROCK_MODEL_ID.
        """
        self.bearer_token = api_key or ""
        self.region = (
            region or getattr(settings, "BEDROCK_REGION", "us-east-1") or "us-east-1"
        )
        self.default_model_id = (
            model_id
            or getattr(settings, "BEDROCK_MODEL_ID", "")
            or get_default_model("bedrock")
        )
        if not self.bearer_token:
            logger.warning(
                "BedrockProvider initialised without a bearer token. "
                "Calls will fail until one is supplied via AIProvider DB row."
            )

    # ------------------------------------------------------------------ #
    # BaseLLMProvider interface                                          #
    # ------------------------------------------------------------------ #

    async def process_batch(
        self, prompts: List[Dict[str, str]], config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Process prompts in chunks. Bedrock-Claude / Bedrock-Nova share the
        same Converse format, so we don't need two code paths.
        """
        results: List[Dict[str, Any]] = []
        batch_size = config.get("batch_size", 5)

        import asyncio

        for i in range(0, len(prompts), batch_size):
            batch = prompts[i : i + batch_size]
            batch_results = await self._process_batch_chunk(batch, config)
            results.extend(batch_results)
            if i + batch_size < len(prompts):
                # Same inter-batch breathing room as Anthropic.
                await asyncio.sleep(2)

        return results

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
    )
    async def _process_batch_chunk(
        self, prompts: List[Dict[str, str]], config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        import asyncio

        tasks = [self._process_single_prompt(p, config) for p in prompts]
        return await asyncio.gather(*tasks, return_exceptions=False)

    async def _process_single_prompt(
        self, prompt: Dict[str, str], config: Dict[str, Any]
    ) -> Dict[str, Any]:
        model_id = config.get("model") or self.default_model_id
        url = (
            f"https://bedrock-runtime.{self.region}.amazonaws.com"
            f"/model/{model_id}/converse"
        )
        payload = self._build_payload(prompt, config)
        headers = {
            "Authorization": f"Bearer {self.bearer_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        timeout = aiohttp.ClientTimeout(
            total=getattr(settings, "BEDROCK_DEFAULT_TIMEOUT", 120)
        )

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, headers=headers, json=payload) as resp:
                    raw = await resp.text()
                    if not (200 <= resp.status < 300):
                        return {
                            "success": False,
                            "error": f"Bedrock HTTP {resp.status}: {raw[:200]}",
                            "response": None,
                        }
                    body = json.loads(raw)
                    response_text = self._extract_response_text(body)
                    try:
                        json_response = self.extract_json_response(response_text)
                        usage = body.get("usage") or {}
                        tokens = int(usage.get("inputTokens", 0)) + int(
                            usage.get("outputTokens", 0)
                        )
                        return {
                            "success": True,
                            "response": json_response,
                            "raw_response": response_text,
                            "tokens_used": tokens,
                            "model": model_id,
                        }
                    except Exception as json_err:
                        logger.warning(
                            f"Bedrock JSON extraction failed: {json_err}"
                        )
                        return {
                            "success": True,
                            "response": {"raw_text": response_text},
                            "raw_response": response_text,
                            "model": model_id,
                            "json_error": str(json_err),
                        }
        except aiohttp.ClientError as exc:
            return {
                "success": False,
                "error": f"Bedrock client error: {exc}",
                "response": None,
            }

    # ------------------------------------------------------------------ #
    # Helpers                                                            #
    # ------------------------------------------------------------------ #

    def _build_payload(
        self, prompt: Dict[str, str], config: Dict[str, Any]
    ) -> Dict[str, Any]:
        system_text = (prompt.get("system") or "").strip()
        user_text = (
            prompt.get("user") or prompt.get("prompt") or ""
        ).strip()

        payload: Dict[str, Any] = {
            "messages": [
                {"role": "user", "content": [{"text": user_text}]}
            ],
            "inferenceConfig": {
                "maxTokens": config.get("max_tokens", 8000),
                "temperature": float(config.get("temperature", 0.7)),
            },
        }
        if system_text:
            payload["system"] = [{"text": system_text}]
        return payload

    @staticmethod
    def _extract_response_text(body: Dict[str, Any]) -> str:
        content_blocks = (
            body.get("output", {}).get("message", {}).get("content", [])
        )
        return "\n".join(
            block.get("text", "")
            for block in content_blocks
            if isinstance(block, dict) and "text" in block
        )

    def extract_json_response(self, response_text: str) -> Dict[str, Any]:
        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            return self.extract_json_from_text(response_text)

    def validate_config(self, config: Dict[str, Any]) -> bool:
        # Bearer token is mandatory; model is optional (we have a default).
        if not (self.bearer_token or config.get("api_key")):
            logger.error("BedrockProvider missing bearer token")
            return False
        return True

    def get_provider_info(self) -> Dict[str, Any]:
        try:
            models = get_models("bedrock")
            aliases = get_aliases("bedrock")
        except Exception:
            models, aliases = [], {}
        return {
            "name": "AWS Bedrock",
            "description": "Anthropic Claude and Amazon Nova via AWS Bedrock Converse API",
            "supported_models": models,
            "model_aliases": aliases,
            "features": [
                "Bearer-token auth (no SigV4)",
                "Claude + Nova via unified Converse API",
                "JSON response extraction",
                "Batch processing",
                "Retry logic",
            ],
        }
