"""
Models owned by the ContentQuo integration.

Three models back the ContentQuo flow (ContentQuo's backend -> M-LQA):

- ``ContentQuoUpload``  — one row per ``POST /upload-json-file/``. Binds the
  synthesized batch ``FileUpload`` to the resolved tenant and stores the
  per-upload callback target + (encrypted) webhook secret. Its ``uuid`` is the
  public ``file_upload_id``.
- ``ContentQuoReview``  — one row per ``POST /review/start/``: the job config.
  Links to the internal ``Job`` and (once terminal) the output ``FileUpload``.
  Its ``uuid`` is the public ``job_id`` ContentQuo polls.
- ``WebhookDelivery``   — append-only audit of outbound callbacks
  (idempotency + retry + replay).

Public identifiers use the house 8-char base62 ``uuid`` pattern
(``apps.common.identifiers``) — the same string-id format M-Editor exposes as
``jobId`` — so every id on the ContentQuo wire is a string (ADR-0001 Q8).

Soft-delete mirrors the rest of the codebase: ``is_deleted`` / ``deleted_at``
fields + ``SoftDeleteManager`` / ``AllObjectsManager`` (there is no
``SoftDeleteModel`` base class). ``WebhookDelivery`` is a plain append-only
audit table (no soft-delete).

Webhook secrets are Fernet-encrypted at rest (mirrors ``ApiKey.set_secret`` /
``ApiKey.secret`` in ``apps.mqm_audible_apis``). All outbound signing uses
``ContentQuoReview.webhook_secret`` (the review's effective secret);
``ContentQuoUpload.webhook_secret`` is only the default copied at review/start.
"""
from django.db import models

from apps.common.cipher import decrypt_string, encrypt_string
from apps.common.identifiers import assign_uuid_if_missing
from apps.common.managers import AllObjectsManager, SoftDeleteManager


class _WebhookSecretMixin:
    """Shared Fernet encrypt/decrypt helpers for the per-target webhook secret."""

    def set_webhook_secret(self, plaintext: str) -> None:
        self.webhook_secret = encrypt_string(plaintext) if plaintext else ""

    @property
    def webhook_secret_plain(self):
        return decrypt_string(self.webhook_secret) if self.webhook_secret else None


class ContentQuoUpload(_WebhookSecretMixin, models.Model):
    uuid = models.CharField(
        max_length=8, unique=True, db_index=True, null=True, blank=True, editable=False,
        help_text="Public 8-char id returned to ContentQuo as file_upload_id.",
    )
    file_upload = models.ForeignKey(
        "lqa.FileUpload", on_delete=models.CASCADE, related_name="contentquo_uploads",
    )
    client = models.ForeignKey(
        "clients.Client", on_delete=models.PROTECT, null=True, related_name="contentquo_uploads",
    )
    project = models.ForeignKey(
        "projects.Project", on_delete=models.PROTECT, null=True, related_name="contentquo_uploads",
    )
    source_language = models.ForeignKey(
        "languages.Language", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    target_language = models.ForeignKey(
        "languages.Language", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    callback_url = models.URLField(max_length=1024)
    webhook_secret = models.TextField(
        blank=True, default="",
        help_text="Fernet-encrypted webhook secret. Set via set_webhook_secret().",
    )
    segment_count = models.IntegerField(default=0)
    metadata = models.JSONField(default=dict, blank=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        db_table = "contentquo_upload"
        ordering = ["-created_at"]

    def __str__(self):
        return f"ContentQuoUpload({self.uuid})"

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)


class ContentQuoReview(_WebhookSecretMixin, models.Model):
    uuid = models.CharField(
        max_length=8, unique=True, db_index=True, null=True, blank=True, editable=False,
        help_text="Public 8-char id returned to ContentQuo as job_id.",
    )
    upload = models.ForeignKey(
        ContentQuoUpload, on_delete=models.CASCADE, related_name="reviews",
    )
    job = models.ForeignKey(
        "jobs.Job", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="contentquo_reviews",
    )
    callback_url = models.URLField(max_length=1024)
    webhook_secret = models.TextField(
        blank=True, default="",
        help_text="Fernet-encrypted. The effective secret used for ALL outbound signing.",
    )
    review_instructions = models.TextField(blank=True, default="")
    output_file = models.ForeignKey(
        "lqa.FileUpload", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="contentquo_outputs",
    )
    last_status = models.CharField(max_length=32, blank=True, default="")
    terminal_at = models.DateTimeField(null=True, blank=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        db_table = "contentquo_review"
        ordering = ["-created_at"]

    def __str__(self):
        return f"ContentQuoReview({self.uuid})"

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)


class WebhookDelivery(models.Model):
    EVENT_COMPLETED = "review.completed"
    EVENT_FAILED = "review.failed"
    EVENT_STOPPED = "review.stopped"

    STATUS_PENDING = "pending"
    STATUS_DELIVERED = "delivered"
    STATUS_FAILED = "failed"

    uuid = models.CharField(
        max_length=8, unique=True, db_index=True, null=True, blank=True, editable=False,
    )
    review = models.ForeignKey(
        ContentQuoReview, on_delete=models.CASCADE, related_name="deliveries",
    )
    event_type = models.CharField(max_length=32)
    url = models.URLField(max_length=1024)
    request_body = models.JSONField(default=dict)
    signature = models.CharField(max_length=256, blank=True, default="")
    attempt = models.IntegerField(default=0)
    status = models.CharField(max_length=16, default=STATUS_PENDING)
    response_code = models.IntegerField(null=True, blank=True)
    response_body = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "contentquo_webhook_delivery"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["review", "event_type", "status"],
                name="cq_wh_review_event_status",
            ),
        ]

    def __str__(self):
        return f"WebhookDelivery({self.uuid}, {self.event_type}, {self.status})"

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)
