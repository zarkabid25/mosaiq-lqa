"""
Endpoint tests for ContentQuo Phases 4-6 (upload / review-start / status / output).

Run: ./Virtualenv/bin/python manage.py test apps.contentquo.tests.test_endpoints
"""
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.clients.models import Client, ClientProfile
from apps.contentquo.models import ContentQuoReview, ContentQuoUpload
from apps.contentquo.services import SYSTEM_USER_EMAIL, ContentQuoService
from apps.mqm_audible_apis.models import Scopes
from apps.mqm_audible_apis.services import issue_api_key
from apps.projects.models import Project
from apps.quality.models import QualityFramework

User = get_user_model()

UPLOAD_URL = "/api/contentquo/upload-json-file/"
REVIEW_URL = "/api/contentquo/review/start/"

CLIENT_TMS = "cq_client_1"
PROJECT_TMS = "cq_proj_1"


def _segment(sig="s1", source="Hello", target="Bonjour", context=False):
    return {"segmentSig": sig, "source": source, "target": target, "is_context_segment": context}


class ContentQuoAPITestCase(APITestCase):
    """Shared provisioning: system user (seeded by migration) + tenant + token."""

    def setUp(self):
        self.system_user = User.objects.get(email=SYSTEM_USER_EMAIL)
        self.client_row = Client.objects.create(
            name="Skyscanner", tms_client_id=CLIENT_TMS, tms_source="content_quo"
        )
        self.profile = ClientProfile.objects.create(
            user=self.system_user, client=self.client_row, is_primary=True
        )
        self.project = Project.objects.create(
            project_name="Skyscanner LQA",
            tms_project_id=PROJECT_TMS,
            tms_source="content_quo",
            client=self.profile,
            user=self.system_user,
        )
        self.qf = QualityFramework.objects.create(
            client=self.client_row, name="Skyscanner MQM", is_default=True,
            pass_threshold=85,
        )
        creds = issue_api_key(
            is_wildcard=True,
            scopes=[Scopes.CONTENTQUO_READ, Scopes.CONTENTQUO_WRITE],
            label="cq-endpoint-test",
        )
        token_resp = self.client.post(
            "/api/contentquo/auth/token/",
            {"key": creds.key_id, "secret": creds.secret},
            format="json",
        )
        assert token_resp.status_code == 200, token_resp.content
        self.bearer = token_resp.data["access_token"]

    def auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.bearer}"}

    def _upload_body(self, **over):
        body = {
            "tms_client_id": CLIENT_TMS,
            "tms_project_id": PROJECT_TMS,
            "source_language": "en",
            "target_language": "fr",
            "callback_url": "https://cq.example/cb",
            "webhook_secret": "shh-secret",
            "segments": [_segment("s1"), _segment("s2", "World", "Monde")],
        }
        body.update(over)
        return body


class UploadJsonFileTests(ContentQuoAPITestCase):
    def test_upload_requires_auth(self):
        resp = self.client.post(UPLOAD_URL, self._upload_body(), format="json")
        self.assertEqual(resp.status_code, 401)

    def test_upload_happy_path(self):
        resp = self.client.post(UPLOAD_URL, self._upload_body(), format="json", **self.auth())
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.data["status"], "accepted")
        self.assertEqual(resp.data["segment_count"], 2)
        self.assertIsInstance(resp.data["file_upload_id"], str)
        upload = ContentQuoUpload.objects.get(uuid=resp.data["file_upload_id"])
        self.assertEqual(upload.client_id, self.client_row.id)
        self.assertEqual(upload.webhook_secret_plain, "shh-secret")  # decrypts

    def test_upload_unknown_client(self):
        resp = self.client.post(
            UPLOAD_URL, self._upload_body(tms_client_id="nope"), format="json", **self.auth()
        )
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["code"], "UNKNOWN_TMS_CLIENT_ID")

    def test_upload_empty_segments(self):
        resp = self.client.post(
            UPLOAD_URL, self._upload_body(segments=[]), format="json", **self.auth()
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "EMPTY_SEGMENTS")

    def test_upload_all_context_segments(self):
        body = self._upload_body(segments=[_segment("c1", context=True)])
        resp = self.client.post(UPLOAD_URL, body, format="json", **self.auth())
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "EMPTY_SEGMENTS")

    def test_upload_duplicate_segment_sig(self):
        body = self._upload_body(segments=[_segment("dup"), _segment("dup", "X", "Y")])
        resp = self.client.post(UPLOAD_URL, body, format="json", **self.auth())
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "INVALID_REQUEST_BODY")


