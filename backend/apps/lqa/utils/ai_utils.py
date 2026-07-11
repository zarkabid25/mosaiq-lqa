# AI Utils package

"""
AI Utilities
Contains functions copied from MosAIQ-LQA to avoid import issues
"""

import asyncio
import json
import re
from typing import Any, Dict, List
import time

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from openai import AsyncOpenAI, OpenAI
from openai._exceptions import (
    RateLimitError,
    APIConnectionError,
    APIStatusError,
)

from anthropic import AsyncAnthropic
from anthropic._exceptions import (
    RateLimitError as AnthropicRateLimitError,
    APIConnectionError as AnthropicAPIConnectionError,
    APIStatusError as AnthropicAPIStatusError,
)

import logging

import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold

logger = logging.getLogger(__name__)

from apps.common.ai_model_config import get_aliases, get_default_model

# Alias mapping sourced from ai_models.yml — edit that file, not here
CLAUDE_MODEL_MAPPING = get_aliases("anthropic")


def normalize_claude_model(model_name: str) -> str:
    """Normalize a Claude model name to a valid Anthropic API model ID."""
    if not model_name:
        return get_default_model("anthropic")
    key = model_name.lower().strip()
    if key in CLAUDE_MODEL_MAPPING:
        resolved = CLAUDE_MODEL_MAPPING[key]
        logger.info(f"Normalized Claude model '{model_name}' -> '{resolved}'")
        return resolved
    return model_name


def extract_json(response_text: str) -> Dict[str, Any]:
    """
    More robust JSON extraction handling common AI response issues
    """
    # Find JSON block
    json_match = re.search(r"\{.*\}", response_text, re.DOTALL)
    if not json_match:
        raise ValueError("No JSON found in response")

    json_str = json_match.group(0)

    # Fix common JSON issues
    # 1. Fix escaped apostrophes in words (don't -> don\'t -> don't)
    json_str = re.sub(r"(\w)\\'(\w)", r"\1'\2", json_str)

    # 2. Fix invalid escape sequences (but preserve valid ones)
    json_str = re.sub(r"\\([^\"\\nrtbfux/])", r"\1", json_str)

    # 3. Fix double-escaped quotes
    json_str = re.sub(r'\\\\"', r"\"", json_str)

    # 4. Fix unescaped newlines in string values
    json_str = fix_newlines_in_strings(json_str)

    # Try parsing
    try:
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        # Last resort: try to extract fields manually
        try:
            return fallback_extraction(json_str)
        except Exception as fallback_error:
            # Show both errors for better debugging
            raise ValueError(
                f"JSON parsing failed: {e}. Fallback extraction also failed: {fallback_error}"
            )


def fix_newlines_in_strings(json_str: str) -> str:
    """
    Fix unescaped newlines within JSON string values
    """
    # State machine approach to handle newlines inside strings
    result = []
    in_string = False
    escaped = False
    i = 0

    while i < len(json_str):
        char = json_str[i]

        if char == "\\" and not escaped:
            escaped = True
            result.append(char)
        elif char == '"' and not escaped:
            in_string = not in_string
            result.append(char)
        elif char == "\n" and in_string and not escaped:
            # Replace unescaped newline in string with \n
            result.append("\\n")
        else:
            if escaped:
                escaped = False
            result.append(char)

        i += 1

    return "".join(result)


def fallback_extraction(json_str: str) -> Dict[str, Any]:
    """Manual extraction when JSON parsing fails"""
    result = {"errors": []}

    # Check if errors array is empty
    errors_match = re.search(r'"errors"\s*:\s*\[\s*\]', json_str)
    if errors_match:
        # Empty errors array
        result["errors"] = []
    else:
        # Extract error objects
        error_pattern = (
            r'\{[^}]*"category"\s*:\s*"([^"]*)"[^}]*"severity"\s*:\s*"([^"]*)"[^}]*\}'
        )
        for match in re.finditer(error_pattern, json_str):
            result["errors"].append(
                {"category": match.group(1), "severity": match.group(2)}
            )

    # Extract corrections if present
    if '"corrections"' in json_str:
        corrections = {}

        # Extract edited_target (handle multiline)
        target_match = re.search(
            r'"edited_target"\s*:\s*"((?:[^"\\]|\\.)*)"', json_str, re.DOTALL
        )
        if target_match:
            value = target_match.group(1)
            # Unescape quotes and newlines
            value = value.replace('\\"', '"').replace("\\n", "\n")
            corrections["edited_target"] = value

        # Extract rationale (handle multiline)
        rationale_match = re.search(
            r'"rationale"\s*:\s*"((?:[^"\\]|\\.)*)"', json_str, re.DOTALL
        )
        if rationale_match:
            value = rationale_match.group(1)
            # Unescape quotes and newlines
            value = value.replace('\\"', '"').replace("\\n", "\n")
            corrections["rationale"] = value

        if corrections:
            result["corrections"] = corrections

    return result


