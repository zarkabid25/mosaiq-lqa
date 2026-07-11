"""
Tests for ContentQuo outbound webhooks (Phase 7): signing round-trip, signed
delivery + idempotency, and the terminal-state Job signal firing finalize.

Run: ./Virtualenv/bin/python manage.py test apps.contentquo.tests.test_webhooks
"""
import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from rest_framework.test import APITestCase

from apps.contentquo.models import ContentQuoReview, ContentQuoUpload, WebhookDelivery
from apps.contentquo.services import SYSTEM_USER_EMAIL
from apps.contentquo.tasks import deliver_review_event_once
from apps.contentquo.webhooks import sign_callback, verify_callback
from apps.jobs.models import Job
from apps.lqa.models import FileUpload

User = get_user_model()
CALLBACK_URL = "https://cq.example/callbacks/lqa"


def _mock_response(status_code=200, text="ok"):
    m = mock.Mock()
    m.status_code = status_code
    m.text = text
    m.raise_for_status = mock.Mock()
    return m


class SignVerifyTests(APITestCase):
    def test_sign_and_verify_roundtrip(self):
        secret = "shh-per-job-secret"
        body = json.dumps({"event": "review.completed"}).encode("utf-8")
        headers = sign_callback(secret, method="POST", url=CALLBACK_URL, body_bytes=body)
        self.assertIn("X-CQ-Signature", headers)
        self.assertTrue(
            verify_callback(secret, method="POST", url=CALLBACK_URL, body_bytes=body, headers=headers)
        )

    def test_verify_fails_with_wrong_secret(self):
        body = b'{"event":"review.completed"}'
        headers = sign_callback("right", method="POST", url=CALLBACK_URL, body_bytes=body)
        self.assertFalse(
            verify_callback("wrong", method="POST", url=CALLBACK_URL, body_bytes=body, headers=headers)
        )

    def test_verify_fails_on_tampered_body(self):
        body = b'{"event":"review.completed"}'
        headers = sign_callback("s", method="POST", url=CALLBACK_URL, body_bytes=body)
        self.assertFalse(
            verify_callback("s", method="POST", url=CALLBACK_URL, body_bytes=b'{"event":"tampered"}', headers=headers)
        )


class WebhookDeliveryTests(APITestCase):
    def setUp(self):
        self.system_user = User.objects.get(email=SYSTEM_USER_EMAIL)
        fu = FileUpload.objects.create(
            file_name="batch.json",
            file_source=ContentFile(b"{}", name="batch.json"),
            created_by=self.system_user,
            parse_status="validated",
        )
        self.upload = ContentQuoUpload.objects.create(
            file_upload=fu, callback_url=CALLBACK_URL, segment_count=1
        )
        self.upload.set_webhook_secret("shh")
        self.upload.save()
        self.review = ContentQuoReview.objects.create(upload=self.upload, callback_url=CALLBACK_URL)
        self.review.set_webhook_secret("shh")
        self.review.save()

    @mock.patch("apps.contentquo.tasks.requests.post")
    def test_deliver_success_records_delivered(self, mock_post):
        mock_post.return_value = _mock_response(200)
        deliver_review_event_once(str(self.review.uuid), WebhookDelivery.EVENT_COMPLETED)

        mock_post.assert_called_once()
        # Signed headers were attached.
        _, kwargs = mock_post.call_args
        self.assertIn("X-CQ-Signature", kwargs["headers"])
        delivery = WebhookDelivery.objects.get(review=self.review, event_type=WebhookDelivery.EVENT_COMPLETED)
        self.assertEqual(delivery.status, WebhookDelivery.STATUS_DELIVERED)
        self.assertIsNotNone(delivery.delivered_at)
        self.assertEqual(delivery.response_code, 200)

    @mock.patch("apps.contentquo.tasks.requests.post")
    def test_deliver_idempotent_skips_already_delivered(self, mock_post):
        WebhookDelivery.objects.create(
            review=self.review,
            event_type=WebhookDelivery.EVENT_COMPLETED,
            url=CALLBACK_URL,
            request_body={},
            status=WebhookDelivery.STATUS_DELIVERED,
        )
        deliver_review_event_once(str(self.review.uuid), WebhookDelivery.EVENT_COMPLETED)
        mock_post.assert_not_called()
        self.assertEqual(
            WebhookDelivery.objects.filter(
                review=self.review, event_type=WebhookDelivery.EVENT_COMPLETED
            ).count(),
            1,
        )