class ReviewStartTests(ContentQuoAPITestCase):
    def _make_upload(self):
        resp = self.client.post(UPLOAD_URL, self._upload_body(), format="json", **self.auth())
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.data["file_upload_id"]

    @mock.patch.object(ContentQuoService, "_kick_off_ai", return_value=None)
    def test_review_start_happy_path(self, _kick):
        file_upload_id = self._make_upload()
        body = {
            "file_upload_id": file_upload_id,
            "tms_client_id": CLIENT_TMS,
            "tms_project_id": PROJECT_TMS,
            "review_instructions": "be strict",
        }
        resp = self.client.post(REVIEW_URL, body, format="json", **self.auth())
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertIsInstance(resp.data["job_id"], str)
        review = ContentQuoReview.objects.get(uuid=resp.data["job_id"])
        self.assertIsNotNone(review.job)
        self.assertEqual(review.job.source_column, "Source")
        self.assertEqual(review.job.target_column, "Target")
        self.assertFalse(review.job.is_draft)
        _kick.assert_called_once()

    @mock.patch.object(ContentQuoService, "_kick_off_ai", return_value=None)
    def test_review_start_unknown_file(self, _kick):
        body = {
            "file_upload_id": "deadbeef",
            "tms_client_id": CLIENT_TMS,
            "tms_project_id": PROJECT_TMS,
        }
        resp = self.client.post(REVIEW_URL, body, format="json", **self.auth())
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["code"], "UNKNOWN_FILE_UPLOAD_ID")

    @mock.patch.object(ContentQuoService, "_kick_off_ai", return_value=None)
    def test_review_start_tenant_mismatch(self, _kick):
        # Provision a second tenant, upload under tenant 1, start under tenant 2.
        other_client = Client.objects.create(
            name="Other", tms_client_id="cq_other", tms_source="content_quo"
        )
        other_profile = ClientProfile.objects.create(
            user=self.system_user, client=other_client, is_primary=True
        )
        Project.objects.create(
            project_name="Other proj", tms_project_id="cq_other_proj",
            tms_source="content_quo", client=other_profile, user=self.system_user,
        )
        file_upload_id = self._make_upload()
        body = {
            "file_upload_id": file_upload_id,
            "tms_client_id": "cq_other",
            "tms_project_id": "cq_other_proj",
        }
        resp = self.client.post(REVIEW_URL, body, format="json", **self.auth())
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["code"], "PROJECT_CLIENT_MISMATCH")


class StatusAndOutputTests(ContentQuoAPITestCase):
    @mock.patch.object(ContentQuoService, "_kick_off_ai", return_value=None)
    def _make_review(self, _kick):
        up = self.client.post(UPLOAD_URL, self._upload_body(), format="json", **self.auth())
        body = {
            "file_upload_id": up.data["file_upload_id"],
            "tms_client_id": CLIENT_TMS,
            "tms_project_id": PROJECT_TMS,
        }
        rs = self.client.post(REVIEW_URL, body, format="json", **self.auth())
        return ContentQuoReview.objects.get(uuid=rs.data["job_id"])

    def test_status_round_trip(self):
        review = self._make_review()
        resp = self.client.get(
            f"/api/contentquo/jobs/{review.uuid}/status/", **self.auth()
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.data["job_id"], review.uuid)
        self.assertIsInstance(resp.data["status"], str)
        self.assertIsNone(resp.data["output_file_id"])

    def test_status_unknown_job(self):
        resp = self.client.get("/api/contentquo/jobs/deadbeef/status/", **self.auth())
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["code"], "UNKNOWN_JOB_ID")

    def test_output_404_until_built(self):
        review = self._make_review()
        # No output file yet -> looking it up by a bogus id 404s.
        resp = self.client.get("/api/contentquo/output-file/deadbeef/", **self.auth())
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["code"], "UNKNOWN_OR_UNAVAILABLE_OUTPUT_FILE")

    def test_output_after_build(self):
        review = self._make_review()
        # Build the output file directly (the terminal-state path does this).
        fu = ContentQuoService.build_output_fileupload(review, self.system_user)
        resp = self.client.get(
            f"/api/contentquo/output-file/{fu.uuid}/", **self.auth()
        )
        self.assertEqual(resp.status_code, 200)
        import json

        payload = json.loads(b"".join(resp.streaming_content).decode("utf-8"))
        self.assertEqual(payload["tms_client_id"], CLIENT_TMS)
        self.assertEqual(payload["tms_project_id"], PROJECT_TMS)
        self.assertIn("segments", payload)