# ─────────────────────  GPT IMPLEMENTATION (async)  ─────────────────────
@retry(
    retry=retry_if_exception_type(
        (RateLimitError, APIConnectionError, APIStatusError, asyncio.TimeoutError)
    ),
    wait=wait_random_exponential(min=5, max=60),
    stop=stop_after_attempt(5),
    reraise=True,
)
async def _call_gpt_once(
    client: AsyncOpenAI,
    llm_model: str,
    temp: float,
    parts: Dict[str, str],
) -> Dict[str, Any]:
    """
    One chat completion request; Tenacity handles the retry logic.
    """
    # Check which models support reasoning parameter
    reasoning_models = ["o1-", "o3-"]
    supports_reasoning = any(model in llm_model.lower() for model in reasoning_models)

    # Check which models don't support custom temperature (only support default)
    no_custom_temp_models = ["gpt-5", "o1-", "o3-"]
    supports_custom_temp = not any(
        model in llm_model.lower() for model in no_custom_temp_models
    )

    # Base kwargs
    kwargs = dict(
        model=llm_model,
        messages=[
            {"role": "system", "content": parts["system"]},
            {"role": "user", "content": parts["prompt"]},
        ],
    )

    # Add temperature only for models that support custom temperature
    if supports_custom_temp:
        kwargs["temperature"] = temp

    # Add reasoning parameter only for supported models
    if supports_reasoning:
        kwargs["reasoning"] = {
            "effort": "high",
        }

    completion = await client.chat.completions.create(**kwargs)
    raw_text = completion.choices[0].message.content
    return extract_json(raw_text)  # may raise json.JSONDecodeError


async def get_gpt_LQA(
    api_key: str,
    llm_model: str,
    temp: float,
    prompt_parts_list: List[Dict[str, str]],
    base_url: str = "https://api.openai.com/v1",
) -> List[Dict[str, Any]]:
    """
    Returns list aligned with *prompt_parts_list*:
      • parsed dict on success
      • {"error": "..."} on final failure / JSON parse error
    """
    client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=90.0, max_retries=0)

    try:
        async def _safe_call(parts):
            try:
                return await _call_gpt_once(client, llm_model, temp, parts)
            except Exception as exc:
                return {"error": str(exc)}

        tasks = [_safe_call(p) for p in prompt_parts_list]
        return await asyncio.gather(*tasks, return_exceptions=False)
    finally:
        # Ensure client is closed before event loop ends
        await client.close()


# ─────────────────────  GPT IMPLEMENTATION (sync)  ─────────────────────
@retry(
    retry=retry_if_exception_type((RateLimitError, APIConnectionError, APIStatusError)),
    wait=wait_random_exponential(min=2, max=10),
    stop=stop_after_attempt(3),
    reraise=True,
)
def _call_gpt_once_sync(
    client: OpenAI,
    llm_model: str,
    temp: float,
    parts: Dict[str, str],
) -> Dict[str, Any]:
    """
    One chat completion request (synchronous); handles model-specific parameters.
    """
    # Check which models support reasoning parameter
    reasoning_models = ["o1-", "o3-"]
    supports_reasoning = any(model in llm_model.lower() for model in reasoning_models)

    # Check which models don't support custom temperature (only support default)
    no_custom_temp_models = ["gpt-5", "o1-", "o3-"]
    supports_custom_temp = not any(
        model in llm_model.lower() for model in no_custom_temp_models
    )

    # Base kwargs
    kwargs = dict(
        model=llm_model,
        messages=[
            {"role": "system", "content": parts["system"]},
            {"role": "user", "content": parts["prompt"]},
        ],
    )

    # Add temperature only for models that support custom temperature
    if supports_custom_temp:
        kwargs["temperature"] = temp

    # Add reasoning parameter only for supported models
    if supports_reasoning:
        kwargs["reasoning"] = {
            "effort": "high",
        }

    completion = client.chat.completions.create(**kwargs)
    raw_text = completion.choices[0].message.content
    return extract_json(raw_text)


