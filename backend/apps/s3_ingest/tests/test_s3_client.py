"""Tests for the s3_client wrapper using moto's mock_aws.

Behavior verified:
 - list_supported_files filters by extension and excludes directory markers
 - head_object normalizes the etag (strips AWS quote-wrapping)
 - stream_object yields the full payload in chunks
 - ClientError is mapped to our typed exceptions for each code
"""

from __future__ import annotations

import io

import boto3
from django.test import SimpleTestCase, override_settings
from moto import mock_aws

from apps.s3_ingest.exceptions import (
    BucketAccessDenied,
    BucketListTooLarge,
    BucketNotFound,
)
from apps.s3_ingest.services import s3_client


BUCKET = "mosaiq-test"


def _seed(bucket: str = BUCKET):
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket=bucket)
    client.put_object(Bucket=bucket, Key="folder/a.xliff", Body=b"<xliff/>")
    client.put_object(Bucket=bucket, Key="folder/b.xlsx", Body=b"PK\x03\x04")
    client.put_object(Bucket=bucket, Key="folder/c.csv", Body=b"src,trg\n")
    client.put_object(Bucket=bucket, Key="folder/skip.txt", Body=b"ignore me")
    client.put_object(Bucket=bucket, Key="folder/", Body=b"")
    return client


@override_settings(
    AWS_S3_ENDPOINT_URL="",
    S3_INGEST_MAX_LIST_RESULTS=1000,
)
class ListSupportedFilesTests(SimpleTestCase):
    @mock_aws
    def test_filters_by_extension_and_excludes_dir_markers(self):
        _seed()
        files = s3_client.list_supported_files(BUCKET, "folder/")
        names = {f.name for f in files}
        self.assertEqual(names, {"a.xliff", "b.xlsx", "c.csv"})

    @mock_aws
    def test_keys_preserved_with_prefix(self):
        _seed()
        files = s3_client.list_supported_files(BUCKET, "folder/")
        keys = {f.key for f in files}
        self.assertEqual(
            keys, {"folder/a.xliff", "folder/b.xlsx", "folder/c.csv"}
        )

    @mock_aws
    def test_size_and_modified_populated(self):
        _seed()
        files = s3_client.list_supported_files(BUCKET, "folder/")
        a = next(f for f in files if f.name == "a.xliff")
        self.assertEqual(a.size, len(b"<xliff/>"))
        self.assertIsNotNone(a.modified)

    @mock_aws
    def test_missing_bucket_raises_not_found(self):
        with self.assertRaises(BucketNotFound):
            s3_client.list_supported_files("does-not-exist", "")


@override_settings(
    AWS_S3_ENDPOINT_URL="",
    S3_INGEST_MAX_LIST_RESULTS=2,
)
class ListSupportedFilesCapTests(SimpleTestCase):
    @mock_aws
    def test_cap_exceeded_raises(self):
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        for i in range(5):
            client.put_object(Bucket=BUCKET, Key=f"a{i}.xliff", Body=b"x")
        with self.assertRaises(BucketListTooLarge):
            s3_client.list_supported_files(BUCKET, "")


@override_settings(AWS_S3_ENDPOINT_URL="")
class HeadObjectTests(SimpleTestCase):
    @mock_aws
    def test_etag_is_unquoted(self):
        _seed()
        meta = s3_client.head_object(BUCKET, "folder/a.xliff")
        self.assertFalse(meta.etag.startswith('"'))
        self.assertFalse(meta.etag.endswith('"'))
        self.assertGreater(len(meta.etag), 0)

    @mock_aws
    def test_size_populated(self):
        _seed()
        meta = s3_client.head_object(BUCKET, "folder/a.xliff")
        self.assertEqual(meta.size, len(b"<xliff/>"))

    @mock_aws
    def test_missing_key_raises_not_found(self):
        _seed()
        with self.assertRaises(BucketNotFound):
            s3_client.head_object(BUCKET, "folder/missing.xliff")


@override_settings(AWS_S3_ENDPOINT_URL="")
class StreamObjectTests(SimpleTestCase):
    @mock_aws
    def test_yields_full_payload(self):
        payload = b"X" * (32 * 1024 + 5)  # spans multiple chunks
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        client.put_object(Bucket=BUCKET, Key="big.xlsx", Body=payload)

        sink = io.BytesIO()
        for chunk in s3_client.stream_object(
            BUCKET, "big.xlsx", chunk_size=8192
        ):
            sink.write(chunk)
        self.assertEqual(sink.getvalue(), payload)

    @mock_aws
    def test_missing_key_raises_not_found(self):
        _seed()
        with self.assertRaises(BucketNotFound):
            # consume the generator to trigger the call
            list(s3_client.stream_object(BUCKET, "folder/missing.xliff"))


@override_settings(AWS_S3_ENDPOINT_URL="")
class ErrorMappingTests(SimpleTestCase):
    @mock_aws
    def test_access_denied_maps_correctly(self):
        # moto doesn't simulate AccessDenied directly without IAM setup;
        # we exercise the mapper by constructing a ClientError manually.
        from botocore.exceptions import ClientError
        err = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "no"},
             "ResponseMetadata": {"HTTPStatusCode": 403}},
            "ListObjectsV2",
        )
        with self.assertRaises(BucketAccessDenied):
            s3_client._raise_typed(err, bucket=BUCKET)