class AiOnlyCompletionTests(ContentQuoAPITestCase):
    """An AI-only ContentQuo job (no linguists) must COMPLETE after AI even when
    the AI finds errors — otherwise it parks at reviewer1 forever and the
    outbound webhook never fires. Regression for the 'parks at reviewer1' bug."""

    @mock.patch.object(ContentQuoService, "_kick_off_ai", return_value=None)
    def test_ai_only_job_with_errors_completes(self, _kick):
        from apps.lqa.models import AIProcessingResult
        from apps.lqa.services.stage_completion_service import StageCompletionService

        up = self.client.post(UPLOAD_URL, self._upload_body(), format="json", **self.auth())
        rs = self.client.post(
            REVIEW_URL,
            {"file_upload_id": up.data["file_upload_id"],
             "tms_client_id": CLIENT_TMS, "tms_project_id": PROJECT_TMS},
            format="json", **self.auth(),
        )
        review = ContentQuoReview.objects.get(uuid=rs.data["job_id"])
        job = review.job

        # ContentQuo never assigns linguists -> all four human stages are pinned
        # "skipped" at review/start (AI-only posture).
        self.assertEqual(job.reviewer_1_status, "skipped")
        self.assertEqual(job.arbitrator_status, "skipped")

        # AI surfaces 2 real MQM errors.
        for i in (1, 2):
            AIProcessingResult.objects.create(
                job=job, segment_order=i, original_source="s", original_target="t",
                error_1_category="Accuracy/Mistranslation", error_1_severity="Major",
                processing_status="completed", error_source="ai",
            )

        StageCompletionService.complete_ai_processing_stage(job)
        job.refresh_from_db()

        # Must terminate (not park at reviewer1) so the contentquo webhook fires.
        # `Job.status` is unreliable (the word-count post_save signal resets it to
        # "pending"), so assert on `stages` + the read-time status mapping — the
        # fields the integration actually uses (translate_status + the terminal
        # webhook trigger both key off `stages == "completed"`).
        self.assertEqual(job.stages, "completed")
        self.assertEqual(ContentQuoService.translate_status(job), "completed")
        self.assertNotEqual(job.stages, "reviewer1")  # did NOT park

    @mock.patch.object(ContentQuoService, "_kick_off_ai", return_value=None)
    def test_job_with_linguist_routes_to_human_review(self, _kick):
        """Hybrid: when a linguist IS assigned, the job must route through human
        review (not auto-complete) so optional human review still works."""
        from apps.lqa.models import AIProcessingResult
        from apps.lqa.services.stage_completion_service import StageCompletionService

        up = self.client.post(UPLOAD_URL, self._upload_body(), format="json", **self.auth())
        rs = self.client.post(
            REVIEW_URL,
            {"file_upload_id": up.data["file_upload_id"],
             "tms_client_id": CLIENT_TMS, "tms_project_id": PROJECT_TMS},
            format="json", **self.auth(),
        )
        job = ContentQuoReview.objects.get(uuid=rs.data["job_id"]).job

        # A linguist is assigned -> human review requested for this job.
        job.reviewer = self.system_user
        job.save()
        for i in (1, 2):
            AIProcessingResult.objects.create(
                job=job, segment_order=i, original_source="s", original_target="t",
                error_1_category="Accuracy/Mistranslation", error_1_severity="Major",
                processing_status="completed", error_source="ai",
            )

        StageCompletionService.complete_ai_processing_stage(job)
        job.refresh_from_db()

        # Routed to Reviewer 1, NOT auto-completed.
        self.assertEqual(job.stages, "reviewer1")
        self.assertEqual(ContentQuoService.translate_status(job), "reviewer1")


class TranslateStatusTests(SimpleTestCase):
    """Unit tests for ContentQuoService.translate_status (no DB)."""

    def _job(self, **kw):
        base = dict(status="", stages="", ai_processing_status="", current_step="")
        base.update(kw)
        return SimpleNamespace(**base)

    def test_human_review_stages_read_from_stages_field(self):
        from apps.contentquo.services import ContentQuoService
        t = ContentQuoService.translate_status
        # status is force-reset to 'pending' during human review; trust stages.
        self.assertEqual(t(self._job(status="pending", stages="reviewer1")), "reviewer1")
        self.assertEqual(t(self._job(status="pending", stages="translator")), "translator")
        self.assertEqual(t(self._job(status="pending", stages="reviewer2")), "reviewer2")
        self.assertEqual(t(self._job(status="pending", stages="arbitrator")), "arbitration")
        self.assertEqual(t(self._job(status="pending", stages="completed")), "completed")
        self.assertEqual(t(self._job(status="completed", stages="completed")), "completed")

    def test_terminals_and_ai_phases(self):
        from apps.contentquo.services import ContentQuoService
        t = ContentQuoService.translate_status
        self.assertEqual(t(self._job(status="failed")), "failed")
        self.assertEqual(t(self._job(status="ai_failed")), "ai_failed")
        self.assertEqual(t(self._job(status="cancelled")), "cancelled")
        self.assertEqual(t(self._job(ai_processing_status="in-progress", current_step="Agent-1 processing")), "ai1_processing")
        self.assertEqual(t(self._job(ai_processing_status="in-progress", current_step="Agent-2 reviewing")), "ai2_processing")
        self.assertEqual(t(self._job(ai_processing_status="completed")), "ai_completed")
        self.assertEqual(t(self._job()), "pending")