class TerminalSignalTests(APITestCase):
    def setUp(self):
        self.system_user = User.objects.get(email=SYSTEM_USER_EMAIL)
        self.fu = FileUpload.objects.create(
            file_name="batch.json",
            file_source=ContentFile(b"{}", name="batch.json"),
            created_by=self.system_user,
            parse_status="validated",
        )
        self.upload = ContentQuoUpload.objects.create(
            file_upload=self.fu, callback_url=CALLBACK_URL, segment_count=1
        )
        self.upload.set_webhook_secret("shh")
        self.upload.save()
        self.job = Job.objects.create(
            name="contentquo-signal-test", user=self.system_user, file_upload=self.fu, status="pending"
        )
        self.review = ContentQuoReview.objects.create(
            upload=self.upload, job=self.job, callback_url=CALLBACK_URL
        )
        self.review.set_webhook_secret("shh")
        self.review.save()

    @mock.patch("apps.contentquo.tasks.deliver_review_event.delay")
    def test_completed_transition_finalizes_and_enqueues(self, mock_delay):
        with self.captureOnCommitCallbacks(execute=True):
            self.job.status = "completed"
            self.job.save()

        self.review.refresh_from_db()
        self.assertIsNotNone(self.review.terminal_at)
        self.assertIsNotNone(self.review.output_file)  # output assembled
        mock_delay.assert_called_once_with(str(self.review.uuid), WebhookDelivery.EVENT_COMPLETED)

    @mock.patch("apps.contentquo.tasks.deliver_review_event.delay")
    def test_failed_transition_enqueues_failed_event(self, mock_delay):
        with self.captureOnCommitCallbacks(execute=True):
            self.job.status = "ai_failed"
            self.job.save()

        self.review.refresh_from_db()
        self.assertIsNotNone(self.review.terminal_at)
        mock_delay.assert_called_once_with(str(self.review.uuid), WebhookDelivery.EVENT_FAILED)

    @mock.patch("apps.contentquo.tasks.deliver_review_event.delay")
    def test_non_terminal_save_does_not_fire(self, mock_delay):
        with self.captureOnCommitCallbacks(execute=True):
            self.job.status = "running"
            self.job.save()
        mock_delay.assert_not_called()

    @mock.patch("apps.contentquo.tasks.deliver_review_event.delay")
    def test_terminal_is_idempotent(self, mock_delay):
        with self.captureOnCommitCallbacks(execute=True):
            self.job.status = "completed"
            self.job.save()
            self.job.save()  # second terminal save must NOT re-fire (terminal_at guard)
        self.assertEqual(mock_delay.call_count, 1)

    @mock.patch("apps.contentquo.tasks.deliver_review_event.delay")
    def test_human_review_completion_fires_even_when_status_pending(self, mock_delay):
        # Human-review completion path: the word-count signal can hold status at
        # 'pending' while stages='completed'. The terminal signal must still fire.
        with self.captureOnCommitCallbacks(execute=True):
            self.job.status = "pending"
            self.job.stages = "completed"
            self.job.save()
        self.review.refresh_from_db()
        self.assertIsNotNone(self.review.terminal_at)
        self.assertIsNotNone(self.review.output_file)
        mock_delay.assert_called_once_with(str(self.review.uuid), WebhookDelivery.EVENT_COMPLETED)
