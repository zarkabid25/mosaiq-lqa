"""
Provider-routing tests for apps.lqa.services.ai_processing_service.

This is the file that holds the substring-based routing logic for picking
which LLM runner / which API key to use given a model name. The Bedrock
detection MUST come first in both functions; otherwise model IDs like
"us.anthropic.claude-3-5-haiku-..." would be mis-routed to the native
Anthropic provider because they contain the substring "claude".

Covers:
  * _llm_runner — returns the correct LLM runner per model family.
  * get_api_key — Bedrock branch reads from env, raises on missing token,
                   does NOT consult the AIProvider table.
                   The pre-existing branches (openai/anthropic/gemini) keep
                   working through provider_cfg.
"""

import asyncio
import unittest

from django.test import TestCase, override_settings

from apps.lqa.services.ai_processing_service import (
    AIProcessingService,
    get_api_key,
)
from apps.lqa.utils.ai_utils import (
    get_bedrock_LQA,
    get_claude_LQA,
    get_gemini_LQA,
    get_gpt_LQA,
)


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ============================================================================ #
# _llm_runner — model-name → runner-function routing                           #
# ============================================================================ #


class LLMRunnerRoutingTests(unittest.TestCase):
    def test_bedrock_claude_routes_to_bedrock_runner(self):
        """The critical case — us.anthropic.* contains 'claude' but must
        still go to Bedrock, not the native Anthropic runner."""
        runner = AIProcessingService._llm_runner(
            "us.anthropic.claude-3-5-haiku-20241022-v1:0"
        )
        self.assertIs(runner, get_bedrock_LQA)

    def test_bedrock_nova_routes_to_bedrock_runner(self):
        runner = AIProcessingService._llm_runner("us.amazon.nova-lite-v1:0")
        self.assertIs(runner, get_bedrock_LQA)

    def test_bedrock_eu_routes_to_bedrock_runner(self):
        runner = AIProcessingService._llm_runner(
            "eu.anthropic.claude-sonnet-4-5-20250929-v1:0"
        )
        self.assertIs(runner, get_bedrock_LQA)

    def test_native_anthropic_still_routes_to_anthropic(self):
        # Regression: without the us./eu. prefix, we must still go to
        # the direct Anthropic API.
        runner = AIProcessingService._llm_runner("claude-sonnet-4-6")
        self.assertIs(runner, get_claude_LQA)

    def test_openai_routes_to_openai(self):
        runner = AIProcessingService._llm_runner("gpt-5.4")
        self.assertIs(runner, get_gpt_LQA)

    def test_gemini_routes_to_gemini(self):
        runner = AIProcessingService._llm_runner("gemini-2.5-flash")
        self.assertIs(runner, get_gemini_LQA)

    def test_unknown_model_raises(self):
        with self.assertRaises(Exception):
            AIProcessingService._llm_runner("totally-fake-model-name")


# ============================================================================ #
# get_api_key — Bedrock now uses the same provider_cfg → DB flow as others     #
# ============================================================================ #


class GetApiKeyBedrockTests(TestCase):
    """Bedrock follows the same key-resolution flow as the other providers:
    provider_cfg first, then AIProvider table, then RuntimeError."""

    def test_bedrock_via_provider_cfg(self):
        key = _run(
            get_api_key(
                "us.anthropic.claude-3-5-haiku-20241022-v1:0",
                provider_cfg={"bedrock": "cfg-supplied-bearer"},
            )
        )
        self.assertEqual(key, "cfg-supplied-bearer")

    def test_bedrock_raises_when_no_cfg_and_no_db_row(self):
        """No provider_cfg entry and no AIProvider(bedrock) row exists in
        the test DB → raises RuntimeError mentioning the provider."""
        with self.assertRaises(RuntimeError) as ctx:
            _run(
                get_api_key(
                    "us.anthropic.claude-3-5-haiku-20241022-v1:0",
                    provider_cfg={},
                )
            )
        self.assertIn("bedrock", str(ctx.exception).lower())

    def test_nova_routes_to_bedrock_provider_name(self):
        """Nova model IDs also resolve to provider_name='bedrock' (same
        provider_cfg key)."""
        key = _run(
            get_api_key(
                "us.amazon.nova-lite-v1:0",
                provider_cfg={"bedrock": "nova-bearer-key"},
            )
        )
        self.assertEqual(key, "nova-bearer-key")


class GetApiKeyOtherProvidersRegressionTests(TestCase):
    """
    The Bedrock branch MUST come first in the provider-name detection
    chain because Bedrock IDs contain 'claude'. Verify the other branches
    still work via provider_cfg (avoids needing AIProvider rows in the
    test DB).
    """

    def test_anthropic_via_provider_cfg(self):
        key = _run(
            get_api_key(
                "claude-sonnet-4-6",
                provider_cfg={"anthropic": "cfg-anthropic-key"},
            )
        )
        self.assertEqual(key, "cfg-anthropic-key")

    def test_openai_via_provider_cfg(self):
        key = _run(
            get_api_key("gpt-5.4", provider_cfg={"openai": "cfg-openai-key"})
        )
        self.assertEqual(key, "cfg-openai-key")

    def test_gemini_via_provider_cfg(self):
        key = _run(
            get_api_key(
                "gemini-2.5-flash", provider_cfg={"google": "cfg-google-key"}
            )
        )
        self.assertEqual(key, "cfg-google-key")
