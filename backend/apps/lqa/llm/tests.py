"""
AWS Bedrock unit tests.

Covers:
  * Pure helpers in apps.lqa.utils.ai_utils  (detection, endpoint, payload,
    response extraction, auth-failure classification)
  * get_bedrock_LQA with aiohttp mocked     (happy path, missing config,
                                              per-segment error isolation)
  * BedrockProvider symmetry class           (init, validate_config,
                                              get_provider_info)
"""

import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from django.test import TestCase, override_settings

from apps.lqa.llm.bedrock_provider import BedrockProvider
from apps.lqa.utils.ai_utils import (
    _bedrock_build_payload,
    _bedrock_endpoint,
    _bedrock_extract_text,
    _bedrock_is_auth_failure,
    _is_bedrock_model_id,
    get_bedrock_LQA,
)


# ============================================================================ #
# Pure helpers — no Django, no async needed                                    #
# ============================================================================ #


class BedrockHelperTests(unittest.TestCase):
    """Stateless helpers — straight TestCase, fastest possible."""

    # ---- _is_bedrock_model_id --------------------------------------------- #

    def test_detects_us_anthropic_claude(self):
        self.assertTrue(
            _is_bedrock_model_id("us.anthropic.claude-3-5-haiku-20241022-v1:0")
        )

    def test_detects_us_amazon_nova(self):
        self.assertTrue(_is_bedrock_model_id("us.amazon.nova-lite-v1:0"))

    def test_detects_eu_anthropic_claude(self):
        self.assertTrue(
            _is_bedrock_model_id("eu.anthropic.claude-sonnet-4-5-20250929-v1:0")
        )

    def test_detects_eu_amazon_nova(self):
        self.assertTrue(_is_bedrock_model_id("eu.amazon.nova-pro-v1:0"))

    def test_case_insensitive(self):
        self.assertTrue(_is_bedrock_model_id("US.ANTHROPIC.CLAUDE-3-5-HAIKU"))

    def test_does_not_match_native_anthropic(self):
        # Critical regression: the "claude" substring must NOT route to bedrock
        # if the us./eu. prefix is absent.
        self.assertFalse(_is_bedrock_model_id("claude-sonnet-4-6"))
        self.assertFalse(_is_bedrock_model_id("claude-haiku-4-5-20251001"))

    def test_does_not_match_openai(self):
        self.assertFalse(_is_bedrock_model_id("gpt-5.4"))
        self.assertFalse(_is_bedrock_model_id("gpt-5.4-pro"))

    def test_does_not_match_gemini(self):
        self.assertFalse(_is_bedrock_model_id("gemini-3.1-flash-lite-preview"))

    def test_handles_empty_and_none(self):
        self.assertFalse(_is_bedrock_model_id(""))
        self.assertFalse(_is_bedrock_model_id(None))

    # ---- _bedrock_endpoint ------------------------------------------------- #

    def test_endpoint_us_east_1(self):
        url = _bedrock_endpoint(
            "us.anthropic.claude-3-5-haiku-20241022-v1:0", "us-east-1"
        )
        self.assertEqual(
            url,
            "https://bedrock-runtime.us-east-1.amazonaws.com"
            "/model/us.anthropic.claude-3-5-haiku-20241022-v1:0/converse",
        )

    def test_endpoint_eu_central_1(self):
        url = _bedrock_endpoint(
            "eu.anthropic.claude-sonnet-4-5-20250929-v1:0", "eu-central-1"
        )
        self.assertEqual(
            url,
            "https://bedrock-runtime.eu-central-1.amazonaws.com"
            "/model/eu.anthropic.claude-sonnet-4-5-20250929-v1:0/converse",
        )

    # ---- _bedrock_build_payload ------------------------------------------- #

    def test_payload_with_system_and_prompt(self):
        payload = _bedrock_build_payload(
            {"system": "You are an expert reviewer.", "prompt": "Review this."},
            0.7,
        )
        self.assertEqual(payload["messages"][0]["role"], "user")
        self.assertEqual(payload["messages"][0]["content"][0]["text"], "Review this.")
        self.assertEqual(payload["system"][0]["text"], "You are an expert reviewer.")
        self.assertEqual(payload["inferenceConfig"]["temperature"], 0.7)
        self.assertEqual(payload["inferenceConfig"]["maxTokens"], 8000)

    def test_payload_without_system(self):
        payload = _bedrock_build_payload({"prompt": "Hello"}, 0.5)
        self.assertNotIn("system", payload)
        self.assertEqual(payload["messages"][0]["content"][0]["text"], "Hello")

    def test_payload_accepts_user_key_as_alias_for_prompt(self):
        payload = _bedrock_build_payload({"user": "Question only"}, 0.7)
        self.assertEqual(payload["messages"][0]["content"][0]["text"], "Question only")

    def test_payload_strips_whitespace_only_system(self):
        payload = _bedrock_build_payload(
            {"system": "   ", "prompt": "ok"}, 0.5
        )
        self.assertNotIn("system", payload)

    # ---- _bedrock_extract_text -------------------------------------------- #

    def test_extract_text_standard(self):
        body = {
            "output": {
                "message": {"content": [{"text": '{"errors": []}'}]}
            }
        }
        self.assertEqual(_bedrock_extract_text(body), '{"errors": []}')

    def test_extract_text_joins_multiple_blocks(self):
        body = {
            "output": {
                "message": {
                    "content": [
                        {"text": "first"},
                        {"text": "second"},
                    ]
                }
            }
        }
        self.assertEqual(_bedrock_extract_text(body), "first\nsecond")

    def test_extract_text_missing_output_raises(self):
        with self.assertRaises(ValueError):
            _bedrock_extract_text({"foo": "bar"})

    def test_extract_text_empty_content_raises(self):
        with self.assertRaises(ValueError):
            _bedrock_extract_text(
                {"output": {"message": {"content": []}}}
            )

    def test_extract_text_skips_non_text_blocks(self):
        body = {
            "output": {
                "message": {
                    "content": [
                        {"toolUse": {"name": "search"}},  # non-text block
                        {"text": "the answer"},
                    ]
                }
            }
        }
        self.assertEqual(_bedrock_extract_text(body), "the answer")

    # ---- _bedrock_is_auth_failure ----------------------------------------- #

    def test_auth_failure_401(self):
        self.assertTrue(_bedrock_is_auth_failure(401, "Unauthorized"))

    def test_auth_failure_403(self):
        self.assertTrue(_bedrock_is_auth_failure(403, "Forbidden"))

    def test_auth_failure_access_denied_in_body(self):
        self.assertTrue(
            _bedrock_is_auth_failure(
                400, '{"__type":"AccessDeniedException","message":"..."}'
            )
        )

    def test_auth_failure_validation_exception_in_body(self):
        self.assertTrue(
            _bedrock_is_auth_failure(
                400,
                '{"__type":"ValidationException","message":"model not allowed"}',
            )
        )

    def test_auth_failure_resource_not_found(self):
        self.assertTrue(
            _bedrock_is_auth_failure(
                400, '{"__type":"ResourceNotFoundException","message":"..."}'
            )
        )

    def test_throttling_is_not_auth_failure(self):
        self.assertFalse(_bedrock_is_auth_failure(429, "Throttling"))

    def test_server_error_is_not_auth_failure(self):
        self.assertFalse(_bedrock_is_auth_failure(500, "Internal Server Error"))

    def test_auth_failure_handles_empty_body(self):
        self.assertFalse(_bedrock_is_auth_failure(200, ""))
        self.assertFalse(_bedrock_is_auth_failure(200, None))


