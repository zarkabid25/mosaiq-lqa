"""
End-to-end tests for the M-Editor public API.

Coverage philosophy: at least one happy path and one error path per
endpoint, plus the cross-cutting "auth is opt-out" invariant and the
"system-user isolation" invariant for the job endpoints.

These tests rely on the seed migration `mqm_editor/0001_seed_system_user`
running before the test DB is ready — Django's test runner does this
automatically.
"""
from __future__ import annotations

import io
import json
import os
import tempfile
from datetime import datetime
from unittest import mock

from django.core.files.base import ContentFile

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.ai_providers.models import AIProvider
from apps.clients.models import Client, ClientProfile
from apps.jobs.models import Job
from apps.lqa.models import FileUpload
from apps.mqm_editor.views import (
    SYSTEM_USER_EMAIL,
    MEditorAIProvidersView,
    MEditorFileDownloadView,
    MEditorFileUploadView,
    MEditorJobCreateView,
    MEditorJobDetailView,
    MEditorQualityFrameworksView,
    MEditorStyleGuidesView,
    MEditorTermBasesView,
    MEditorTestTagTenantView,
)
from apps.projects.models import Project
from apps.quality.models import QualityFramework
from apps.style_guide.models import StyleGuideConfig
from apps.term_base.models import TermBaseConfig
from apps.users.models import CustomUser


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _csv_bytes(rows=None):
    """Minimal valid CSV the v2 parser accepts."""
    if rows is None:
        rows = [
            ("Source", "Target"),
            ("Hello", "Bonjour"),
            ("Goodbye", "Au revoir"),
        ]
    out = io.StringIO()
    for r in rows:
        out.write(",".join(r) + "\n")
    return out.getvalue().encode("utf-8")


class _Fixtures:
    """Build the minimal graph needed for happy-path tests."""

    @classmethod
    def setup(cls, test_case):
        # System user comes from the data migration. If for any reason it
        # isn't present (e.g. tests run with --keepdb without re-applying),
        # create it defensively.
        test_case.system_user, _ = CustomUser.objects.get_or_create(
            email=SYSTEM_USER_EMAIL,
            defaults={
                "display_name": "M-Editor System",
                "role": "admin",
                "status": "active",
                "is_active": True,
                "password": "!",
            },
        )

        test_case.client = Client.objects.create(
            name="Test M-Editor Client",
            tms_client_id="client_test_1",
        )
        test_case.client_profile = ClientProfile.objects.create(
            user=test_case.system_user,
            client=test_case.client,
            is_primary=True,
        )
        test_case.project = Project.objects.create(
            project_name="Test M-Editor Project",
            client=test_case.client_profile,
            user=test_case.system_user,
            tms_project_id="proj_test_1",
        )
        test_case.quality_framework = QualityFramework.objects.create(
            client=test_case.client,
            name="Test QF",
            is_default=True,
            scoring_model="PERCENTAGE",
            pass_threshold=80.0,
        )


# ---------------------------------------------------------------------------
# Cross-cutting: auth opt-out
# ---------------------------------------------------------------------------


class AuthOptOutTests(TestCase):
    """Every view must opt out of the project-wide JWT/API-key defaults."""

    def test_all_views_have_empty_authentication_classes(self):
        for view_cls in (
            MEditorFileUploadView,
            MEditorAIProvidersView,
            MEditorQualityFrameworksView,
            MEditorTermBasesView,
            MEditorStyleGuidesView,
            MEditorJobCreateView,
            MEditorJobDetailView,
            MEditorFileDownloadView,
            MEditorTestTagTenantView,
        ):
            self.assertEqual(
                list(view_cls.authentication_classes),
                [],
                f"{view_cls.__name__} must have authentication_classes=[].",
            )


# ---------------------------------------------------------------------------
# 2.2 ai-providers
# ---------------------------------------------------------------------------


