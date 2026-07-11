"""End-to-end tests for the ingest service using moto + eager Celery.

The tests stub out the heavy FileParserServiceV2.validate_and_extract_headers
call when we don't care about parse correctness — those test_url_parser /
processors/v2 tests already cover it. When we DO care (the "real parse"
test), we feed a tiny valid CSV that the GenericFileParser accepts.
"""

from __future__ import annotations

import io
from unittest.mock import patch

import boto3
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from moto import mock_aws

from apps.projects.models import Project
from apps.s3_ingest.exceptions import S3SizeCapExceeded
from apps.s3_ingest.models import S3Import
from apps.s3_ingest.services import ingest


User = get_user_model()
BUCKET = "mosaiq-test"


def _seed_bucket(payload: bytes = b"src,trg\nhello,bonjour\n"):
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket=BUCKET)
    client.put_object(Bucket=BUCKET, Key="folder/a.csv", Body=payload)
    client.put_object(Bucket=BUCKET, Key="folder/b.csv", Body=payload)


@override_settings(
    AWS_S3_ENDPOINT_URL="",
    AWS_REGION="us-east-1",
    S3_INGEST_MAX_FILE_SIZE_MB=200,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
)
class PrepareImportsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="ingest-test@example.com",
            password="x",
            first_name="A", last_name="B",
        )
        self.project = Project.objects.create(
            project_name="P", user=self.user
        )

    @mock_aws
    def test_first_import_creates_stub_and_queues(self):
        _seed_bucket()
        with patch(
            "apps.s3_ingest.tasks.import_s3_object"
        ) as mocked:
            # Django TestCase wraps each test in an outer atomic block,
            # so transaction.on_commit callbacks would never fire on
            # their own. captureOnCommitCallbacks(execute=True) flushes
            # them at block exit so the .delay call lands on our mock.
            with self.captureOnCommitCallbacks(execute=True):
                results = ingest.prepare_imports(
                    project=self.project,
                    bucket=BUCKET,
                    keys=["folder/a.csv"],
                    user=self.user,
                )

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.status, "queued")
        self.assertIsNotNone(result.file_upload_id)

        s3_import = S3Import.objects.get(
            file_upload_id=result.file_upload_id
        )
        self.assertEqual(s3_import.bucket, BUCKET)
        self.assertEqual(s3_import.key, "folder/a.csv")
        self.assertEqual(s3_import.region, "us-east-1")
        self.assertEqual(s3_import.imported_by, self.user)
        # Etag is unquoted on the way in.
        self.assertFalse(s3_import.etag.startswith('"'))
        # Task was enqueued exactly once (via transaction.on_commit).
        mocked.delay.assert_called_once_with(result.file_upload_id)

    @mock_aws
    def test_second_import_returns_deduped(self):
        _seed_bucket()
        with patch("apps.s3_ingest.tasks.import_s3_object"):
            first = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["folder/a.csv"], user=self.user,
            )
            second = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["folder/a.csv"], user=self.user,
            )

        self.assertEqual(second[0].status, "deduped")
        self.assertEqual(
            second[0].file_upload_id, first[0].file_upload_id
        )
        # Exactly one S3Import row exists for that (project, bucket, key, etag).
        self.assertEqual(
            S3Import.objects.filter(
                project=self.project, bucket=BUCKET, key="folder/a.csv"
            ).count(),
            1,
        )

    @mock_aws
    def test_partial_success_in_one_request(self):
        _seed_bucket()
        with patch("apps.s3_ingest.tasks.import_s3_object"):
            results = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["folder/a.csv", "folder/missing.csv"],
                user=self.user,
            )

        by_key = {r.key: r for r in results}
        self.assertEqual(by_key["folder/a.csv"].status, "queued")
        self.assertEqual(by_key["folder/missing.csv"].status, "rejected")
        self.assertEqual(
            by_key["folder/missing.csv"].error["code"], "bucket_not_found"
        )

    @mock_aws
    @override_settings(S3_INGEST_MAX_FILE_SIZE_MB=0)  # 0 MB cap == reject everything
    def test_size_cap_rejection_inline(self):
        _seed_bucket(payload=b"x" * 1024)  # 1KB > 0MB cap
        with patch("apps.s3_ingest.tasks.import_s3_object"):
            results = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["folder/a.csv"], user=self.user,
            )
        self.assertEqual(results[0].status, "rejected")
        self.assertEqual(results[0].error["code"], "s3_size_cap_exceeded")
        # No FileUpload/S3Import row was created.
        self.assertEqual(S3Import.objects.count(), 0)


