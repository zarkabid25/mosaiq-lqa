"""
Request/response serializers + the shared error envelope for the ContentQuo
public API.

The error envelope mirrors the M-Editor sibling (``apps.mqm_editor`` —
``{code, message, details, requestId}``) so the two public-API families look
identical to integrators. ``requestId`` is read from the request if
``StandardResponseMiddleware`` populated it.

All identifiers on the wire are strings (ADR-0001 Q8); non-ID scalars
(``segment_count``, ``expires_in``) stay numeric.
"""
from __future__ import annotations

from typing import Any, Optional

from rest_framework import serializers
from rest_framework.response import Response


# ---------------------------------------------------------------------------
# Error envelope (shared by every ContentQuo endpoint)
# ---------------------------------------------------------------------------


def error_response(
    code: str,
    message: str,
    status_code: int,
    request: Any = None,
    details: Optional[dict] = None,
) -> Response:
    """Canonical ContentQuo error body. Mirrors ``apps.mqm_editor`` §7."""
    return Response(
        {
            "code": code,
            "message": message,
            "details": details,
            "requestId": _request_id(request),
        },
        status=status_code,
    )


def _request_id(request: Any) -> Optional[str]:
    if request is None:
        return None
    meta = getattr(request, "META", None) or {}
    return (
        meta.get("HTTP_X_REQUEST_ID")
        or meta.get("X-Request-ID")
        or getattr(request, "request_id", None)
    )


# ---------------------------------------------------------------------------
# Auth (POST /auth/token/)
# ---------------------------------------------------------------------------


class TokenObtainRequestSerializer(serializers.Serializer):
    """Body for the token-exchange endpoint: issued key + secret."""

    key = serializers.CharField(help_text="Public key_id issued to ContentQuo.")
    secret = serializers.CharField(
        trim_whitespace=False,
        help_text="The secret paired with the key (shown once at issuance).",
    )


# ---------------------------------------------------------------------------
# Ingest (POST /upload-json-file/)
# ---------------------------------------------------------------------------


class SegmentSerializer(serializers.Serializer):
    """One ContentQuo segment. (Proposed contract — confirm with ContentQuo.)"""

    segmentSig = serializers.CharField(help_text="Unique-within-batch segment id (echoed in output).")
    source = serializers.CharField(help_text="Source text.")
    target = serializers.CharField(allow_blank=True, help_text="Target (translated) text.")
    is_context_segment = serializers.BooleanField(
        required=False, default=False,
        help_text="Context-only segment: not scored, not emitted (interim).",
    )
    filepath = serializers.CharField(
        required=False, allow_blank=True, default="",
        help_text="Optional source filepath (accepted; not used downstream in v1).",
    )


class UploadJsonFileRequestSerializer(serializers.Serializer):
    """Body for POST /upload-json-file/. All IDs are strings."""

    tms_client_id = serializers.CharField()
    tms_project_id = serializers.CharField()
    source_language = serializers.CharField()
    target_language = serializers.CharField()
    callback_url = serializers.URLField(max_length=1024)
    webhook_secret = serializers.CharField(trim_whitespace=False)
    metadata = serializers.JSONField(required=False, default=dict)
    # allow_empty so an empty batch is rejected by the service with the
    # specific EMPTY_SEGMENTS code rather than a generic body error.
    segments = SegmentSerializer(many=True, allow_empty=True)

    def validate_segments(self, value):
        sigs = [s["segmentSig"] for s in value]
        if len(sigs) != len(set(sigs)):
            raise serializers.ValidationError("segmentSig values must be unique within the batch.")
        return value


# ---------------------------------------------------------------------------
# Review start (POST /review/start/)
# ---------------------------------------------------------------------------


class ReviewStartRequestSerializer(serializers.Serializer):
    """Body for POST /review/start/. callback_url/webhook_secret are optional —
    they inherit from the upload when absent (a deliberate relaxation of the
    agreed diagram, which passes both; confirm with ContentQuo)."""

    file_upload_id = serializers.CharField()
    tms_client_id = serializers.CharField()
    tms_project_id = serializers.CharField()
    callback_url = serializers.URLField(max_length=1024, required=False, allow_blank=True)
    webhook_secret = serializers.CharField(trim_whitespace=False, required=False, allow_blank=True)
    review_instructions = serializers.CharField(required=False, allow_blank=True, default="")
    quality_framework_id = serializers.CharField(required=False, allow_blank=True)
    ai_model_1 = serializers.CharField(required=False, allow_blank=True)
    ai_model_2 = serializers.CharField(required=False, allow_blank=True)
    ai_batch_size = serializers.IntegerField(required=False, min_value=1)