def get_gpt_LQA_sync(
    api_key: str,
    llm_model: str,
    temp: float,
    prompt_parts_list: List[Dict[str, str]],
    base_url: str = "https://api.openai.com/v1",
) -> List[Dict[str, Any]]:
    client = OpenAI(api_key=api_key, base_url=base_url, max_retries=0)

    responses: List[Dict[str, Any]] = []
    for parts in prompt_parts_list:
        try:
            responses.append(_call_gpt_once_sync(client, llm_model, temp, parts))
        except Exception as exc:
            responses.append({"error": str(exc)})
    return responses


# ─────────────────────  CLAUDE IMPLEMENTATION  ─────────────────────
@retry(
    retry=retry_if_exception_type(
        (
            AnthropicRateLimitError,
            AnthropicAPIConnectionError,
            AnthropicAPIStatusError,
            asyncio.TimeoutError,
        )
    ),
    wait=wait_random_exponential(min=5, max=60),
    stop=stop_after_attempt(5),
    reraise=True,
)
async def _call_claude_once(
    client: AsyncAnthropic,
    llm_model: str,
    temp: float,
    parts: Dict[str, str],
) -> Dict[str, Any]:
    """
    One Claude completion request; Tenacity handles the retry logic.
    """
    completion = await client.messages.create(
        model=llm_model,
        temperature=temp,
        max_tokens=8000,
        messages=[
            {"role": "user", "content": f"{parts['system']}\n\n{parts['prompt']}"}
        ],
    )
    raw_text = completion.content[0].text
    return extract_json(raw_text)


async def get_claude_LQA(
    api_key: str,
    llm_model: str,
    temp: float,
    prompt_parts_list: List[Dict[str, str]],
    base_url: str = "https://api.anthropic.com",
) -> List[Dict[str, Any]]:
    """
    Returns list aligned with *prompt_parts_list*:
      • parsed dict on success
      • {"error": "..."} on final failure / JSON parse error
    """
    resolved_model = normalize_claude_model(llm_model)
    client = AsyncAnthropic(api_key=api_key, base_url=base_url, timeout=90.0, max_retries=0)

    try:
        async def _safe_call(parts):
            try:
                return await _call_claude_once(client, resolved_model, temp, parts)
            except Exception as exc:
                return {"error": str(exc)}

        tasks = [_safe_call(p) for p in prompt_parts_list]
        return await asyncio.gather(*tasks, return_exceptions=False)
    finally:
        # Ensure client is closed before event loop ends
        await client.close()


# ─────────────────────  GEMINI IMPLEMENTATION  ─────────────────────
@retry(
    retry=retry_if_exception_type((Exception,)),
    wait=wait_random_exponential(min=2, max=30),
    stop=stop_after_attempt(3),
    reraise=True,
)
async def _call_gemini_once(
    api_key: str,
    llm_model: str,
    temp: float,
    parts: Dict[str, str],
) -> Dict[str, Any]:
    """
    One Gemini completion request with retry logic for overload errors.
    """
    try:
        # Configure Gemini (API key should be configured once)
        genai.configure(api_key=api_key)

        # Create model
        model = genai.GenerativeModel(
            model_name=llm_model,
            generation_config=genai.types.GenerationConfig(
                temperature=temp,
                max_output_tokens=8000,
            ),
            safety_settings={
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
            },
        )

        # Create prompt
        prompt_text = f"{parts['system']}\n\n{parts['prompt']}"

        # Generate response
        response = await model.generate_content_async(prompt_text)
        raw_text = response.text
        result = extract_json(raw_text)

        return result

    except Exception as exc:
        # Check if it's an overload error (503)
        if "overloaded" in str(exc).lower() or "503" in str(exc):
            # This will trigger retry with exponential backoff
            raise Exception(f"Gemini API overloaded: {str(exc)}")
        return {"error": str(exc)}


