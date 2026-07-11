from datetime import datetime, timezone

from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.common.pagination.standard import StandardPagination
from apps.jobs.models import Job
from apps.mqm_audible_apis.models import Scopes
from apps.mqm_audible_apis.permissions import IsInternalOrHasApiScope
from apps.mqm_audible_apis.serializers import (
    ExternalClientSerializer,
    build_job_errors_from_ai_results,
)
from apps.mqm_audible_apis.throttling import ApiKeyRateThrottle
from apps.mqm_audible_apis.utils import assert_client_permitted, is_external_request
from apps.projects.models import Project


def _parse_iso(ts: str) -> datetime:
    """
    Permissive ISO-8601 parse. Accepts trailing 'Z' or '+00:00'.
    """
    candidate = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError as e:
        raise ValidationError(
            {"created_since": f"Invalid ISO-8601 timestamp: {ts!r}"}
        ) from e
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ExternalClientsListAPIView(APIView):
    """
    GET /api/external/clients/

    Lists the Clients this API key can act on. The partner system polls
    this endpoint to discover new tenants — call it periodically and react
    to anything you haven't seen before.

    Query params:
        ?created_since=<iso8601>  — only return clients created at or after
                                    this timestamp. Use as a polling cursor.
        ?page, ?page_size         — standard pagination.

    Behavior depends on the key's tenancy mode:
        - Wildcard key  → returns ALL clients (and future ones).
        - Allow-list    → returns only the clients in the M2M.
        - Legacy single → returns only the one bound client.
    """

    permission_classes = [IsInternalOrHasApiScope.with_scope("clients:read")]
    throttle_classes = [ApiKeyRateThrottle]
    pagination_class = StandardPagination

    @swagger_auto_schema(
        operation_id="mqm_audible_clients_list",
        operation_summary="List clients accessible to this API key (MQM Audible)",
        operation_description=(
            "Returns the list of Clients this API key can act on.\n\n"
            "Behavior depends on the key's tenancy mode:\n"
            "- Wildcard key → returns ALL clients (and any newly-created ones).\n"
            "- Allow-list key → returns only the clients in the key's M2M.\n"
            "- Legacy single-client key → returns just the one bound client.\n\n"
            "Use as a polling cursor with `created_since` to discover newly-added clients."
        ),
        manual_parameters=[
            openapi.Parameter(
                "created_since",
                openapi.IN_QUERY,
                description="Only return clients created at or after this ISO-8601 timestamp. Used as a polling cursor.",
                type=openapi.TYPE_STRING,
                required=False,
                example="2026-05-01T00:00:00Z",
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="1-based page number. Default 1.",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Items per page. Default 20, max 100.",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Paginated list of clients",
                examples={
                    "application/json": {
                        "status": "success",
                        "data": [
                            {
                                "id": 1,
                                "uuid": "Kx7aB2nQ",
                                "slug": "acme-corp-Kx7aB2nQ",
                                "name": "Acme Corp",
                                "is_active": True,
                                "created_at": "2026-05-15T10:00:00Z",
                                "updated_at": "2026-05-15T10:00:00Z",
                            }
                        ],
                        "pagination": {"count": 1, "next": None, "previous": None},
                    }
                },
            ),
            401: "Missing/invalid API key or expired signature",
            403: "API key lacks `clients:read` scope",
        },
        tags=["MQM Audible (External API)"],
    )
    def get(self, request):
        # Internal callers can hit this too; the existing /api/clients/
        # endpoints serve them better but we don't gate by auth type — keeps
        # the contract uniform.
        queryset = Client.objects.filter(is_deleted=False)

        if is_external_request(request):
            accessible = request.user.accessible_client_ids()
            if accessible is None:
                pass  # wildcard — see all
            else:
                queryset = queryset.filter(id__in=accessible)

        created_since_raw = request.query_params.get("created_since")
        if created_since_raw:
            queryset = queryset.filter(created_at__gte=_parse_iso(created_since_raw))

        queryset = queryset.order_by("created_at", "id")

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)
        serializer = ExternalClientSerializer(page, many=True)

        paginated = paginator.get_paginated_response(serializer.data)
        return Response(
            {
                "status": "success",
                "data": serializer.data,
                "pagination": paginated.data.get("pagination", {}),
            },
            status=status.HTTP_200_OK,
        )


