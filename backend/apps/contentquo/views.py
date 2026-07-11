"""
Views for the ContentQuo public API.

ContentQuo's backend is the *client*; M-LQA exposes this token-authenticated
API (upload segments -> start review -> poll status -> download MQM output),
plus a signed outbound webhook on terminal state.

Views are thin HTTP adapters — every bit of orchestration lives in
``apps.contentquo.services.ContentQuoService`` (django-layering). Each
endpoint is ``@swagger_auto_schema``-decorated under the
``"ContentQuo (Public API)"`` tag so it renders at ``/api/swagger/``.
"""
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status as http_status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django.http import FileResponse, Http404

from apps.mqm_audible_apis.throttling import ApiKeyRateThrottle

from .auth import ContentQuoJWTAuthentication
from .models import ContentQuoReview
from .permissions import HasContentQuoRead, HasContentQuoWrite
from .serializers import (
    ReviewStartRequestSerializer,
    UploadJsonFileRequestSerializer,
    error_response,
)
from .services import SYSTEM_USER_EMAIL, ContentQuoError, ContentQuoService

SWAGGER_TAG = "ContentQuo (Public API)"


class ContentQuoHealthView(APIView):
    """Unauthenticated liveness probe for the ContentQuo API surface."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_id="contentquo_health",
        operation_summary="Liveness probe",
        responses={200: openapi.Response("OK", examples={"application/json": {"status": "ok", "app": "contentquo"}})},
        tags=[SWAGGER_TAG],
        security=[],
    )
    def get(self, request):
        return Response({"status": "ok", "app": "contentquo"})


def _system_user_or_500(request):
    """Resolve the system user or return a 500 error_response (None on success)."""
    from django.contrib.auth import get_user_model

    try:
        return ContentQuoService.system_user(), None
    except get_user_model().DoesNotExist:
        return None, error_response(
            "INTERNAL_ERROR",
            "ContentQuo system user not provisioned. Run migrations.",
            http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            request=request,
        )


class UploadJsonFileView(APIView):
    """``POST /api/contentquo/upload-json-file/`` — ingest a segment array."""

    authentication_classes = [ContentQuoJWTAuthentication]
    permission_classes = [HasContentQuoWrite]
    throttle_classes = [ApiKeyRateThrottle]
    parser_classes = [JSONParser]

    @swagger_auto_schema(
        operation_id="contentquo_upload_json_file",
        operation_summary="Upload a ContentQuo segment array",
        operation_description=(
            "Ingest an inline `segments` array for a pre-provisioned tenant "
            "(`tms_client_id` / `tms_project_id`). The segments are serialized "
            "into a batch file and validated; `is_context_segment` rows are "
            "excluded from scoring. Returns a string `file_upload_id` to pass "
            "to `/review/start/`. Requires the `contentquo:write` scope."
        ),
        request_body=UploadJsonFileRequestSerializer,
        responses={
            201: openapi.Response(
                description="Accepted",
                examples={"application/json": {
                    "file_upload_id": "Kx7aB2nQ", "status": "accepted", "segment_count": 2,
                }},
            ),
            400: "INVALID_REQUEST_BODY / EMPTY_SEGMENTS / FILE_PARSE_FAILED",
            401: "INVALID_TOKEN", 403: "INSUFFICIENT_SCOPE",
            404: "UNKNOWN_TMS_CLIENT_ID / UNKNOWN_TMS_PROJECT_ID",
            409: "PROJECT_CLIENT_MISMATCH",
        },
        tags=[SWAGGER_TAG],
    )
    def post(self, request):
        ser = UploadJsonFileRequestSerializer(data=request.data)
        if not ser.is_valid():
            return error_response(
                "INVALID_REQUEST_BODY", "Request body failed validation.",
                http_status.HTTP_400_BAD_REQUEST, request=request, details=ser.errors,
            )
        user, err = _system_user_or_500(request)
        if err:
            return err
        try:
            upload = ContentQuoService.create_upload(validated=ser.validated_data, user=user)
        except ContentQuoError as exc:
            return error_response(exc.code, exc.message, exc.status_code, request=request, details=exc.details)
        return Response(
            {"file_upload_id": upload.uuid, "status": "accepted", "segment_count": upload.segment_count},
            status=http_status.HTTP_201_CREATED,
        )


class ReviewStartView(APIView):
    """``POST /api/contentquo/review/start/`` — create + kick off an LQA review."""

    authentication_classes = [ContentQuoJWTAuthentication]
    permission_classes = [HasContentQuoWrite]
    throttle_classes = [ApiKeyRateThrottle]
    parser_classes = [JSONParser]

    @swagger_auto_schema(
        operation_id="contentquo_review_start",
        operation_summary="Start an LQA review for an uploaded batch",
        operation_description=(
            "Create an LQA job for a prior `file_upload_id` and kick off AI "
            "processing. AI models default server-side. Human review stages run "
            "iff linguists are assigned internally. `callback_url`/`webhook_secret` "
            "are optional here — they inherit from the upload when omitted. "
            "Returns a string `job_id`. Requires the `contentquo:write` scope."
        ),
        request_body=ReviewStartRequestSerializer,
        responses={
            201: openapi.Response(
                description="Review started",
                examples={"application/json": {"job_id": "Qw9pZx2L", "status": "pending"}},
            ),
            400: "INVALID_REQUEST_BODY",
            401: "INVALID_TOKEN", 403: "INSUFFICIENT_SCOPE",
            404: "UNKNOWN_FILE_UPLOAD_ID / UNKNOWN_TMS_* / UNKNOWN_OR_WRONG_QUALITY_FRAMEWORK",
            409: "PROJECT_CLIENT_MISMATCH",
        },
        tags=[SWAGGER_TAG],
    )
    def post(self, request):
        ser = ReviewStartRequestSerializer(data=request.data)
        if not ser.is_valid():
            return error_response(
                "INVALID_REQUEST_BODY", "Request body failed validation.",
                http_status.HTTP_400_BAD_REQUEST, request=request, details=ser.errors,
            )
        user, err = _system_user_or_500(request)
        if err:
            return err
        try:
            review = ContentQuoService.create_review_job(validated=ser.validated_data, user=user)
        except ContentQuoError as exc:
            return error_response(exc.code, exc.message, exc.status_code, request=request, details=exc.details)
        review.job.refresh_from_db()
        return Response(
            {"job_id": review.uuid, "status": ContentQuoService.translate_status(review.job)},
            status=http_status.HTTP_201_CREATED,
        )


class JobStatusView(APIView):
    """``GET /api/contentquo/jobs/{job_id}/status/`` — poll review status."""

    authentication_classes = [ContentQuoJWTAuthentication]
    permission_classes = [HasContentQuoRead]
    throttle_classes = [ApiKeyRateThrottle]

    @swagger_auto_schema(
        operation_id="contentquo_job_status",
        operation_summary="Poll a ContentQuo review's status",
        operation_description=(
            "Returns the current status (full enum: pending, running, "
            "ai1_processing, ai2_processing, ai_completed, reviewer1, translator, "
            "reviewer2, arbitration, completed, failed, ai_failed, cancelled, "
            "paused). `output_file_id` is non-null once completed. Requires the "
            "`contentquo:read` scope."
        ),
        manual_parameters=[openapi.Parameter(
            "job_id", openapi.IN_PATH, description="The job_id from /review/start/.",
            type=openapi.TYPE_STRING, required=True,
        )],
        responses={
            200: openapi.Response(
                description="Status",
                examples={"application/json": {
                    "job_id": "Qw9pZx2L", "status": "ai1_processing",
                    "progress": None, "output_file_id": None,
                }},
            ),
            401: "INVALID_TOKEN", 403: "INSUFFICIENT_SCOPE", 404: "UNKNOWN_JOB_ID",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request, job_id: str):
        review = (
            ContentQuoReview.objects.select_related("job", "job__user", "output_file")
            .filter(uuid=job_id)
            .first()
        )
        job = getattr(review, "job", None) if review else None
        if review is None or job is None or (job.user and job.user.email != SYSTEM_USER_EMAIL):
            return error_response(
                "UNKNOWN_JOB_ID", f"No ContentQuo review for job_id={job_id!r}.",
                http_status.HTTP_404_NOT_FOUND, request=request,
            )
        return Response({
            "job_id": review.uuid,
            "status": ContentQuoService.translate_status(job),
            "progress": None,  # best-effort; Celery task-meta progress is a follow-up
            "output_file_id": review.output_file.uuid if review.output_file else None,
        })


class OutputFileView(APIView):
    """``GET /api/contentquo/output-file/{output_file_id}/`` — download MQM JSON."""

    authentication_classes = [ContentQuoJWTAuthentication]
    permission_classes = [HasContentQuoRead]
    throttle_classes = [ApiKeyRateThrottle]

    @swagger_auto_schema(
        operation_id="contentquo_output_file",
        operation_summary="Download the MQM-scored output JSON",
        operation_description=(
            "Streams the output JSON (MQM cards: source, target, suggestion, "
            "issues[category, severity, comment]) for a completed review. "
            "404 until the review is completed. Requires the `contentquo:read` scope."
        ),
        manual_parameters=[openapi.Parameter(
            "output_file_id", openapi.IN_PATH,
            description="The output_file_id from the completion callback / status.",
            type=openapi.TYPE_STRING, required=True,
        )],
        responses={
            200: "Output JSON (application/json)",
            401: "INVALID_TOKEN", 403: "INSUFFICIENT_SCOPE",
            404: "UNKNOWN_OR_UNAVAILABLE_OUTPUT_FILE",
        },
        tags=[SWAGGER_TAG],
    )
    def get(self, request, output_file_id: str):
        review = (
            ContentQuoReview.objects.select_related("output_file", "job", "job__user")
            .filter(output_file__uuid=output_file_id)
            .first()
        )
        not_available = error_response(
            "UNKNOWN_OR_UNAVAILABLE_OUTPUT_FILE",
            f"No available ContentQuo output file for id={output_file_id!r}.",
            http_status.HTTP_404_NOT_FOUND, request=request,
        )
        if review is None or review.output_file is None or not review.output_file.file_source:
            return not_available
        job = review.job
        if job and job.user and job.user.email != SYSTEM_USER_EMAIL:
            return not_available
        try:
            handle = review.output_file.file_source.open("rb")
        except (FileNotFoundError, IOError, Http404):
            return not_available
        return FileResponse(handle, content_type="application/json")