class AIProvidersEndpointTests(TestCase):
    def setUp(self):
        self.client_api = APIClient()
        # No-auth header on purpose.

    def test_returns_flat_list_with_is_active_false_when_no_aiprovider_rows(self):
        resp = self.client_api.get("/api/m-editor/ai-providers/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertIsInstance(body, list)
        self.assertGreater(len(body), 0)
        for item in body:
            self.assertIn("model_id", item)
            self.assertIn("provider", item)
            self.assertIn("model_name", item)
            self.assertIn("is_active", item)
            # Without an AIProvider row, every model is inactive.
            self.assertFalse(item["is_active"])

    def test_is_active_true_when_aiprovider_row_exists_and_not_exceeded(self):
        AIProvider.objects.create(provider="openai", is_exceeded=False)
        resp = self.client_api.get("/api/m-editor/ai-providers/")
        body = resp.json()
        openai_items = [i for i in body if i["provider"] == "openai"]
        non_openai_items = [i for i in body if i["provider"] != "openai"]
        self.assertTrue(all(i["is_active"] for i in openai_items))
        self.assertTrue(all(not i["is_active"] for i in non_openai_items))


# ---------------------------------------------------------------------------
# 2.3 quality-frameworks
# ---------------------------------------------------------------------------


class QualityFrameworksEndpointTests(TestCase):
    def setUp(self):
        _Fixtures.setup(self)
        self.client_api = APIClient()

    def test_lists_frameworks_for_known_client(self):
        QualityFramework.objects.create(
            client=self.client,
            name="Test QF 2",
            scoring_model="PERCENTAGE",
            pass_threshold=80.0,
        )
        resp = self.client_api.get(
            f"/api/m-editor/clients/{self.client.tms_client_id}/quality-frameworks/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(len(body), 2)
        for item in body:
            self.assertEqual(item["clientId"], self.client.tms_client_id)
            self.assertIn("id", item)
            self.assertIn("name", item)
            self.assertIn("is_default", item)
            self.assertIn("createdAt", item)

    def test_unknown_tms_client_id_returns_404(self):
        resp = self.client_api.get(
            "/api/m-editor/clients/nope_does_not_exist/quality-frameworks/"
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_TMS_CLIENT_ID")


# ---------------------------------------------------------------------------
# 3b/3c term-bases + style-guides
# ---------------------------------------------------------------------------


class TermBasesEndpointTests(TestCase):
    def setUp(self):
        _Fixtures.setup(self)
        self.client_api = APIClient()

    def test_lists_term_bases_for_known_client(self):
        TermBaseConfig.objects.create(
            client=self.client, name="TB 1", is_default=True, is_processed=True
        )
        TermBaseConfig.objects.create(
            client=self.client, name="TB 2", is_default=False, is_processed=False
        )
        resp = self.client_api.get(
            f"/api/m-editor/clients/{self.client.tms_client_id}/term-bases/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(len(body), 2)
        # is_default first per ordering
        self.assertEqual(body[0]["name"], "TB 1")
        self.assertTrue(body[0]["is_default"])
        for item in body:
            self.assertEqual(item["clientId"], self.client.tms_client_id)
            self.assertIn("id", item)
            self.assertIn("name", item)
            self.assertIn("is_default", item)
            self.assertIn("is_processed", item)
            self.assertIn("source_language", item)
            self.assertIn("target_language", item)
            self.assertIn("createdAt", item)

    def test_unknown_tms_client_id_returns_404(self):
        resp = self.client_api.get(
            "/api/m-editor/clients/nope/term-bases/"
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_TMS_CLIENT_ID")

    def test_empty_list_when_client_has_no_term_bases(self):
        resp = self.client_api.get(
            f"/api/m-editor/clients/{self.client.tms_client_id}/term-bases/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.json(), [])


class StyleGuidesEndpointTests(TestCase):
    def setUp(self):
        _Fixtures.setup(self)
        self.client_api = APIClient()

    def test_lists_style_guides_for_known_client(self):
        StyleGuideConfig.objects.create(
            client=self.client, name="SG 1", is_default=True, is_processed=True
        )
        StyleGuideConfig.objects.create(
            client=self.client, name="SG 2", is_default=False, is_processed=False
        )
        resp = self.client_api.get(
            f"/api/m-editor/clients/{self.client.tms_client_id}/style-guides/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(len(body), 2)
        self.assertEqual(body[0]["name"], "SG 1")
        self.assertTrue(body[0]["is_default"])
        for item in body:
            self.assertEqual(item["clientId"], self.client.tms_client_id)
            self.assertIn("is_processed", item)
            self.assertIn("source_language", item)
            self.assertIn("target_language", item)

    def test_unknown_tms_client_id_returns_404(self):
        resp = self.client_api.get(
            "/api/m-editor/clients/nope/style-guides/"
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_TMS_CLIENT_ID")


# ---------------------------------------------------------------------------
# 2.4 + 2.5 job create + job detail
# ---------------------------------------------------------------------------


class JobCreateAndDetailTests(TestCase):
    def setUp(self):
        _Fixtures.setup(self)
        self.client_api = APIClient()

        # Pre-create a FileUpload row owned by the system user so we don't
        # have to actually exercise the parser pipeline in this test class.
        self.file_upload = FileUpload.objects.create(
            file_name="batch.csv",
            file_source="file_uploads/test_batch.csv",  # not a real file on disk; OK for create test
            headers={"columns": ["Source", "Target"]},
            parse_status="validated",
            created_by=self.system_user,
        )

    def _post_body(self, **overrides):
        body = {
            "projectId": self.project.tms_project_id,
            "clientId": self.client.tms_client_id,
            "batch_file_id": self.file_upload.id,
            "quality_framework": self.quality_framework.id,
            "ai_batch_size": 700,
            "ai_provider_model_1": "gpt-5.4",
            "ai_provider_model_2": "claude-sonnet-4-6",
            "ai_provider_model_3": "gemini-3.1-flash-lite-preview",  # silently dropped
        }
        body.update(overrides)
        return body

    def test_happy_path_creates_job_and_returns_spec_shape(self):
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(self._post_body()),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.content)
        body = resp.json()

        # Spec shape
        self.assertIn("jobId", body)
        self.assertEqual(body["clientId"], self.client.tms_client_id)
        self.assertEqual(body["projectId"], self.project.tms_project_id)
        self.assertEqual(body["status"], "created")
        self.assertEqual(body["ai_provider_model_1"], "gpt-5.4")
        self.assertEqual(body["ai_provider_model_2"], "claude-sonnet-4-6")
        self.assertIsNone(body["response_file_id"])
        self.assertNotIn("ai_provider_model_3", body, "model_3 must be omitted")

        # DB-side: Job row created, owned by system user, review stages skipped
        job = Job.objects.get(uuid=body["jobId"])
        self.assertEqual(job.user.email, SYSTEM_USER_EMAIL)
        self.assertFalse(job.is_draft)
        self.assertTrue(job.skip_term_base)
        self.assertIsNone(job.translation_memory)
        self.assertEqual(job.reviewer_1_status, "skipped")
        self.assertEqual(job.translator_status, "skipped")
        self.assertEqual(job.reviewer_2_status, "skipped")
        self.assertEqual(job.arbitrator_status, "skipped")
        self.assertEqual(job.ai_batch_size, 700)
        self.assertEqual(job.ai1_model_name, "gpt-5.4")
        self.assertEqual(job.ai2_model_name, "claude-sonnet-4-6")

    def test_unknown_tms_client_id_returns_404(self):
        body = self._post_body(clientId="nope")
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(body),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_TMS_CLIENT_ID")

    def test_unknown_tms_project_id_returns_404(self):
        body = self._post_body(projectId="nope")
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(body),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_TMS_PROJECT_ID")

    def test_mismatched_project_client_returns_409(self):
        # Make a project under a different client and try to use it with our client
        other_client = Client.objects.create(
            name="Other Client", tms_client_id="client_other"
        )
        other_profile = ClientProfile.objects.create(
            user=self.system_user, client=other_client, is_primary=True
        )
        other_project = Project.objects.create(
            project_name="Other Project",
            client=other_profile,
            user=self.system_user,
            tms_project_id="proj_other",
        )
        body = self._post_body(projectId=other_project.tms_project_id)
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(body),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(resp.json()["code"], "PROJECT_CLIENT_MISMATCH")

    def test_unknown_batch_file_id_returns_404(self):
        body = self._post_body(batch_file_id=999999)
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(body),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_BATCH_FILE_ID")

    def test_wrong_quality_framework_returns_404(self):
        other_client = Client.objects.create(
            name="Other Client2", tms_client_id="client_other2"
        )
        other_qf = QualityFramework.objects.create(
            client=other_client,
            name="Other QF",
            scoring_model="PERCENTAGE",
            pass_threshold=80.0,
        )
        body = self._post_body(quality_framework=other_qf.id)
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(body),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_OR_WRONG_QUALITY_FRAMEWORK")

    def test_invalid_body_returns_400(self):
        # Missing a genuinely required field (`clientId`). NB: `ai_batch_size`
        # is intentionally OPTIONAL (platform default 700) — omitting it must
        # NOT 400 (see bug log B8), so we exercise a required field instead.
        body = self._post_body()
        del body["clientId"]
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(body),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.json()["code"], "INVALID_REQUEST_BODY")

    def test_unresolvable_models_skip_ai_kickoff_and_report_created(self):
        # Bogus model names (e.g. the Swagger placeholder "string") don't
        # resolve to any AIProvider, so AI can never run. The job must be
        # created (201) but NOT enqueued, and its status must read "created"
        # — never "ai_1_processing". Regression for the queued-but-doomed
        # path: add_jobs_to_queue only checks the model name is non-empty,
        # so without the provider-resolution gate the job would flip to
        # ai_processing_status="queued" and mis-report "ai_1_processing".
        with mock.patch(
            "apps.jobs.services.job_start_service.JobStartService.start_job"
        ) as m_start, mock.patch(
            "apps.lqa.services.queue_service.QueueService.add_jobs_to_queue"
        ) as m_queue:
            resp = self.client_api.post(
                "/api/m-editor/jobs/",
                data=json.dumps(
                    self._post_body(
                        ai_provider_model_1="string",
                        ai_provider_model_2="string",
                    )
                ),
                content_type="application/json",
            )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.content)
        self.assertEqual(resp.json()["status"], "created")
        # Neither kickoff step fires when the providers don't resolve.
        m_start.assert_not_called()
        m_queue.assert_not_called()

    def test_result_file_echoes_target_id_from_id_key(self):
        # Client round-trip (Lokesh's report): the input nests the target id
        # under `target.id` (not the spec's `target.targetId`). The downloaded
        # result file MUST echo it back in `targetId` — not drop it to "".
        # Exercises the no-AI (Phase 1 stub) branch of `_build_result_items`.
        from apps.mqm_editor.views import _build_result_items

        payload = {
            "id": "batch_1",
            "sourceLanguage": "en",
            "targetLanguage": "fr",
            "segments": [
                {
                    "segmentSig": "seg_1",
                    "source": {"content": "Hello", "wordCount": 1},
                    "target": {"content": "Bonjour", "id": "uuid-abc-123"},
                },
            ],
        }
        json_fu = FileUpload.objects.create(
            file_name="batch.json",
            file_source=ContentFile(
                json.dumps(payload).encode("utf-8"), name="batch.json"
            ),
            headers={"columns": ["Source", "Target"]},
            parse_status="validated",
            created_by=self.system_user,
        )
        resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(self._post_body(batch_file_id=json_fu.id)),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.content)
        job = Job.objects.get(uuid=resp.json()["jobId"])

        items = _build_result_items(job)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["segmentSig"], "seg_1")
        self.assertEqual(
            items[0]["targetId"],
            "uuid-abc-123",
            "result file must echo target.id when targetId is absent",
        )

    def test_get_job_round_trips(self):
        post_resp = self.client_api.post(
            "/api/m-editor/jobs/",
            data=json.dumps(self._post_body()),
            content_type="application/json",
        )
        job_id = post_resp.json()["jobId"]
        get_resp = self.client_api.get(f"/api/m-editor/jobs/{job_id}/")
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        get_body = get_resp.json()
        # Shape parity (ignore createdAt drift across server-side serialization)
        self.assertEqual(get_body["jobId"], job_id)
        self.assertEqual(get_body["clientId"], self.client.tms_client_id)
        self.assertEqual(get_body["projectId"], self.project.tms_project_id)
        self.assertEqual(get_body["status"], "created")
        self.assertIsNone(get_body["response_file_id"])

    def test_get_unknown_job_returns_404(self):
        resp = self.client_api.get("/api/m-editor/jobs/nopejob1/")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_JOB_ID")

    def test_non_meditor_jobs_are_invisible_through_get(self):
        # Create a Job owned by a *different* user (simulating an internal-flow job)
        other_user = CustomUser.objects.create(
            email="someone_else@aurix.local",
            display_name="Other",
            role="project_manager",
            status="active",
            password="!",
        )
        # Job.name has a unique constraint, so build one off another tms id space
        job = Job.objects.create(
            user=other_user,
            project=self.project,
            name="internal-flow-job-1",
            file_upload=self.file_upload,
            quality_framework=self.quality_framework,
            status="created",
            is_draft=False,
        )
        # Job.uuid was auto-assigned by save(); guess it via GET — should 404.
        resp = self.client_api.get(f"/api/m-editor/jobs/{job.uuid}/")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_JOB_ID")


# ---------------------------------------------------------------------------
# 2.6 file-download
# ---------------------------------------------------------------------------


class FileDownloadEndpointTests(TestCase):
    def setUp(self):
        _Fixtures.setup(self)
        self.client_api = APIClient()

    def test_non_integer_id_treated_as_job_uuid(self):
        # A non-integer fileId is dispatched to the result-file branch,
        # which looks up Job.uuid; unknown uuids return FILE_NOT_FOUND.
        resp = self.client_api.get("/api/m-editor/file-download/abc123def/")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "FILE_NOT_FOUND")

    def test_unknown_integer_id_returns_file_not_found(self):
        resp = self.client_api.get("/api/m-editor/file-download/999999/")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "FILE_NOT_FOUND")

    def test_prefixed_result_id_strips_for_lookup(self):
        # `result_<uuid>` (legacy shape) — endpoint must strip the prefix
        # before the DB lookup. Unknown id still returns FILE_NOT_FOUND.
        resp = self.client_api.get(
            "/api/m-editor/file-download/result_abc123de/",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        body = resp.json()
        self.assertEqual(body["code"], "FILE_NOT_FOUND")
        # Error message echoes the candidate (stripped value), not the
        # prefixed input.
        self.assertIn("abc123de", body["message"])
        self.assertNotIn("result_abc123de", body["message"])


class ResponseFileIdShapeTests(TestCase):
    """response_file_id must be a Job.result_file_uuid (an independent
    8-char nanoid, NOT derived from Job.uuid / jobId)."""

    def setUp(self):
        _Fixtures.setup(self)
        self.client_api = APIClient()
        self.file_upload = FileUpload.objects.create(
            file_name="t.json",
            file_source="file_uploads/t.json",
            headers={"format": "json"},
            parse_status="validated",
            created_by=self.system_user,
        )

    def _completed_job(self, *, result_file_uuid="rzAB12cD"):
        return Job.objects.create(
            user=self.system_user,
            project=self.project,
            name=f"meditor-result-shape-{Job.objects.count() + 1}",
            file_upload=self.file_upload,
            quality_framework=self.quality_framework,
            status="completed",
            ai_processing_status="completed",
            is_draft=False,
            result_file_uuid=result_file_uuid,
        )

    def test_response_file_id_is_result_file_uuid_when_present(self):
        job = self._completed_job(result_file_uuid="Qw9pZx2L")
        resp = self.client_api.get(f"/api/m-editor/jobs/{job.uuid}/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(body["status"], "completed")
        # The key invariant: jobId and response_file_id are DIFFERENT
        # strings. response_file_id is the result_file_uuid, NOT
        # derived from jobId.
        self.assertEqual(body["jobId"], job.uuid)
        self.assertEqual(body["response_file_id"], "Qw9pZx2L")
        self.assertNotEqual(body["jobId"], body["response_file_id"])
        self.assertFalse(body["response_file_id"].startswith("result_"))

    def test_download_with_result_file_uuid_returns_result_file(self):
        job = self._completed_job(result_file_uuid="Qw9pZx2L")
        resp = self.client_api.get(
            "/api/m-editor/file-download/Qw9pZx2L/",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(body["id"], "Qw9pZx2L")
        self.assertIn("results", body)

    def test_download_with_legacy_result_prefix_form_still_works(self):
        # Clients generated against v1.0.6 send `result_<jobUuid>`. The
        # endpoint strips the prefix and falls back to Job.uuid lookup
        # when no result_file_uuid matches.
        job = self._completed_job(result_file_uuid="Qw9pZx2L")
        resp = self.client_api.get(
            f"/api/m-editor/file-download/result_{job.uuid}/",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        # Body always echoes the canonical result_file_uuid (not the
        # legacy form the client sent), so old clients learn the new id.
        self.assertEqual(body["id"], "Qw9pZx2L")

    def test_download_with_legacy_bare_jobuuid_still_works(self):
        # Clients generated against v1.0.7–v1.0.8 send the bare jobUuid.
        # The endpoint accepts it and falls back to Job.uuid lookup.
        job = self._completed_job(result_file_uuid="Qw9pZx2L")
        resp = self.client_api.get(
            f"/api/m-editor/file-download/{job.uuid}/",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        # Same canonical echo — clients see the new id either way.
        self.assertEqual(body["id"], "Qw9pZx2L")

    def test_legacy_job_without_result_file_uuid_still_works(self):
        # Some pre-migration jobs have result_file_uuid = NULL.
        # _serialize_job falls back to `result_<jobUuid>`; the download
        # endpoint falls back to Job.uuid lookup; the response body
        # carries the legacy `result_<jobUuid>` shape so the caller's
        # round-trip stays consistent.
        job = self._completed_job(result_file_uuid=None)
        # status endpoint
        resp_status = self.client_api.get(f"/api/m-editor/jobs/{job.uuid}/")
        self.assertEqual(
            resp_status.json()["response_file_id"], f"result_{job.uuid}"
        )
        # download endpoint
        resp_dl = self.client_api.get(
            f"/api/m-editor/file-download/result_{job.uuid}/",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp_dl.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_dl.json()["id"], f"result_{job.uuid}")


# ---------------------------------------------------------------------------
# Status translation (ai_1_processing vs ai_2_processing branching)
# ---------------------------------------------------------------------------


class StatusTranslationTests(TestCase):
    """Direct unit tests for _translate_status_to_meditor.

    Avoids spinning up Celery / the real AI pipeline. Builds a minimal
    object with the two fields the translator reads (ai_processing_status,
    current_step) and asserts the mapping.
    """

    @staticmethod
    def _stub(ai_processing_status="", current_step=""):
        class _J:
            pass
        j = _J()
        j.ai_processing_status = ai_processing_status
        j.current_step = current_step
        return j

    def test_empty_state_maps_to_created(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        self.assertEqual(
            _translate_status_to_meditor(self._stub()), "created"
        )

    def test_completed_maps_to_completed(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(ai_processing_status="completed")
            ),
            "completed",
        )

    def test_in_progress_without_agent_2_step_maps_to_ai_1(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(
                    ai_processing_status="in-progress",
                    current_step="Agent-1 processing 100/840 segments",
                )
            ),
            "ai_1_processing",
        )

    def test_in_progress_with_agent_2_step_maps_to_ai_2(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(
                    ai_processing_status="in-progress",
                    current_step="Agent-2 reviewing 25/100 error segments",
                )
            ),
            "ai_2_processing",
        )

    def test_in_progress_with_starting_agent_2_review_step_maps_to_ai_2(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        # Pipeline also writes "Agent-1 done. ... Starting Agent-2 review"
        # — that should also route to ai_2_processing.
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(
                    ai_processing_status="in-progress",
                    current_step="Agent-1 done. 42 errors found. Starting Agent-2 review",
                )
            ),
            "ai_2_processing",
        )

    def test_completed_current_step_with_empty_ai_status_still_created(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        # B1 regression guard: current_step = "completed" with no
        # ai_processing_status set (wizard finished, AI hasn't started)
        # must NOT be reported as completed.
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(ai_processing_status="", current_step="completed")
            ),
            "created",
        )

    def test_queued_defaults_to_ai_1(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        # Queued but pipeline hasn't started yet — no current_step from
        # AI pipeline. Default to ai_1_processing (safer than swinging
        # back to "created" since the job is on its way to running).
        # NB: a job only reaches "queued" AFTER the model + provider
        # checks pass, so this never collides with the model-less case
        # below (which stays at the "pending" default forever).
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(ai_processing_status="queued", current_step="")
            ),
            "ai_1_processing",
        )

    def test_pending_maps_to_created(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        # Regression (model-less job): a job created without resolvable AI
        # models never leaves the default "pending" ai_processing_status —
        # both kickoff gates (JobStartService.start_job and
        # QueueService.add_jobs_to_queue) refuse to dispatch it. It must
        # report "created" (nothing is processing), NOT "ai_1_processing".
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(ai_processing_status="pending", current_step="")
            ),
            "created",
        )

    def test_pending_with_wizard_completed_step_still_created(self):
        from apps.mqm_editor.views import _translate_status_to_meditor
        # B1-adjacent: even if current_step was flipped to "completed" by
        # the job-creation wizard, a "pending" AI status (AI never started)
        # must read as "created" — we never look at current_step for a
        # not-started job.
        self.assertEqual(
            _translate_status_to_meditor(
                self._stub(
                    ai_processing_status="pending", current_step="completed"
                )
            ),
            "created",
        )