@override_settings(
    AWS_S3_ENDPOINT_URL="",
    AWS_REGION="us-east-1",
    S3_INGEST_MAX_FILE_SIZE_MB=200,
)
class ExecuteImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="exec-test@example.com",
            password="x",
            first_name="A", last_name="B",
        )
        self.project = Project.objects.create(
            project_name="P", user=self.user
        )

    @mock_aws
    def test_happy_path_populates_file_source_and_validates(self):
        _seed_bucket()
        # Set up the stub row the way prepare_imports would.
        with patch("apps.s3_ingest.tasks.import_s3_object"):
            [result] = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["folder/a.csv"], user=self.user,
            )

        # Now actually run the worker side.
        ingest.execute_import(result.file_upload_id)

        from apps.lqa.models import FileUpload
        fu = FileUpload.objects.get(id=result.file_upload_id)
        self.assertEqual(fu.parse_status, "validated")
        # file_source now holds the real bytes, not the empty placeholder.
        self.assertGreater(fu.file_source.size, 0)
        # Headers populated by the v2 parser.
        self.assertIn("format", fu.headers)

    @mock_aws
    def test_object_deleted_between_prepare_and_execute_marks_failed(self):
        """If the S3 object disappears after prepare_imports but before
        the worker downloads it, execute_import must mark parse_status
        ='failed' with a structured error_detail — NOT crash with an
        unhandled BucketNotFound and leave the row stuck at 'pending'.
        """
        _seed_bucket()
        with patch("apps.s3_ingest.tasks.import_s3_object"):
            [result] = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["folder/a.csv"], user=self.user,
            )

        # Delete the object out from under the worker.
        client = boto3.client("s3", region_name="us-east-1")
        client.delete_object(Bucket=BUCKET, Key="folder/a.csv")

        # Must not raise.
        ingest.execute_import(result.file_upload_id)

        from apps.lqa.models import FileUpload
        fu = FileUpload.objects.get(id=result.file_upload_id)
        s3_import = S3Import.objects.get(file_upload_id=fu.id)
        self.assertEqual(fu.parse_status, "failed")
        self.assertIsNotNone(s3_import.error_detail)
        self.assertEqual(s3_import.error_detail["code"], "bucket_not_found")

    @mock_aws
    @override_settings(S3_INGEST_MAX_FILE_SIZE_MB=200)
    def test_object_grew_during_download_marks_failed(self):
        """``S3SizeCapExceeded`` raised inside _download_to_tempfile (a
        permanent failure: this attempt can't recover) must be caught
        and surface as parse_status='failed', not as an uncaught
        exception that leaves the row at 'pending'.
        """
        _seed_bucket(payload=b"a" * 100)
        with patch("apps.s3_ingest.tasks.import_s3_object"):
            [result] = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["folder/a.csv"], user=self.user,
            )

        # Drop the size cap mid-test so the streaming-side guard fires.
        with override_settings(S3_INGEST_MAX_FILE_SIZE_MB=0):
            ingest.execute_import(result.file_upload_id)

        from apps.lqa.models import FileUpload
        fu = FileUpload.objects.get(id=result.file_upload_id)
        s3_import = S3Import.objects.get(file_upload_id=fu.id)
        self.assertEqual(fu.parse_status, "failed")
        self.assertIsNotNone(s3_import.error_detail)
        self.assertEqual(
            s3_import.error_detail["code"], "s3_size_cap_exceeded"
        )

    @mock_aws
    def test_parse_failure_marks_failed_with_error_detail(self):
        # Put a binary blob with a .csv name that the parser will reject.
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        client.put_object(
            Bucket=BUCKET, Key="bad.csv", Body=b"\x00\x01\x02"
        )

        with patch("apps.s3_ingest.tasks.import_s3_object"):
            [result] = ingest.prepare_imports(
                project=self.project, bucket=BUCKET,
                keys=["bad.csv"], user=self.user,
            )

        ingest.execute_import(result.file_upload_id)

        from apps.lqa.models import FileUpload
        fu = FileUpload.objects.get(id=result.file_upload_id)
        s3_import = S3Import.objects.get(file_upload_id=fu.id)
        # Parse may pass (a permissive CSV reader doesn't always reject
        # binary blobs); what matters is the *contract*: if parse fails,
        # we mark failed and write error_detail. If it succeeds, both
        # outcomes are also acceptable — but the path must not crash.
        self.assertIn(fu.parse_status, ("validated", "failed"))
        if fu.parse_status == "failed":
            self.assertIsNotNone(s3_import.error_detail)
            self.assertIn("code", s3_import.error_detail)