class ExternalJobAIResultsAPIView(APIView):
    """
    GET /api/external/projects/<project_id>/jobs/<job_id>/ai-results/

    Returns the post-AI dataset for a job in the partner's ``POST /errors``
    schema — same shape ``notify_job_errors_submitted`` would push, but
    reachable on demand. Useful when the partner wants to pull the data
    after seeing ``ai_processing_status=completed`` on a previous PATCH
    callback, rather than wait for the push.

    Response shape::

        {
          "success": true,
          "data": {
            "id":             <int>,
            "uuid":           <str>,
            "slug":           <str>,
            "job_name":       <str>,
            "project_id":     <int>,
            "ai_processing_status": <str>,
            "total_segments": <int>,
            "issues_count":   <int>,
            "target_word_count": <int>,    # sum of words across target_text
            "sections":       [ { segment_id, source_text, target_text, edited_target_text }, ... ],
            "quality_issues": [ { segment_id, category, severity, rationale, reviewer_name }, ... ]
          }
        }

    Auth: requires an API key with ``lqa:read`` scope (or an internal
    authenticated user). External callers are additionally bound to the
    project's owning client via ``assert_client_permitted``.
    """

    permission_classes = [IsInternalOrHasApiScope.with_scope(Scopes.LQA_READ)]
    throttle_classes = [ApiKeyRateThrottle]

    @swagger_auto_schema(
        operation_id="mqm_audible_job_ai_results",
        operation_summary="Get all AI processing results for a job (MQM Audible)",
        operation_description=(
            "Returns the complete AI processing output for a job in the same shape "
            "the partner's `POST /errors` endpoint accepts (so push and pull are byte-identical).\n\n"
            "**`sections[]`** — every segment in the job (with errors AND without errors).\n"
            "**`quality_issues[]`** — only segments with non-TM-suppressed errors.\n\n"
            "Join the two arrays on `segment_id`. A segment without errors appears "
            "in `sections` only and is absent from `quality_issues`.\n\n"
            "Typical use: the partner calls this after receiving a "
            "`PATCH ai_processing_status: \"completed\"` callback from us."
        ),
        manual_parameters=[
            openapi.Parameter(
                "project_id",
                openapi.IN_PATH,
                description="Mosaiq project id (the `mosaiqProjectId` we sent on `POST /projects`).",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="Mosaiq job id (the `mosaiqJobId` we sent on `POST /projects/{pid}/jobs`).",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Full AI processing results for the job",
                examples={
                    "application/json": {
                        "success": True,
                        "data": {
                            "id": 814,
                            "uuid": "4EkBgy2v",
                            "slug": "lqe_samples_fr_before-sme-88-4EkBgy2v",
                            "job_name": "LQE_Samples_FR_before SME 88",
                            "project_id": 18,
                            "ai_processing_status": "completed",
                            "total_segments": 150,
                            "issues_count": 77,
                            "target_word_count": 3423,
                            "sections": [
                                {
                                    "segment_id": "1",
                                    "source_text": "The quick brown fox...",
                                    "target_text": "Le rapide renard brun...",
                                    "edited_target_text": "Le rapide renard brun...",
                                }
                            ],
                            "quality_issues": [
                                {
                                    "segment_id": "3",
                                    "category": "Spelling/Diacritics",
                                    "severity": "Minor",
                                    "rationale": "Missing diacritic on 'hasło'",
                                    "reviewer_name": "MosAIQ AI Agent",
                                }
                            ],
                        },
                    }
                },
            ),
            401: "Missing/invalid API key or expired signature",
            403: (
                "API key lacks `lqa:read` scope, OR is not authorized for this "
                "project's owning client"
            ),
            404: "Project or job not found (or job not under the given project)",
        },
        tags=["MQM Audible (External API)"],
    )
    def get(self, request, project_id: int, job_id: int):
        try:
            project = Project.all_objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response(
                {"success": False, "error": "Project not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if is_external_request(request):
            client_id = (
                project.client.client.id
                if project.client and getattr(project.client, "client", None)
                else None
            )
            if client_id is not None:
                assert_client_permitted(request, client_id)

        try:
            job = Job.all_objects.get(id=job_id, project_id=project_id)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found for this project"},
                status=status.HTTP_404_NOT_FOUND,
            )

        sections, quality_issues = build_job_errors_from_ai_results(job)

        target_word_count = sum(
            len((s.get("target_text") or "").split()) for s in sections
        )

        return Response(
            {
                "success": True,
                "data": {
                    "id": job.id,
                    "uuid": getattr(job, "uuid", "") or "",
                    "slug": getattr(job, "slug", "") or "",
                    "job_name": getattr(job, "name", "") or "",
                    "project_id": job.project_id,
                    "ai_processing_status": getattr(
                        job, "ai_processing_status", ""
                    ) or "",
                    "total_segments": len(sections),
                    "issues_count": len(quality_issues),
                    "target_word_count": target_word_count,
                    "sections": sections,
                    "quality_issues": quality_issues,
                },
            },
            status=status.HTTP_200_OK,
        )
