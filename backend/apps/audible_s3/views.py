"""Thin HTTP layer for the audible_s3 endpoints.

Views parse + flag-check + scope-check (via permission) + call a service +
render. No boto3 calls, no DB query construction, no business logic. The
per-view exception handler renders typed ``AwsError`` into the envelope.
Swagger schema (drf-yasg) is declared per method so the surface shows under
``/api/swagger/`` with request/response shapes.
"""

from __future__ import annotations

from django.conf import settings
from django.http import FileResponse
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.mqm_audible_apis.models import ApiKey
from apps.mqm_audible_apis.throttling import ApiKeyRateThrottle

from apps.audible_s3.exceptions import (
    FeatureDisabled,
    ObjectNotFound,
    exception_handler,
)
from apps.audible_s3.models import AudibleS3Object
from apps.audible_s3.permissions import HasAudibleS3Scope
from apps.audible_s3.serializers import (
    AudibleS3ObjectSerializer,
    DeliveryListItemSerializer,
    IngestRequestSerializer,
    OutputsRequestSerializer,
)
from apps.audible_s3.services import health as health_service
from apps.audible_s3.services import ingest as ingest_service
from apps.audible_s3.services import s3_gateway as gateway
from apps.audible_s3.services.delivery import SLOTS, deliver_outputs

_TAGS = ["Audible S3"]

# HMAC headers the external consumer signs each request with (see
# apps.mqm_audible_apis.authentication.ApiKeyAuthentication).
_HMAC_HEADERS = [
    openapi.Parameter("X-API-Key", openapi.IN_HEADER, type=openapi.TYPE_STRING,
                      required=True, description="External API key id."),
    openapi.Parameter("X-Timestamp", openapi.IN_HEADER, type=openapi.TYPE_STRING,
                      required=True, description="Request timestamp."),
    openapi.Parameter("X-Signature", openapi.IN_HEADER, type=openapi.TYPE_STRING,
                      required=True, description="HMAC-SHA256 signature."),
    openapi.Parameter("X-Nonce", openapi.IN_HEADER, type=openapi.TYPE_STRING,
                      required=False, description="MAH-v1 replay nonce (32 hex chars)."),
]
_UUID_PARAM = openapi.Parameter(
    "uuid", openapi.IN_PATH, type=openapi.TYPE_STRING, required=True,
    description="Opaque ingest-record id.",
)
_ERROR_RESPONSE = openapi.Response(
    "Typed error envelope: {\"error\": {\"code\", \"message\", \"details?\"}}"
)


class _AudibleS3ViewMixin:
    permission_classes = [HasAudibleS3Scope]
    throttle_classes = [ApiKeyRateThrottle]

    def get_exception_handler(self):
        return exception_handler

    @staticmethod
    def _require_enabled() -> None:
        if not settings.AUDIBLE_S3_ENABLED:
            raise FeatureDisabled("Audible S3 integration is disabled.")

    @staticmethod
    def _key_id(request) -> str:
        return getattr(request.auth, "key_id", "") if isinstance(request.auth, ApiKey) else ""

    @staticmethod
    def _get_object(uuid: str, *, require_ingested: bool = False) -> AudibleS3Object:
        """Resolve an ingest record by its opaque id, or raise a typed 404.

        ``uuid`` is the ``id`` returned by ``POST /deliveries/ingest`` — an
        opaque 8-char string, NOT the consumer's job id. Replacing the bare
        ``get_object_or_404`` (contentless 404) with this gives the caller a
        typed envelope that says exactly what to send.
        """
        obj = AudibleS3Object.objects.filter(uuid=uuid).first()
        if obj is None:
            raise ObjectNotFound(
                f"No ingest record with id '{uuid}'. Call "
                f"POST /api/audible/s3/deliveries/ingest first and use the "
                f"returned 'id' (an opaque 8-char string), not a job id.",
                details={"id": uuid},
            )
        if require_ingested and obj.state != AudibleS3Object.State.INGESTED:
            raise ObjectNotFound(
                f"Object '{uuid}' is not ingested yet (state={obj.state}); "
                f"its content is unavailable until ingest completes.",
                details={"id": uuid, "state": obj.state},
            )
        return obj


