"""
Tests covering Bedrock additions to apps.ai_providers.

Focus:
  * AIProviderChoices enum exposes BEDROCK.
  * PricingService._generate_lookup_keys strips us./eu. prefixes so LiteLLM's
    catalogue ("bedrock/anthropic.claude-...") matches our Bedrock model IDs.
  * seed_bedrock_provider management command is idempotent and leaves
    encrypted_api_key NULL.
"""

import os
import unittest
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.ai_providers.models import AIProvider, AIProviderChoices
from apps.ai_providers.services.pricing_service import PricingService


# ============================================================================ #
# AIProviderChoices enum                                                       #
# ============================================================================ #


class AIProviderChoicesTests(unittest.TestCase):
    def test_bedrock_choice_present(self):
        self.assertIn("bedrock", AIProviderChoices.values)

    def test_bedrock_choice_label(self):
        self.assertEqual(AIProviderChoices.BEDROCK.label, "AWS Bedrock")

    def test_original_providers_still_present(self):
        # Sanity-check that adding BEDROCK did not displace the others.
        for v in ("openai", "anthropic", "google"):
            self.assertIn(v, AIProviderChoices.values)


# ============================================================================ #
# PricingService lookup key generation                                         #
# ============================================================================ #


class PricingLookupKeyTests(unittest.TestCase):
    """
    LiteLLM's catalogue uses 'bedrock/anthropic.claude-...' WITHOUT a us./eu.
    cross-region inference profile prefix. Our model IDs carry that prefix.
    The lookup-key generator has to strip it to find the right entry.
    """

    def test_bedrock_claude_strips_us_prefix(self):
        keys = PricingService._generate_lookup_keys(
            "bedrock", "us.anthropic.claude-3-5-haiku-20241022-v1:0"
        )
        self.assertIn(
            "bedrock/anthropic.claude-3-5-haiku-20241022-v1:0", keys
        )

    def test_bedrock_nova_strips_us_prefix(self):
        keys = PricingService._generate_lookup_keys(
            "bedrock", "us.amazon.nova-lite-v1:0"
        )
        self.assertIn("bedrock/amazon.nova-lite-v1:0", keys)

    def test_bedrock_claude_strips_eu_prefix(self):
        keys = PricingService._generate_lookup_keys(
            "bedrock", "eu.anthropic.claude-sonnet-4-5-20250929-v1:0"
        )
        self.assertIn(
            "bedrock/anthropic.claude-sonnet-4-5-20250929-v1:0", keys
        )

    def test_bedrock_keys_include_unstripped_form(self):
        """We try the raw key too, in case LiteLLM adds prefixed entries later."""
        keys = PricingService._generate_lookup_keys(
            "bedrock", "us.amazon.nova-lite-v1:0"
        )
        self.assertIn("us.amazon.nova-lite-v1:0", keys)

    def test_non_bedrock_providers_unchanged(self):
        """Regression: adding Bedrock branch must not alter other providers."""
        anthropic_keys = PricingService._generate_lookup_keys(
            "anthropic", "claude-sonnet-4-6"
        )
        self.assertIn("claude-sonnet-4-6", anthropic_keys)
        self.assertIn("anthropic/claude-sonnet-4-6", anthropic_keys)

        gemini_keys = PricingService._generate_lookup_keys(
            "google", "gemini-2.5-flash"
        )
        self.assertIn("gemini/gemini-2.5-flash", gemini_keys)


# ============================================================================ #
# seed_bedrock_provider management command                                     #
# ============================================================================ #


class SeedBedrockProviderTests(TestCase):
    """
    The seed command is idempotent and stores the bearer token Fernet-
    encrypted, just like the other providers' API keys.
    """

    def setUp(self):
        # Wipe any pre-existing Bedrock row so the test is deterministic.
        AIProvider.objects.filter(provider=AIProviderChoices.BEDROCK).delete()

    @override_settings(AWS_BEARER_TOKEN_BEDROCK="")
    @patch.dict(os.environ, {"AWS_BEARER_TOKEN_BEDROCK": ""})
    def test_first_run_creates_row_without_token(self):
        """When neither CLI nor settings nor env provide a token → row exists
        with encrypted_api_key=NULL."""
        call_command("seed_bedrock_provider")
        row = AIProvider.objects.get(provider=AIProviderChoices.BEDROCK)
        self.assertIsNone(row.encrypted_api_key)

    def test_token_via_cli_arg_is_encrypted_and_stored(self):
        call_command("seed_bedrock_provider", bearer_token="my-bearer-token")
        row = AIProvider.objects.get(provider=AIProviderChoices.BEDROCK)
        # Ciphertext stored:
        self.assertIsNotNone(row.encrypted_api_key)
        self.assertNotEqual(row.encrypted_api_key, "my-bearer-token")
        # Round-trip decrypts correctly:
        self.assertEqual(row.api_key, "my-bearer-token")

    def test_running_with_token_updates_existing_row(self):
        call_command("seed_bedrock_provider")  # NULL token
        call_command("seed_bedrock_provider", bearer_token="new-token")
        row = AIProvider.objects.get(provider=AIProviderChoices.BEDROCK)
        self.assertEqual(row.api_key, "new-token")

    def test_running_without_token_does_not_overwrite_existing(self):
        call_command("seed_bedrock_provider", bearer_token="real-token")
        call_command("seed_bedrock_provider")  # no token supplied
        row = AIProvider.objects.get(provider=AIProviderChoices.BEDROCK)
        # Existing token preserved
        self.assertEqual(row.api_key, "real-token")

    def test_idempotent_row_id(self):
        """Re-running the seed never creates a duplicate row."""
        call_command("seed_bedrock_provider", bearer_token="t1")
        before = AIProvider.objects.get(provider=AIProviderChoices.BEDROCK).id
        call_command("seed_bedrock_provider", bearer_token="t2")
        after = AIProvider.objects.get(provider=AIProviderChoices.BEDROCK).id
        self.assertEqual(before, after)
        self.assertEqual(
            AIProvider.objects.filter(
                provider=AIProviderChoices.BEDROCK
            ).count(),
            1,
        )