# ---------------------------------------------------------------------------
# Target-id round-trip (input `target.id` vs spec `target.targetId`)
# ---------------------------------------------------------------------------


class TargetIdExtractionTests(TestCase):
    """`extract_target_id` + JSON-parser round-trip for the target id.

    Argos's live InputBatchFile nests the segment target id under
    `target.id`, while the spec names it `target.targetId`. We accept both
    (prefer `targetId`, fall back to `id`) so the result file's required
    `targetId` field round-trips either shape.
    """

    def test_extract_target_id_prefers_targetId_then_falls_back_to_id(self):
        from apps.lqa.processors.v2.file_helpers import extract_target_id

        self.assertEqual(extract_target_id({"targetId": "T1"}), "T1")
        self.assertEqual(extract_target_id({"id": "I1"}), "I1")  # fallback
        # targetId wins when both present.
        self.assertEqual(extract_target_id({"targetId": "T1", "id": "I1"}), "T1")
        # blank/whitespace targetId -> fall back to id.
        self.assertEqual(extract_target_id({"targetId": "   ", "id": "I1"}), "I1")
        # neither present, non-str, or non-dict -> "".
        self.assertEqual(extract_target_id({}), "")
        self.assertEqual(extract_target_id({"targetId": 123}), "")
        self.assertEqual(extract_target_id(None), "")

    def test_json_parser_reads_target_id_from_id_key(self):
        from apps.lqa.processors.v2.generic_parser import GenericFileParser

        payload = {
            "id": "batch_1",
            "sourceLanguage": "en",
            "targetLanguage": "fr",
            "segments": [
                {
                    "segmentSig": "seg_1",
                    "source": {"content": "Hello", "wordCount": 1},
                    "target": {"content": "Bonjour", "id": "uuid-abc-123"},
                },
            ],
        }
        fh = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        try:
            json.dump(payload, fh)
            fh.close()
            df = GenericFileParser(fh.name).parse()
        finally:
            os.unlink(fh.name)

        self.assertEqual(df.iloc[0]["Target ID"], "uuid-abc-123")


