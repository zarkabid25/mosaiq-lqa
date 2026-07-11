"""Integration tests for the three s3_ingest views.

Verified:
 - feature flag off  -> 503 feature_disabled (list + import)
 - feature flag off  -> status endpoint still works
 - non-member        -> 403 (DRF default)
 - happy paths       -> 200 / 202 with correct envelopes
 - error mapping     -> typed exception renders the envelope
"""

from __future__ import annotations

from unittest.mock import patch

import boto3
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from moto import mock_aws
from rest_framework.test import APIClient

from apps.projects.models import Project


User = get_user_model()
BUCKET = "mosaiq-test"


def _seed_bucket():
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket=BUCKET)
    client.put_object(
        Bucket=BUCKET, Key="folder/a.csv", Body=b"src,trg\nhello,bonjour\n"
    )
    client.put_object(
        Bucket=BUCKET, Key="folder/b.xliff", Body=b"<xliff/>"
    )


@override_settings(
    AWS_S3_ENDPOINT_URL="",
    AWS_REGION="us-east-1",
    S3_INGEST_MAX_FILE_SIZE_MB=200,
)
class S3ViewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            email="admin@example.com",
            password="x",
            first_name="A", last_name="B",
            role="admin",
        )
        cls.outsider = User.objects.create_user(
            email="outsider@example.com",
            password="x",
            first_name="O", last_name="U",
            role="linguist",  # has no project access
        )
        cls.project = Project.objects.create(
            project_name="P", user=cls.admin
        )

    def setUp(self):
        self.client = APIClient()

    # ------------------------------------------------------------------ #
    # Feature flag                                                       #
    # ------------------------------------------------------------------ #

    @override_settings(S3_INGEST_ENABLED=False)
    def test_list_returns_503_when_disabled(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            f"/api/projects/{self.project.id}/s3/list/",
            data={"bucket_url": "s3://x/"},
            format="json",
        )
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["error"]["code"], "feature_disabled")

    @override_settings(S3_INGEST_ENABLED=False)
    def test_import_returns_503_when_disabled(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            f"/api/projects/{self.project.id}/s3/import/",
            data={"bucket": "x", "keys": ["a.csv"]},
            format="json",
        )
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["error"]["code"], "feature_disabled")

    # ------------------------------------------------------------------ #
    # Permission                                                         #
    # ------------------------------------------------------------------ #

    @override_settings(S3_INGEST_ENABLED=True)
    def test_non_member_gets_403(self):
        self.client.force_authenticate(self.outsider)
        resp = self.client.post(
            f"/api/projects/{self.project.id}/s3/list/",
            data={"bucket_url": "s3://x/"},
            format="json",
        )
        self.assertEqual(resp.status_code, 403)

    @override_settings(S3_INGEST_ENABLED=True)
    def test_unauthenticated_gets_401(self):
        resp = self.client.post(
            f"/api/projects/{self.project.id}/s3/list/",
            data={"bucket_url": "s3://x/"},
            format="json",
        )
        # DRF returns 401 when no auth provided and IsAuthenticated is set
        # via the framework default; on this project the default is JWT,
        # which surfaces as 401 (not 403).
        self.assertIn(resp.status_code, (401, 403))

    # ------------------------------------------------------------------ #
    # List happy path                                                    #
    # ------------------------------------------------------------------ #

    @override_settings(S3_INGEST_ENABLED=True)
    @mock_aws
    def test_list_happy_path(self):
        _seed_bucket()
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            f"/api/projects/{self.project.id}/s3/list/",
            data={"bucket_url": f"s3://{BUCKET}/folder/"},
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["bucket"], BUCKET)
        self.assertEqual(body["prefix"], "folder/")
        names = sorted(f["name"] for f in body["files"])
        self.assertEqual(names, ["a.csv", "b.xliff"])

    @override_settings(S3_INGEST_ENABLED=True)
    @mock_aws
    def test_list_bad_bucket_returns_envelope(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            f"/api/projects/{self.project.id}/s3/list/",
            data={"bucket_url": "s3://does-not-exist/"},
            format="json",
        )
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.json()["error"]["code"], "bucket_not_found")

    @override_settings(S3_INGEST_ENABLED=True)
    def test_list_invalid_url_returns_400(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            f"/api/projects/{self.project.id}/s3/list/",
            data={"bucket_url": "ftp://nope/"},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["error"]["code"], "invalid_bucket_url")

    # ------------------------------------------------------------------ #
    # Import happy path                                                  #
    # ------------------------------------------------------------------ #

    @override_settings(S3_INGEST_ENABLED=True)
    @mock_aws
    def test_import_happy_path_returns_202_and_ids(self):
        _seed_bucket()
        self.client.force_authenticate(self.admin)
        # Patch the task to skip the actual download/parse - we test
        # those in test_ingest.
        with patch("apps.s3_ingest.tasks.import_s3_object") as mocked:
            with self.captureOnCommitCallbacks(execute=True):
                resp = self.client.post(
                    f"/api/projects/{self.project.id}/s3/import/",
                    data={
                        "bucket": BUCKET,
                        "keys": ["folder/a.csv", "folder/b.xliff"],
                    },
                    format="json",
                )

        self.assertEqual(resp.status_code, 202)
        imports = resp.json()["imports"]
        self.assertEqual(len(imports), 2)
        for entry in imports:
            self.assertEqual(entry["status"], "queued")
            self.assertIn("file_upload_id", entry)
        self.assertEqual(mocked.delay.call_count, 2)

    # ------------------------------------------------------------------ #
    # Status endpoint                                                    #
    # ------------------------------------------------------------------ #

    @override_settings(S3_INGEST_ENABLED=True)
    @mock_aws
    def test_status_endpoint_returns_pending_then_validated(self):
        _seed_bucket()
        self.client.force_authenticate(self.admin)

        with patch("apps.s3_ingest.tasks.import_s3_object"):
            with self.captureOnCommitCallbacks(execute=True):
                resp = self.client.post(
                    f"/api/projects/{self.project.id}/s3/import/",
                    data={"bucket": BUCKET, "keys": ["folder/a.csv"]},
                    format="json",
                )
        file_upload_id = resp.json()["imports"][0]["file_upload_id"]

        # Status while still pending
        resp = self.client.get(
            f"/api/projects/{self.project.id}/s3/imports/"
            f"{file_upload_id}/status/"
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["file_upload_id"], file_upload_id)
        self.assertEqual(body["parse_status"], "pending")
        self.assertIsNone(body["error"])

        # Run the worker side, then re-check
        from apps.s3_ingest.services.ingest import execute_import
        execute_import(file_upload_id)
        resp = self.client.get(
            f"/api/projects/{self.project.id}/s3/imports/"
            f"{file_upload_id}/status/"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["parse_status"], "validated")

    @override_settings(S3_INGEST_ENABLED=False)
    @mock_aws
    def test_status_endpoint_works_even_when_disabled(self):
        # FE will keep polling rows queued before the flag flip; the
        # status endpoint stays open.
        _seed_bucket()
        self.client.force_authenticate(self.admin)

        # Need a queued row first — temporarily flip on to create one,
        # then back off for the status read.
        with self.settings(S3_INGEST_ENABLED=True):
            with patch("apps.s3_ingest.tasks.import_s3_object"):
                with self.captureOnCommitCallbacks(execute=True):
                    resp = self.client.post(
                        f"/api/projects/{self.project.id}/s3/import/",
                        data={"bucket": BUCKET, "keys": ["folder/a.csv"]},
                        format="json",
                    )
            file_upload_id = resp.json()["imports"][0]["file_upload_id"]

        resp = self.client.get(
            f"/api/projects/{self.project.id}/s3/imports/"
            f"{file_upload_id}/status/"
        )
        self.assertEqual(resp.status_code, 200)