async def get_gemini_LQA(
    api_key: str,
    llm_model: str,
    temp: float,
    prompt_parts_list: List[Dict[str, str]],
) -> List[Dict[str, Any]]:
    """
    Returns list aligned with *prompt_parts_list*:
      • parsed dict on success
      • {"error": "..."} on final failure / JSON parse error
    """
    genai.configure(api_key=api_key)

    # Create tasks for each prompt part
    tasks = [
        _call_gemini_once(api_key, llm_model, temp, parts)
        for parts in prompt_parts_list
    ]

    # Execute all tasks concurrently
    results = await asyncio.gather(*tasks, return_exceptions=False)

    return results


# ─────────────────────  AWS BEDROCK IMPLEMENTATION  ─────────────────────
#
# Bedrock is intentionally wired differently from the other three providers:
#   * Auth = single bearer token (no AWS access/secret keys, no SigV4).
#   * Transport = direct HTTPS POST via aiohttp (no boto3 — version we ship
#     does not yet support the AWS_BEARER_TOKEN_BEDROCK flow, and we don't
#     need any of boto3's signing logic anyway).
#   * Region is part of the endpoint URL, not a credential.
#   * Request shape = Bedrock Converse API, a unified format that works for
#     both Anthropic Claude and Amazon Nova on the same code path.
#
# The bearer token comes from the `api_key` argument passed in by
# AIProcessingService — that resolver reads it from settings.AWS_BEARER_TOKEN_BEDROCK
# (env var, NOT the AIProvider table).
import aiohttp  # noqa: E402  — placed here to keep the Bedrock block self-contained

from django.conf import settings as _bedrock_settings  # noqa: E402


def _is_bedrock_model_id(model_id: str) -> bool:
    """Cross-region inference profile IDs start with us./eu. — that's our Bedrock marker."""
    if not model_id:
        return False
    n = model_id.lower().strip()
    return n.startswith("us.") or n.startswith("eu.")


def _bedrock_endpoint(model_id: str, region: str) -> str:
    return (
        f"https://bedrock-runtime.{region}.amazonaws.com"
        f"/model/{model_id}/converse"
    )


def _bedrock_build_payload(parts: Dict[str, str], temp: float) -> Dict[str, Any]:
    """
    Build a Bedrock Converse API request body. Works for both Claude-on-Bedrock
    and Nova — Converse normalises the differences between model families.
    """
    system_text = (parts.get("system") or "").strip()
    user_text = (parts.get("prompt") or parts.get("user") or "").strip()

    payload: Dict[str, Any] = {
        "messages": [
            {
                "role": "user",
                "content": [{"text": user_text}],
            }
        ],
        "inferenceConfig": {
            "maxTokens": 8000,
            "temperature": float(temp),
        },
    }
    if system_text:
        payload["system"] = [{"text": system_text}]
    return payload


def _bedrock_extract_text(body: Dict[str, Any]) -> str:
    """
    Pull the assistant's text from a Bedrock Converse response.
    Schema: { "output": { "message": { "content": [{"text": "..."}] } }, ... }
    """
    try:
        content_blocks = body["output"]["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Unexpected Bedrock Converse response shape: {exc}")

    parts: List[str] = []
    for block in content_blocks:
        if isinstance(block, dict) and "text" in block:
            parts.append(block["text"])
    if not parts:
        raise ValueError("Bedrock response had no text content blocks")
    return "\n".join(parts)


def _bedrock_is_auth_failure(status: int, body_text: str) -> bool:
    """Decide whether a Bedrock error should halt the whole pipeline."""
    if status in (401, 403):
        return True
    lowered = (body_text or "").lower()
    return any(
        marker in lowered
        for marker in (
            "accessdeniedexception",
            "unrecognizedclientexception",
            "invalidsignatureexception",
            "validationexception",  # often used for unknown / disallowed model IDs
            "resourcenotfoundexception",  # model profile not enabled in this region
        )
    )


