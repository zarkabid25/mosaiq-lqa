"""Unit tests for `apps.common.identifiers` helpers.

Only the pure functions are covered here. The save()-override integration
(uuid/slug auto-population on model save) is best exercised by running
the project's Django test runner against a Postgres test DB.
"""

import re

from django.test import SimpleTestCase

from apps.common.identifiers import (
    BASE62_ALPHABET,
    UUID_LENGTH,
    SLUG_BASE_MAX_LENGTH,
    SLUG_MAX_LENGTH,
    _base_slug,
    generate_unique_slug,
    generate_uuid,
)


class GenerateUuidTests(SimpleTestCase):
    def test_length_is_eight(self):
        self.assertEqual(len(generate_uuid()), UUID_LENGTH)

    def test_alphabet_is_base62(self):
        token = generate_uuid()
        self.assertTrue(set(token).issubset(set(BASE62_ALPHABET)))

    def test_subsequent_calls_differ(self):
        sample = {generate_uuid() for _ in range(200)}
        self.assertGreater(len(sample), 195)  # collisions in 200 draws are essentially impossible


class BaseSlugTests(SimpleTestCase):
    def test_lowercases_and_hyphenates(self):
        self.assertEqual(_base_slug("Acme Corp"), "acme-corp")

    def test_empty_input_returns_fallback(self):
        self.assertEqual(_base_slug(""), "item")
        self.assertEqual(_base_slug(None), "item")

    def test_truncates_to_make_room_for_suffix(self):
        long_name = "a" * 500
        result = _base_slug(long_name)
        self.assertLessEqual(len(result), SLUG_BASE_MAX_LENGTH)
        self.assertLessEqual(SLUG_BASE_MAX_LENGTH + 1 + UUID_LENGTH, SLUG_MAX_LENGTH)

    def test_strips_disallowed_characters(self):
        result = _base_slug("My Project / v2.0!")
        self.assertTrue(re.match(r"^[a-z0-9-]+$", result))


class GenerateUniqueSlugTests(SimpleTestCase):
    def test_format_is_base_dash_uuid(self):
        self.assertEqual(generate_unique_slug("My Project", "AbCdEfGh"), "my-project-AbCdEfGh")

    def test_empty_source_uses_fallback(self):
        self.assertEqual(generate_unique_slug("", "AbCdEfGh"), "item-AbCdEfGh")

    def test_long_source_stays_within_max(self):
        result = generate_unique_slug("a" * 500, "AbCdEfGh")
        self.assertLessEqual(len(result), SLUG_MAX_LENGTH)
        self.assertTrue(result.endswith("-AbCdEfGh"))

    def test_two_calls_with_same_source_different_uuid_yield_different_slugs(self):
        a = generate_unique_slug("Same Name", "AAAAAAAA")
        b = generate_unique_slug("Same Name", "BBBBBBBB")
        self.assertNotEqual(a, b)
        self.assertTrue(a.endswith("-AAAAAAAA"))
        self.assertTrue(b.endswith("-BBBBBBBB"))
