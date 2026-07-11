"""audible_s3 models — durable audit + idempotency records for the
Audible S3 exchange.

Two models:

- ``AudibleS3Object`` — one row per ingested source-object *version*. Anchors
  AC7 idempotency (the unique identity key) and points at the stored bytes.
- ``AudibleS3Delivery`` — one row per return-trip attempt (the 3 outputs
  uploaded to the outbound prefix), with per-file verification + the
  all-or-nothing outcome.

Neither model is soft-deleted: these are permanent audit rows (the file
itself lives in S3; this is MosAIQ's record of the transfer). Format
validation of the parsed fields lives in the ingest service
(``services/parsing.py``), not ``clean()`` — it's a write-path rule for the
ingest use-case, not an invariant every writer must satisfy.
"""

from __future__ import annotations

from django.db import models

from apps.common.identifiers import assign_uuid_if_missing

from apps.audible_s3.managers import AudibleS3ObjectQuerySet


class AudibleS3Object(models.Model):
    """A source XLIFF ingested from the Audible inbound prefix."""

    class State(models.TextChoices):
        PENDING = "pending", "Pending"      # row claimed, download not finished
        INGESTED = "ingested", "Ingested"   # bytes stored, ready to serve
        FAILED = "failed", "Failed"         # terminal download/parse failure

    # Opaque public id exposed to the consumer (the API's notion of "id").
    # BigAutoField PK stays internal so we never leak row counts / enable
    # enumeration on the external endpoint. Assigned in save().
    uuid = models.CharField(max_length=8, unique=True, editable=False)

    # --- S3 identity (idempotency key) --------------------------------- #
    bucket = models.CharField(max_length=255)
    s3_key = models.CharField(max_length=1024)
    etag = models.CharField(max_length=64)
    # Empty string (not NULL) when the bucket is unversioned, so the unique
    # constraint still dedupes re-deliveries of the same (key, etag).
    s3_version_id = models.CharField(max_length=1024, blank=True, default="")

    # --- Parsed from the filename -------------------------------------- #
    book_title = models.CharField(max_length=512, blank=True, default="")
    ulid = models.CharField(max_length=26, blank=True, default="")
    src_lang = models.CharField(max_length=16, blank=True, default="")
    trg_lang = models.CharField(max_length=16, blank=True, default="")
    # Path between the inbound prefix and the filename, preserved verbatim
    # for the same-subfolder return rule (AC3).
    subfolder = models.CharField(max_length=1024, blank=True, default="")
    filename = models.CharField(max_length=512)

    # --- Object metadata + stored bytes -------------------------------- #
    size = models.BigIntegerField(default=0)
    content_type = models.CharField(max_length=255, blank=True, default="")
    # default_storage name where the downloaded bytes live (the service
    # manages storage explicitly; empty until stored / on failure).
    stored_ref = models.CharField(max_length=1024, blank=True, default="")

    state = models.CharField(
        max_length=16, choices=State.choices, default=State.PENDING,
    )
    error_detail = models.JSONField(null=True, blank=True)

    # ApiKey key_id that triggered ingest (the HMAC principal isn't a User
    # row). Stored as a string to stay decoupled from mqm_audible_apis and
    # to survive key deletion.
    imported_by_key_id = models.CharField(max_length=128, blank=True, default="")

    downloaded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AudibleS3ObjectQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["bucket", "s3_key", "etag", "s3_version_id"],
                name="uniq_audible_obj_identity",
            ),
        ]
        indexes = [
            models.Index(fields=["bucket", "s3_key"]),
            models.Index(fields=["state"]),
        ]
        # ordering intentionally empty — never listed via the API (the list
        # endpoint reads S3, not these rows); order at the query site if ever
        # needed.

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"AudibleS3Object<{self.uuid}> s3://{self.bucket}/{self.s3_key} ({self.state})"


class AudibleS3Delivery(models.Model):
    """One return-trip attempt: 3 outputs uploaded to the outbound prefix."""

    class State(models.TextChoices):
        PENDING = "pending", "Pending"        # attempt started
        DELIVERED = "delivered", "Delivered"  # all 3 uploaded + verified
        PARTIAL = "partial", "Partial"        # some uploaded; rolled back
        FAILED = "failed", "Failed"           # nothing usable delivered

    audible_object = models.ForeignKey(
        AudibleS3Object,
        on_delete=models.CASCADE,  # a delivery can't outlive its source object
        related_name="deliveries",
    )

    corrected_key = models.CharField(max_length=1024, blank=True, default="")
    errors_key = models.CharField(max_length=1024, blank=True, default="")
    survey_key = models.CharField(max_length=1024, blank=True, default="")

    corrected_verified = models.BooleanField(default=False)
    errors_verified = models.BooleanField(default=False)
    survey_verified = models.BooleanField(default=False)

    state = models.CharField(
        max_length=16, choices=State.choices, default=State.PENDING,
    )
    error_detail = models.JSONField(null=True, blank=True)
    delivered_by_key_id = models.CharField(max_length=128, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["state"])]

    def __str__(self) -> str:
        return f"AudibleS3Delivery<{self.pk}> obj={self.audible_object_id} ({self.state})"
