"""Thin HTTP layer for the s3_ingest endpoints.

Rule: views parse + permission-check + flag-check + call service + render.
No business logic, no DB writes other than what the service does, no
boto3 calls.

The custom DRF exception handler at
``apps.s3_ingest.exceptions.exception_handler`` renders our typed
exceptions into the ``{"error": {"code", "message"}}`` envelope; it is
wired per-view via ``get_exception_handler`` so the rest of the project
keeps its existing handler unchanged.
"""

from __future__ import annotations

from typing import Optional

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.lqa.models import FileUpload
from apps.projects.models import Project
from apps.s3_ingest.exceptions import FeatureDisabled, exception_handler
from apps.s3_ingest.permissions import (
    ProjectAccessPermission,
    accessible_projects,
)
from apps.s3_ingest.serializers import (
    S3ImportRequestSerializer,
    S3ImportResponseSerializer,
    S3ImportStatusResponseSerializer,
    S3ListRequestSerializer,
    S3ListResponseSerializer,
)
from apps.s3_ingest.services import ingest, s3_client
from apps.s3_ingest.services.url_parser import parse_bucket_url


class _S3IngestViewMixin:
    """Shared bits across all three endpoints.

    - Custom exception handler so typed S3IngestError subclasses render
      into the structured envelope.
    - Feature flag check helper — both write endpoints gate on
      ``S3_INGEST_ENABLED``.
    """

    permission_classes = [IsAuthenticated, ProjectAccessPermission]

    def get_exception_handler(self):
        return exception_handler

    @staticmethod
    def _require_feature_enabled() -> None:
        if not settings.S3_INGEST_ENABLED:
            raise FeatureDisabled("S3 ingestion is currently disabled.")

    @staticmethod
    def _get_accessible_project(request, project_id: int) -> Project:
        return get_object_or_404(
            accessible_projects(request.user), id=project_id
        )


class S3ListView(_S3IngestViewMixin, APIView):
    """POST /api/projects/<project_id>/s3/list/

    Resolves the pasted URL into ``(bucket, prefix, region)`` and returns
    the matching supported objects. The request body's optional
    ``region`` field overrides the URL's region if both are present.
    """

    def post(self, request, project_id: int):
        self._require_feature_enabled()
        # ProjectAccessPermission already ran ``.filter(id=project_id)
        # .exists()`` and returned True; we don't need the Project
        # object here (only the bucket URL matters), so skip a second
        # SELECT for the same row.

        payload = S3ListRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        bucket, prefix, url_region = parse_bucket_url(
            payload.validated_data["bucket_url"]
        )
        region: Optional[str] = (
            payload.validated_data.get("region") or url_region or None
        )

        files = s3_client.list_supported_files(
            bucket, prefix, region=region
        )
        body = S3ListResponseSerializer(
            {"bucket": bucket, "prefix": prefix, "files": files}
        ).data
        return Response(body, status=status.HTTP_200_OK)


class S3ImportView(_S3IngestViewMixin, APIView):
    """POST /api/projects/<project_id>/s3/import/

    Per-key: head_object -> idempotency lookup -> create stub rows ->
    enqueue worker. Partial failures (size cap, missing key) are
    reported inline; the request itself returns 202.
    """

    def post(self, request, project_id: int):
        self._require_feature_enabled()
        project = self._get_accessible_project(request, project_id)

        payload = S3ImportRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        bucket = payload.validated_data["bucket"]
        region = payload.validated_data.get("region") or None
        keys = payload.validated_data["keys"]

        results = ingest.prepare_imports(
            project=project,
            bucket=bucket,
            keys=keys,
            user=request.user,
            region=region,
        )

        body = S3ImportResponseSerializer(
            {"imports": [r.to_dict() for r in results]}
        ).data
        return Response(body, status=status.HTTP_202_ACCEPTED)


class S3ImportStatusView(_S3IngestViewMixin, APIView):
    """GET /api/projects/<project_id>/s3/imports/<file_upload_id>/status/

    Polled by the FE while a queued import downloads + parses. Returns
    the current parse_status and (if failed) the structured error_detail
    from S3Import.
    """

    def get(self, request, project_id: int, file_upload_id: int):
        # Status endpoint stays available even with the flag off — it's
        # read-only, and the FE may still be polling rows queued before
        # the flag flipped. ProjectAccessPermission already confirmed
        # the user can see this project_id; no second SELECT for it.

        # Single query joining FileUpload + its S3Import row, restricted
        # to the project from the URL so users can't peek at rows from
        # other projects via a guessed file_upload_id.
        file_upload = get_object_or_404(
            FileUpload.objects.select_related("s3_import")
            .filter(s3_import__project_id=project_id),
            id=file_upload_id,
        )

        error = None
        try:
            detail = file_upload.s3_import.error_detail
            if detail:
                error = detail
        except FileUpload.s3_import.RelatedObjectDoesNotExist:  # pragma: no cover
            # Filter above already requires s3_import to exist; this
            # branch only triggers if a race deleted the S3Import row
            # between filter and access. Treat as no error.
            error = None

        body = S3ImportStatusResponseSerializer(
            {
                "file_upload_id": file_upload.id,
                "parse_status": file_upload.parse_status,
                "error": error,
            }
        ).data
        return Response(body, status=status.HTTP_200_OK)