class DeliveriesListView(_AudibleS3ViewMixin, APIView):
    """List inbound source files (prefix-scoped)."""

    @swagger_auto_schema(
        operation_id="audible_s3_list_deliveries",
        operation_description="List source files under the inbound prefix "
        "(prefix-scoped, never the bucket root). Returns parsed metadata per "
        "file; malformed filenames come back with name_valid=false.",
        manual_parameters=_HMAC_HEADERS,
        responses={200: openapi.Response("Deliveries", DeliveryListItemSerializer(many=True)),
                   503: _ERROR_RESPONSE},
        tags=_TAGS,
    )
    def get(self, request):
        self._require_enabled()
        files = gateway.list_deliveries()
        data = DeliveryListItemSerializer(files, many=True).data
        return Response(
            {
                "bucket": settings.AUDIBLE_AWS_BUCKET,
                "prefix": settings.AUDIBLE_AWS_INBOUND_PREFIX,
                "count": len(data),
                "files": data,
            }
        )


class IngestView(_AudibleS3ViewMixin, APIView):
    """Download + store one source object."""

    @swagger_auto_schema(
        operation_id="audible_s3_ingest",
        operation_description="Ingest a source object: GetObject (most-recent "
        "version), store the bytes, return the ingest record. Idempotent on "
        "(bucket, key, etag, version).",
        request_body=IngestRequestSerializer,
        manual_parameters=_HMAC_HEADERS,
        responses={200: AudibleS3ObjectSerializer, 400: _ERROR_RESPONSE,
                   403: _ERROR_RESPONSE, 502: _ERROR_RESPONSE},
        tags=_TAGS,
    )
    def post(self, request):
        self._require_enabled()
        payload = IngestRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        obj = ingest_service.ingest_key(
            key=payload.validated_data["key"], key_id=self._key_id(request)
        )
        return Response(AudibleS3ObjectSerializer(obj).data, status=status.HTTP_200_OK)


class ContentView(_AudibleS3ViewMixin, APIView):
    """Stream the stored source bytes."""

    @swagger_auto_schema(
        operation_id="audible_s3_content",
        operation_description="Stream the downloaded source bytes for an ingest "
        "record (binary, attachment).",
        manual_parameters=_HMAC_HEADERS + [_UUID_PARAM],
        responses={200: openapi.Response("Binary stream of the source file"),
                   404: _ERROR_RESPONSE},
        tags=_TAGS,
    )
    def get(self, request, uuid):
        self._require_enabled()
        obj = self._get_object(uuid, require_ingested=True)
        resp = FileResponse(
            ingest_service.open_stored(obj),
            content_type=obj.content_type or "application/octet-stream",
        )
        resp["Content-Disposition"] = f'attachment; filename="{obj.filename}"'
        return resp


class OutputsView(_AudibleS3ViewMixin, APIView):
    """Deliver the 3 output files to the outbound prefix."""

    @swagger_auto_schema(
        operation_id="audible_s3_outputs",
        operation_description="Upload the 3 deliverables to the outbound prefix "
        "using the same subfolder + source filename for the corrected .xlf "
        "(errors/survey use the configured suffixes). HeadObject-verified; "
        "all-or-nothing (any failure rolls back this attempt's writes).",
        manual_parameters=_HMAC_HEADERS + [
            _UUID_PARAM,
            openapi.Parameter("corrected", openapi.IN_FORM, type=openapi.TYPE_FILE,
                              required=True, description="Corrected .xlf."),
            openapi.Parameter("errors", openapi.IN_FORM, type=openapi.TYPE_FILE,
                              required=True, description="Errors .xlsx."),
            openapi.Parameter("survey", openapi.IN_FORM, type=openapi.TYPE_FILE,
                              required=True, description="Survey .xlsx."),
        ],
        consumes=["multipart/form-data"],
        responses={200: openapi.Response("Per-file delivery result"),
                   400: _ERROR_RESPONSE, 409: _ERROR_RESPONSE, 502: _ERROR_RESPONSE},
        tags=_TAGS,
    )
    def post(self, request, uuid):
        self._require_enabled()
        obj = self._get_object(uuid)
        payload = OutputsRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        files = {slot: payload.validated_data[slot] for slot in SLOTS}
        delivery, results = deliver_outputs(
            obj=obj, files=files, key_id=self._key_id(request)
        )
        return Response(
            {"object_id": obj.uuid, "state": delivery.state, "outputs": results},
            status=status.HTTP_200_OK,
        )


class HealthView(_AudibleS3ViewMixin, APIView):
    """Diagnostic: creds / bucket / KMS reachability."""

    @swagger_auto_schema(
        operation_id="audible_s3_health",
        operation_description="Diagnostic booleans: credentials (AssumeRole) "
        "resolve, bucket reachable, KMS usable. Never returns credentials.",
        manual_parameters=_HMAC_HEADERS,
        responses={200: openapi.Response(
            "Health", examples={"application/json": {"credentials": True, "bucket": True, "kms": True}}
        )},
        tags=_TAGS,
    )
    def get(self, request):
        return Response(health_service.check())
