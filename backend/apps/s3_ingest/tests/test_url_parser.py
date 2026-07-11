"""Unit tests for ``apps.s3_ingest.services.url_parser``."""

from django.test import SimpleTestCase

from apps.s3_ingest.exceptions import InvalidBucketUrl
from apps.s3_ingest.services.url_parser import parse_bucket_url


class S3ProtocolUrlTests(SimpleTestCase):
    def test_bucket_only(self):
        self.assertEqual(
            parse_bucket_url("s3://my-bucket"),
            ("my-bucket", "", None),
        )

    def test_bucket_with_trailing_slash(self):
        self.assertEqual(
            parse_bucket_url("s3://my-bucket/"),
            ("my-bucket", "", None),
        )

    def test_bucket_with_prefix(self):
        self.assertEqual(
            parse_bucket_url("s3://my-bucket/q4-2026/source-files/"),
            ("my-bucket", "q4-2026/source-files/", None),
        )

    def test_bucket_with_prefix_no_trailing_slash(self):
        self.assertEqual(
            parse_bucket_url("s3://my-bucket/q4-2026/source-files"),
            ("my-bucket", "q4-2026/source-files", None),
        )

    def test_leading_and_trailing_whitespace(self):
        self.assertEqual(
            parse_bucket_url("   s3://my-bucket/p/   "),
            ("my-bucket", "p/", None),
        )


class VirtualHostedHttpsUrlTests(SimpleTestCase):
    def test_with_region(self):
        self.assertEqual(
            parse_bucket_url(
                "https://my-bucket.s3.us-east-1.amazonaws.com/q4-2026/"
            ),
            ("my-bucket", "q4-2026/", "us-east-1"),
        )

    def test_with_dash_region_separator(self):
        # AWS uses both s3.us-east-1 and s3-us-east-1 in older endpoints.
        self.assertEqual(
            parse_bucket_url(
                "https://my-bucket.s3-eu-west-1.amazonaws.com/prefix/"
            ),
            ("my-bucket", "prefix/", "eu-west-1"),
        )

    def test_region_less_form(self):
        self.assertEqual(
            parse_bucket_url("https://my-bucket.s3.amazonaws.com/prefix/"),
            ("my-bucket", "prefix/", None),
        )

    def test_no_prefix(self):
        self.assertEqual(
            parse_bucket_url("https://my-bucket.s3.us-east-1.amazonaws.com/"),
            ("my-bucket", "", "us-east-1"),
        )


class PathStyleHttpsUrlTests(SimpleTestCase):
    def test_with_region_and_prefix(self):
        self.assertEqual(
            parse_bucket_url(
                "https://s3.us-east-1.amazonaws.com/my-bucket/q4-2026/"
            ),
            ("my-bucket", "q4-2026/", "us-east-1"),
        )

    def test_with_region_no_prefix(self):
        self.assertEqual(
            parse_bucket_url("https://s3.us-east-1.amazonaws.com/my-bucket"),
            ("my-bucket", "", "us-east-1"),
        )

    def test_missing_bucket_in_path(self):
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("https://s3.us-east-1.amazonaws.com/")


class MalformedInputTests(SimpleTestCase):
    def test_empty(self):
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("")

    def test_whitespace_only(self):
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("   ")

    def test_unrecognized_scheme(self):
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("ftp://my-bucket/")

    def test_s3_protocol_missing_bucket(self):
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("s3://")

    def test_https_with_non_s3_host(self):
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("https://example.com/my-bucket/")

    def test_uppercase_bucket_rejected(self):
        # AWS rejects uppercase; we reject up front so we get a clean error
        # rather than a 400 from boto3 at list time.
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("s3://MyBucket/")

    def test_bucket_too_short(self):
        with self.assertRaises(InvalidBucketUrl):
            parse_bucket_url("s3://ab/")