# ---------------------------------------------------------------------------
# _test/tag-tenant
# ---------------------------------------------------------------------------


class TestTagTenantEndpointTests(TestCase):
    """Auto-tag a Client + Project with tms_*_id by their integer PKs."""

    URL = "/api/m-editor/_test/tag-tenant/"

    def setUp(self):
        # Build a fresh untagged tenant — _Fixtures pre-tags everything,
        # so we roll our own to exercise the generation path cleanly.
        self.system_user, _ = CustomUser.objects.get_or_create(
            email=SYSTEM_USER_EMAIL,
            defaults={
                "display_name": "M-Editor System",
                "role": "admin",
                "status": "active",
                "is_active": True,
                "password": "!",
            },
        )
        self.untagged_client = Client.objects.create(name="Untagged Client")
        self.untagged_profile = ClientProfile.objects.create(
            user=self.system_user,
            client=self.untagged_client,
            is_primary=True,
        )
        self.untagged_project = Project.objects.create(
            project_name="Untagged Project",
            client=self.untagged_profile,
            user=self.system_user,
        )
        self.client_api = APIClient()

    def _post(self, **body):
        return self.client_api.post(self.URL, body, format="json")

    # 1. happy path — both sides generated
    def test_generates_both_tms_ids_when_missing(self):
        resp = self._post(
            client_id=self.untagged_client.id,
            project_id=self.untagged_project.id,
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertTrue(body["client"]["was_generated"])
        self.assertTrue(body["project"]["was_generated"])
        self.assertTrue(body["client"]["tms_client_id"].startswith("meditor-c-"))
        self.assertTrue(body["project"]["tms_project_id"].startswith("meditor-p-"))

        # DB confirms the values were persisted.
        self.untagged_client.refresh_from_db()
        self.untagged_project.refresh_from_db()
        self.assertEqual(
            self.untagged_client.tms_client_id, body["client"]["tms_client_id"]
        )
        self.assertEqual(
            self.untagged_project.tms_project_id, body["project"]["tms_project_id"]
        )

    # 2. idempotent re-call returns existing values
    def test_idempotent_second_call_returns_was_generated_false(self):
        first = self._post(
            client_id=self.untagged_client.id,
            project_id=self.untagged_project.id,
        ).json()
        second = self._post(
            client_id=self.untagged_client.id,
            project_id=self.untagged_project.id,
        ).json()
        self.assertEqual(
            first["client"]["tms_client_id"], second["client"]["tms_client_id"]
        )
        self.assertEqual(
            first["project"]["tms_project_id"], second["project"]["tms_project_id"]
        )
        self.assertFalse(second["client"]["was_generated"])
        self.assertFalse(second["project"]["was_generated"])

    # 3. unknown client → 404
    def test_unknown_client_id_returns_404(self):
        resp = self._post(
            client_id=999_999,
            project_id=self.untagged_project.id,
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.json()["code"], "UNKNOWN_CLIENT_ID")
        # No writes should have happened.
        self.untagged_project.refresh_from_db()
        self.assertIsNone(self.untagged_project.tms_project_id)

    # 4. project-client mismatch → 409
    def test_project_client_mismatch_returns_409(self):
        other_client = Client.objects.create(name="Other Client")
        resp = self._post(
            client_id=other_client.id,
            project_id=self.untagged_project.id,
        )
        self.assertEqual(resp.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(resp.json()["code"], "PROJECT_CLIENT_MISMATCH")
        self.untagged_project.refresh_from_db()
        self.assertIsNone(self.untagged_project.tms_project_id)

    # 5. partial pre-existing state — only the missing side is generated
    def test_partial_state_only_generates_missing_side(self):
        self.untagged_client.tms_client_id = "preset-client-xyz"
        self.untagged_client.save(update_fields=["tms_client_id"])
        resp = self._post(
            client_id=self.untagged_client.id,
            project_id=self.untagged_project.id,
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertFalse(body["client"]["was_generated"])
        self.assertEqual(body["client"]["tms_client_id"], "preset-client-xyz")
        self.assertTrue(body["project"]["was_generated"])
        self.assertTrue(body["project"]["tms_project_id"].startswith("meditor-p-"))

    # 6. invalid body — non-integer ids → 400
    def test_non_integer_client_id_returns_400(self):
        resp = self.client_api.post(
            self.URL,
            {"client_id": "not-an-int", "project_id": self.untagged_project.id},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.json()["code"], "INVALID_REQUEST_BODY")


# ---------------------------------------------------------------------------
# Result-file segment completeness (regression: resume/checkpoint drop)
# ---------------------------------------------------------------------------


class ResultFileSegmentCompletenessTests(TestCase):
    """The downloaded result file must contain EVERY input segment, even
    when only a subset of ``AIProcessingResult`` rows exist.

    Field report (Yves / M-Editor): a 137-segment batch came back with
    only 37 results, and the first result was input segment #101. Root
    cause was a checkpoint/resume failure that left the leading segments
    with no ``AIProcessingResult`` row; ``_build_result_items`` then
    emitted one item *per existing row*, silently dropping the segments
    that lost their rows. The builder must instead walk the INPUT
    segments and emit a (placeholder) item for any segment with no row,
    so no segment can ever vanish from Argos's downloaded file.
    """

    def setUp(self):
        _Fixtures.setup(self)
        self.client_api = APIClient()

    def _json_file_upload(self, n_segments, batch_id="batch_completeness"):
        segments = [
            {
                "segmentSig": f"seg_{i}",
                "source": {"content": f"src{i}", "wordCount": 1},
                "target": {"content": f"tgt{i}", "id": f"tid_{i}"},
            }
            for i in range(1, n_segments + 1)
        ]
        payload = {
            "id": batch_id,
            "sourceLanguage": "en",
            "targetLanguage": "fr",
            "segments": segments,
        }
        return FileUpload.objects.create(
            file_name="batch.json",
            file_source=ContentFile(
                json.dumps(payload).encode("utf-8"), name="batch.json"
            ),
            headers={"batch_id": batch_id, "columns": ["Source", "Target"]},
            parse_status="validated",
            created_by=self.system_user,
        )

    def _completed_job(self, file_upload, name):
        return Job.objects.create(
            user=self.system_user,
            project=self.project,
            name=name,
            file_upload=file_upload,
            quality_framework=self.quality_framework,
            status="completed",
            ai_processing_status="completed",
            is_draft=False,
        )

    def test_result_file_includes_every_input_segment_even_with_missing_leading_rows(self):
        from apps.lqa.models import AIProcessingResult
        from apps.mqm_editor.views import (
            _build_result_items,
            OUTPUT_STATUS_NO_ERROR,
        )

        n = 5
        fu = self._json_file_upload(n)
        job = self._completed_job(fu, "meditor-completeness-1")

        # Simulate the resume-drop: only the LAST 2 segments (4, 5) got
        # persisted; segments 1-3 lost their rows (the "first 100 missing"
        # symptom, scaled down).
        for order in (4, 5):
            AIProcessingResult.objects.create(
                job=job,
                segment_order=order,
                original_source=f"src{order}",
                original_target=f"tgt{order}",
                processing_status="completed",
            )

        items = _build_result_items(job)
        sigs = [it["segmentSig"] for it in items]

        self.assertEqual(
            len(items),
            n,
            f"result file must contain all {n} input segments, got "
            f"{len(items)}: {sigs}",
        )
        self.assertEqual(
            sigs,
            [f"seg_{i}" for i in range(1, n + 1)],
            "segments must round-trip in input order with no gaps",
        )
        # The leading segments that lost their rows surface as clean
        # placeholders (present, not dropped), with the targetId still
        # round-tripped from the input file.
        self.assertEqual(items[0]["segmentSig"], "seg_1")
        self.assertEqual(items[0]["status"], OUTPUT_STATUS_NO_ERROR)
        self.assertEqual(items[0]["issues"], [])
        self.assertEqual(items[0]["targetId"], "tid_1")

    def test_result_file_echoes_input_batch_id(self):
        # Enhancement (M-Editor team): echo the input batch_id in the
        # downloaded OutputBatchResultFile so Argos can correlate the
        # result to the batch they sent. The batch_id is the input file's
        # top-level `id` (captured at upload as
        # ``FileUpload.headers["batch_id"]``).
        fu = self._json_file_upload(2, batch_id="argos_batch_xyz__abc123")
        job = self._completed_job(fu, "meditor-batchid-1")

        resp = self.client_api.get(
            f"/api/m-editor/file-download/{job.uuid}/",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.content)
        body = resp.json()
        self.assertEqual(body["batch_id"], "argos_batch_xyz__abc123")
        # The result-file id stays the (independent) result_file_uuid /
        # legacy form — batch_id is a SEPARATE field, not a rename of `id`.
        self.assertIn("id", body)
        self.assertNotEqual(body["id"], body["batch_id"])


# ---------------------------------------------------------------------------
# Resume skip-set source of truth (root cause of the dropped-segments bug)
# ---------------------------------------------------------------------------


class AIProcessingResumeSkipSetTests(TestCase):
    """``AIProcessingService._persisted_segment_orders`` is the source of
    truth for resume.

    A segment counts as "done" only when its ``AIProcessingResult`` row is
    durably persisted — never merely because a Redis checkpoint marked it
    Agent-1-detected. The checkpoint advances (every 50 completions) before
    rows are saved, so resuming against the checkpoint silently drops
    segments whose results were never persisted (the field-reported
    "first 100 missing" bug, triggered by the DB-error auto-resume in
    ``ai_processing_task``). Resuming against persisted rows instead makes
    resume self-healing: anything without a row gets reprocessed.
    """

    def setUp(self):
        _Fixtures.setup(self)
        self.file_upload = FileUpload.objects.create(
            file_name="b.json",
            file_source="file_uploads/b.json",
            headers={"format": "json"},
            parse_status="validated",
            created_by=self.system_user,
        )
        self.job = Job.objects.create(
            user=self.system_user,
            project=self.project,
            name="meditor-resume-skipset-1",
            file_upload=self.file_upload,
            quality_framework=self.quality_framework,
            status="in-progress",
            is_draft=False,
        )

    def test_returns_only_segment_orders_with_persisted_rows(self):
        from apps.lqa.models import AIProcessingResult
        from apps.lqa.services.ai_processing_service import AIProcessingService

        for order in (101, 102, 137):
            AIProcessingResult.objects.create(
                job=self.job, segment_order=order, processing_status="completed"
            )
        got = AIProcessingService._persisted_segment_orders(self.job.id)
        self.assertEqual(got, {101, 102, 137})

    def test_empty_set_when_no_rows_persisted(self):
        # The crashed-run state: a checkpoint may claim 100 segments done,
        # but if zero rows were persisted the skip-set MUST be empty so the
        # resume reprocesses everything (no segment dropped).
        from apps.lqa.services.ai_processing_service import AIProcessingService

        self.assertEqual(
            AIProcessingService._persisted_segment_orders(self.job.id), set()
        )
