"""Serializers for the audible_s3 endpoints — wire format only.

No persistence side effects, no business invariants (those live in the
services / model). Request serializers validate API-shape; response
serializers shape the payload.
"""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from apps.audible_s3.models import AudibleS3Object
from apps.audible_s3.services.delivery import SLOTS


class ParsedNameSerializer(serializers.Serializer):
    book_title = serializers.CharField()
    ulid = serializers.CharField()
    src_lang = serializers.CharField()
    trg_lang = serializers.CharField()


class DeliveryListItemSerializer(serializers.Serializer):
    """One entry in GET /deliveries (shapes a gateway dict, not a model)."""

    key = serializers.CharField()
    name_valid = serializers.BooleanField()
    parsed = ParsedNameSerializer(allow_null=True)
    size = serializers.IntegerField()
    etag = serializers.CharField()
    last_modified = serializers.DateTimeField()


class IngestRequestSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=1024)


class OutputsRequestSerializer(serializers.Serializer):
    """The 3 deliverables. Bytes are transported as-is; we only cap size."""

    corrected = serializers.FileField()
    errors = serializers.FileField()
    survey = serializers.FileField()

    def validate(self, attrs):
        cap = settings.AUDIBLE_S3_MAX_FILE_SIZE_MB * 1024 * 1024
        for slot in SLOTS:
            f = attrs.get(slot)
            if f is not None and f.size > cap:
                raise serializers.ValidationError(
                    {slot: f"Exceeds the {settings.AUDIBLE_S3_MAX_FILE_SIZE_MB} MB cap."}
                )
        return attrs


class AudibleS3ObjectSerializer(serializers.ModelSerializer):
    """Ingest record returned to the consumer. ``id`` is the opaque uuid."""

    id = serializers.CharField(source="uuid", read_only=True)
    key = serializers.CharField(source="s3_key", read_only=True)
    parsed = serializers.SerializerMethodField()

    class Meta:
        model = AudibleS3Object
        fields = [
            "id", "key", "parsed", "size", "etag",
            "state", "content_type", "downloaded_at",
        ]

    def get_parsed(self, obj) -> dict:
        return {
            "book_title": obj.book_title,
            "ulid": obj.ulid,
            "src_lang": obj.src_lang,
            "trg_lang": obj.trg_lang,
        }
