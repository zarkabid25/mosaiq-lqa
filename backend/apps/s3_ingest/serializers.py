"""DRF serializers for the s3_ingest endpoints.

Request serializers validate shape only — actual business rules
(bucket-name format, key validation, etc.) belong in the services
layer.
"""

from __future__ import annotations

from rest_framework import serializers


class S3ListRequestSerializer(serializers.Serializer):
    bucket_url = serializers.CharField(max_length=2048)
    region = serializers.CharField(
        max_length=32, required=False, allow_blank=True
    )


class S3ListFileSerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    size = serializers.IntegerField()
    modified = serializers.DateTimeField()


class S3ListResponseSerializer(serializers.Serializer):
    bucket = serializers.CharField()
    prefix = serializers.CharField(allow_blank=True)
    files = S3ListFileSerializer(many=True)


class S3ImportRequestSerializer(serializers.Serializer):
    bucket = serializers.CharField(max_length=255)
    region = serializers.CharField(
        max_length=32, required=False, allow_blank=True
    )
    keys = serializers.ListField(
        # CharField with no upstream max here — AWS keys can be up to
        # 1024 bytes; the per-object validation lives in the service.
        child=serializers.CharField(),
        min_length=1,
        max_length=100,
    )


class S3ImportEntrySerializer(serializers.Serializer):
    key = serializers.CharField()
    status = serializers.ChoiceField(
        choices=["queued", "deduped", "rejected"]
    )
    file_upload_id = serializers.IntegerField(required=False)
    error = serializers.DictField(required=False)


class S3ImportResponseSerializer(serializers.Serializer):
    imports = S3ImportEntrySerializer(many=True)


class S3ImportStatusResponseSerializer(serializers.Serializer):
    file_upload_id = serializers.IntegerField()
    parse_status = serializers.ChoiceField(
        choices=["pending", "validated", "parsed", "failed"]
    )
    error = serializers.DictField(allow_null=True)