@retry(
    retry=retry_if_exception_type((Exception,)),
    wait=wait_random_exponential(min=2, max=30),
    stop=stop_after_attempt(3),
    reraise=True,
)
async def _call_bedrock_once(
    session: "aiohttp.ClientSession",
    bearer_token: str,
    region: str,
    model_id: str,
    temp: float,
    parts: Dict[str, str],
) -> Dict[str, Any]:
    """
    One Bedrock Converse call with retry-on-throttling logic.

    Returns the parsed JSON dict on success; raises on auth-style failures so
    the pipeline can halt the way it does for the other providers. Other
    failures bubble up as {"error": "..."} via the outer _safe_call wrapper.
    """
    url = _bedrock_endpoint(model_id, region)
    headers = {
        "Authorization": f"Bearer {bearer_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = _bedrock_build_payload(parts, temp)

    timeout = aiohttp.ClientTimeout(total=getattr(_bedrock_settings, "BEDROCK_DEFAULT_TIMEOUT", 120))

    try:
        async with session.post(url, headers=headers, json=payload, timeout=timeout) as resp:
            text = await resp.text()
            if resp.status == 429:
                # Throttling — let Tenacity retry.
                raise Exception(f"Bedrock throttled (HTTP 429): {text[:200]}")
            if resp.status >= 500:
                # Transient server error — retry.
                raise Exception(f"Bedrock server error HTTP {resp.status}: {text[:200]}")
            if not (200 <= resp.status < 300):
                # Some other 4xx. Distinguish auth-style from per-segment errors.
                if _bedrock_is_auth_failure(resp.status, text):
                    raise Exception(
                        f"Bedrock auth/access failure HTTP {resp.status}: {text[:200]}"
                    )
                raise Exception(f"Bedrock HTTP {resp.status}: {text[:200]}")

            try:
                body = json.loads(text)
            except json.JSONDecodeError as exc:
                raise Exception(f"Bedrock returned non-JSON body: {exc}")

            raw_text = _bedrock_extract_text(body)
            return extract_json(raw_text)
    except aiohttp.ClientError as exc:
        raise Exception(f"Bedrock client error: {exc}")


async def get_bedrock_LQA(
    api_key: str,
    llm_model: str,
    temp: float,
    prompt_parts_list: List[Dict[str, str]],
    base_url: str = "",  # unused; kept for signature parity with the other LQA fns
) -> List[Dict[str, Any]]:
    """
    AWS Bedrock LQA runner — handles both Claude and Nova model families
    via the unified Converse API.

    Args:
        api_key: the bearer token. Resolved by the upstream get_api_key()
                 flow exactly like the other providers (DB → provider_cfg →
                 raise). The function does NOT fall back to env on its own.
        llm_model: the Bedrock cross-region inference profile ID
                   (e.g. "us.anthropic.claude-3-5-haiku-20241022-v1:0").
        temp: temperature.
        prompt_parts_list: per-segment prompt parts (`system`, `prompt`).

    Returns: list aligned with *prompt_parts_list* — parsed dict per item, or
    {"error": "..."} on per-segment failure. Pipeline-halting auth errors are
    raised, matching the get_claude_LQA convention.

    Region is a configuration setting (settings.BEDROCK_REGION) — it is NOT a
    credential and stays in env, matching the GEMINI_API_URL pattern.
    """
    if not api_key:
        return [{"error": "Bedrock bearer token is empty"}] * len(prompt_parts_list)

    region = getattr(_bedrock_settings, "BEDROCK_REGION", "us-east-1") or "us-east-1"
    model_id = llm_model or getattr(_bedrock_settings, "BEDROCK_MODEL_ID", "")
    if not model_id:
        return [{"error": "Bedrock model ID is empty"}] * len(prompt_parts_list)

    # Single session shared across this batch — keeps connections warm.
    connector = aiohttp.TCPConnector(limit=20)
    timeout = aiohttp.ClientTimeout(total=getattr(_bedrock_settings, "BEDROCK_DEFAULT_TIMEOUT", 120))

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:

        async def _safe_call(parts: Dict[str, str]) -> Dict[str, Any]:
            try:
                return await _call_bedrock_once(
                    session, api_key, region, model_id, temp, parts
                )
            except Exception as exc:
                return {"error": str(exc)}

        tasks = [_safe_call(p) for p in prompt_parts_list]
        return await asyncio.gather(*tasks, return_exceptions=False)