# ============================================================================ #
# get_bedrock_LQA with aiohttp mocked                                          #
# ============================================================================ #


class _FakeAiohttpResponse:
    """Minimal aiohttp.ClientResponse stand-in for context-manager use."""

    def __init__(self, status: int, body_text: str):
        self.status = status
        self._body = body_text

    async def text(self):
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeAiohttpSession:
    """Async-context-manager mock returning a fake response from .post()."""

    def __init__(self, response: _FakeAiohttpResponse):
        self._response = response
        self.calls = []  # captured (url, headers, json) tuples for assertions

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return self._response


def _run(coro):
    """Helper to drive an async function from a sync test method."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@override_settings(
    BEDROCK_REGION="us-east-1",
    BEDROCK_MODEL_ID="us.anthropic.claude-3-5-haiku-20241022-v1:0",
    BEDROCK_DEFAULT_TIMEOUT=10,
)
class GetBedrockLQATests(TestCase):
    """Higher-level coverage for the async orchestrator."""

    # ---- Configuration guards -------------------------------------------- #

    def test_missing_bearer_returns_per_segment_errors(self):
        result = _run(
            get_bedrock_LQA(
                api_key="",  # forces the empty-token branch
                llm_model="us.anthropic.claude-3-5-haiku-20241022-v1:0",
                temp=0.7,
                prompt_parts_list=[
                    {"system": "s", "prompt": "p1"},
                    {"system": "s", "prompt": "p2"},
                ],
            )
        )
        self.assertEqual(len(result), 2)
        for r in result:
            self.assertIn("error", r)
            self.assertIn("bearer token", r["error"].lower())

    def test_missing_model_id_returns_per_segment_errors(self):
        with override_settings(BEDROCK_MODEL_ID=""):
            result = _run(
                get_bedrock_LQA(
                    api_key="dummy-bearer-token",
                    llm_model="",
                    temp=0.7,
                    prompt_parts_list=[{"system": "s", "prompt": "p"}],
                )
            )
            self.assertEqual(len(result), 1)
            self.assertIn("error", result[0])

    # ---- Mocked HTTP behaviour ------------------------------------------- #

    def test_happy_path_returns_parsed_json(self):
        """A clean Converse response → JSON extracted → returned to caller."""
        body = {
            "output": {
                "message": {
                    "content": [
                        {
                            "text": json.dumps(
                                {
                                    "errors": [],
                                    "edited_target": "Bonjour le monde",
                                }
                            )
                        }
                    ]
                }
            },
            "usage": {"inputTokens": 100, "outputTokens": 20},
        }
        fake_resp = _FakeAiohttpResponse(200, json.dumps(body))
        fake_session = _FakeAiohttpSession(fake_resp)

        with patch(
            "apps.lqa.utils.ai_utils.aiohttp.ClientSession",
            return_value=fake_session,
        ):
            result = _run(
                get_bedrock_LQA(
                    api_key="dummy-bearer-token",
                    llm_model="us.anthropic.claude-3-5-haiku-20241022-v1:0",
                    temp=0.7,
                    prompt_parts_list=[
                        {"system": "You are an expert.", "prompt": "Translate 'hello'."}
                    ],
                )
            )

        self.assertEqual(len(result), 1)
        self.assertNotIn("error", result[0])
        self.assertEqual(result[0]["edited_target"], "Bonjour le monde")
        self.assertEqual(result[0]["errors"], [])

        # And the request was structured correctly:
        self.assertEqual(len(fake_session.calls), 1)
        call = fake_session.calls[0]
        self.assertIn("/model/us.anthropic.claude-3-5-haiku-20241022-v1:0/converse", call["url"])
        self.assertEqual(call["headers"]["Authorization"], "Bearer dummy-bearer-token")
        self.assertEqual(call["json"]["inferenceConfig"]["temperature"], 0.7)

    def test_http_error_yields_per_segment_error_object(self):
        """A 400 ValidationException becomes {'error': '...'} for that segment."""
        fake_resp = _FakeAiohttpResponse(
            400,
            '{"__type":"ValidationException","message":"model not enabled"}',
        )
        fake_session = _FakeAiohttpSession(fake_resp)

        with patch(
            "apps.lqa.utils.ai_utils.aiohttp.ClientSession",
            return_value=fake_session,
        ):
            result = _run(
                get_bedrock_LQA(
                    api_key="dummy-bearer-token",
                    llm_model="us.anthropic.claude-3-5-haiku-20241022-v1:0",
                    temp=0.7,
                    prompt_parts_list=[
                        {"system": "s", "prompt": "p"}
                    ],
                )
            )

        self.assertEqual(len(result), 1)
        self.assertIn("error", result[0])

    def test_processes_multiple_prompts_in_parallel(self):
        """3 prompts → 3 results, all parsed."""
        body = {
            "output": {
                "message": {
                    "content": [{"text": json.dumps({"errors": [], "ok": True})}]
                }
            }
        }
        fake_resp = _FakeAiohttpResponse(200, json.dumps(body))
        fake_session = _FakeAiohttpSession(fake_resp)

        with patch(
            "apps.lqa.utils.ai_utils.aiohttp.ClientSession",
            return_value=fake_session,
        ):
            result = _run(
                get_bedrock_LQA(
                    api_key="dummy-bearer-token",
                    llm_model="us.anthropic.claude-3-5-haiku-20241022-v1:0",
                    temp=0.7,
                    prompt_parts_list=[
                        {"system": "s", "prompt": "p1"},
                        {"system": "s", "prompt": "p2"},
                        {"system": "s", "prompt": "p3"},
                    ],
                )
            )

        self.assertEqual(len(result), 3)
        for r in result:
            self.assertTrue(r.get("ok"))
        self.assertEqual(len(fake_session.calls), 3)


# ============================================================================ #
# BedrockProvider symmetry class                                               #
# ============================================================================ #


@override_settings(
    BEDROCK_REGION="us-east-1",
    BEDROCK_MODEL_ID="us.anthropic.claude-3-5-haiku-20241022-v1:0",
)
class BedrockProviderTests(TestCase):

    def test_init_requires_explicit_api_key(self):
        """No fallback to settings.AWS_BEARER_TOKEN_BEDROCK — caller must
        pass the bearer (typically resolved by get_api_key from the DB)."""
        p = BedrockProvider(api_key="caller-supplied-token")
        self.assertEqual(p.bearer_token, "caller-supplied-token")
        # Region + default_model still come from settings (config, not credential).
        self.assertEqual(p.region, "us-east-1")
        self.assertEqual(
            p.default_model_id,
            "us.anthropic.claude-3-5-haiku-20241022-v1:0",
        )

    def test_init_with_explicit_args_overrides_settings(self):
        p = BedrockProvider(
            api_key="explicit-token",
            region="eu-central-1",
            model_id="eu.amazon.nova-pro-v1:0",
        )
        self.assertEqual(p.bearer_token, "explicit-token")
        self.assertEqual(p.region, "eu-central-1")
        self.assertEqual(p.default_model_id, "eu.amazon.nova-pro-v1:0")

    def test_init_no_args_has_empty_token(self):
        """No bearer is supplied → token field is empty. validate_config
        will then reject calls that try to use it."""
        p = BedrockProvider()
        self.assertEqual(p.bearer_token, "")

    def test_validate_config_passes_when_token_present(self):
        p = BedrockProvider(api_key="some-token")
        self.assertTrue(p.validate_config({"model": "x"}))

    def test_validate_config_fails_when_no_token(self):
        p = BedrockProvider(api_key="")
        self.assertFalse(p.validate_config({"model": "x"}))

    def test_get_provider_info_includes_models_from_yaml(self):
        info = BedrockProvider().get_provider_info()
        self.assertEqual(info["name"], "AWS Bedrock")
        self.assertIn("supported_models", info)
        # ai_models.yml lists 3 Bedrock models
        self.assertTrue(len(info["supported_models"]) >= 1)
