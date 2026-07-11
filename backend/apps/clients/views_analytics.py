import logging
from datetime import datetime

from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from django.db.models import Q

from apps.clients.models import Client
from apps.clients.services.analytics_service import ClientAnalyticsService
from apps.jobs.models import Job
from apps.languages.models import Language
from apps.projects.models import Project
from apps.users.models import CustomUser
from apps.common.decorators.response import handle_exceptions, log_api_call
from apps.common.pagination.standard import StandardPagination
from apps.common.utils.response import ResponseBuilder

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Shared filter parameters for Swagger docs
# ------------------------------------------------------------------
ANALYTICS_FILTER_PARAMS = [
    openapi.Parameter(
        "date_from", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        format=openapi.FORMAT_DATE,
        description="Start date (YYYY-MM-DD). Defaults to 30 days ago.",
    ),
    openapi.Parameter(
        "date_to", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        format=openapi.FORMAT_DATE,
        description="End date (YYYY-MM-DD). Defaults to today.",
    ),
    openapi.Parameter(
        "granularity", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        enum=["daily", "weekly", "monthly", "yearly"],
        description="Time grouping granularity. Defaults to weekly.",
    ),
    openapi.Parameter(
        "project_id", openapi.IN_QUERY, type=openapi.TYPE_INTEGER,
        description="Filter by single project ID (legacy).",
    ),
    openapi.Parameter(
        "language_id", openapi.IN_QUERY, type=openapi.TYPE_INTEGER,
        description="Filter by single target language ID (legacy).",
    ),
    openapi.Parameter(
        "project_ids", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        description="Filter by multiple project IDs (comma-separated, e.g. 1,2,3).",
    ),
    openapi.Parameter(
        "source_language_ids", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        description="Filter by multiple source language IDs (comma-separated).",
    ),
    openapi.Parameter(
        "target_language_ids", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        description="Filter by multiple target language IDs (comma-separated).",
    ),
    openapi.Parameter(
        "linguist_ids", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        description="Filter by linguist user IDs (comma-separated). Matches reviewer, translator, or arbitrator.",
    ),
    openapi.Parameter(
        "workflow", openapi.IN_QUERY, type=openapi.TYPE_STRING,
        enum=["ai1_processing", "ai2_processing", "reviewer", "translator", "arbitrator"],
        description="Filter by current workflow stage.",
    ),
]


def _parse_ids(value):
    """Parse a comma-separated string of IDs into a list of integers."""
    if not value:
        return []
    try:
        return [int(x.strip()) for x in value.split(",") if x.strip()]
    except (ValueError, TypeError):
        return []



def _build_service(request, client_id):
    """Parse common query params and return a ClientAnalyticsService instance."""
    params = request.query_params

    date_from = None
    date_to = None
    if params.get("date_from"):
        date_from = timezone.make_aware(
            datetime.strptime(params["date_from"], "%Y-%m-%d")
        )
    if params.get("date_to"):
        date_to = timezone.make_aware(
            datetime.strptime(params["date_to"], "%Y-%m-%d")
        )

    return ClientAnalyticsService(
        client_id=client_id,
        date_from=date_from,
        date_to=date_to,
        granularity=params.get("granularity", "weekly"),
        project_id=params.get("project_id"),
        language_id=params.get("language_id"),
        project_ids=_parse_ids(params.get("project_ids")),
        source_language_ids=_parse_ids(params.get("source_language_ids")),
        target_language_ids=_parse_ids(params.get("target_language_ids")),
        linguist_ids=_parse_ids(params.get("linguist_ids")),
        workflow=params.get("workflow"),
    )


def _validate_client(client_id):
    """Return the client or None if not found."""
    try:
        return Client.objects.get(id=client_id, is_deleted=False)
    except Client.DoesNotExist:
        return None


# ------------------------------------------------------------------
# Views
# ------------------------------------------------------------------


class ClientAnalyticsSummaryAPIView(APIView):
    """Summary KPI cards: avg quality, pass rate, volume, top error."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Client analytics summary stats",
        manual_parameters=ANALYTICS_FILTER_PARAMS,
        responses={200: openapi.Response(description="Summary stats")},
        tags=["client-analytics"],
    )
    @handle_exceptions("Failed to fetch analytics summary")
    @log_api_call()
    def get(self, request, client_id):
        if not _validate_client(client_id):
            return ResponseBuilder.not_found(message="Client not found").to_response()

        service = _build_service(request, client_id)
        data = service.get_summary()
        return ResponseBuilder.success(
            data=data, message="Analytics summary retrieved successfully"
        ).to_response()


class ClientAnalyticsErrorBreakdownAPIView(APIView):
    """Error breakdown by category and severity for charting."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Client error breakdown",
        manual_parameters=ANALYTICS_FILTER_PARAMS,
        responses={200: openapi.Response(description="Error breakdown data")},
        tags=["client-analytics"],
    )
    @handle_exceptions("Failed to fetch error breakdown")
    @log_api_call()
    def get(self, request, client_id):
        if not _validate_client(client_id):
            return ResponseBuilder.not_found(message="Client not found").to_response()

        service = _build_service(request, client_id)
        data = service.get_error_breakdown()
        return ResponseBuilder.success(
            data=data, message="Error breakdown retrieved successfully"
        ).to_response()


class ClientAnalyticsQualityTrendAPIView(APIView):
    """Quality score trend over time, grouped by target language."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Client quality trend",
        manual_parameters=ANALYTICS_FILTER_PARAMS,
        responses={200: openapi.Response(description="Quality trend data")},
        tags=["client-analytics"],
    )
    @handle_exceptions("Failed to fetch quality trend")
    @log_api_call()
    def get(self, request, client_id):
        if not _validate_client(client_id):
            return ResponseBuilder.not_found(message="Client not found").to_response()

        service = _build_service(request, client_id)
        data = service.get_quality_trend()
        return ResponseBuilder.success(
            data=data, message="Quality trend retrieved successfully"
        ).to_response()


class ClientAnalyticsRiskMatrixAPIView(APIView):
    """Project risk matrix: projects x languages risk scores."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Client project risk matrix",
        manual_parameters=ANALYTICS_FILTER_PARAMS,
        responses={200: openapi.Response(description="Risk matrix data")},
        tags=["client-analytics"],
    )
    @handle_exceptions("Failed to fetch risk matrix")
    @log_api_call()
    def get(self, request, client_id):
        if not _validate_client(client_id):
            return ResponseBuilder.not_found(message="Client not found").to_response()

        service = _build_service(request, client_id)
        data = service.get_risk_matrix()
        return ResponseBuilder.success(
            data=data, message="Risk matrix retrieved successfully"
        ).to_response()


class ClientAnalyticsInsightsAPIView(APIView):
    """AI-generated analytics insights / summary bullets."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Client analytics insights",
        manual_parameters=ANALYTICS_FILTER_PARAMS,
        responses={200: openapi.Response(description="Insights data")},
        tags=["client-analytics"],
    )
    @handle_exceptions("Failed to fetch analytics insights")
    @log_api_call()
    def get(self, request, client_id):
        if not _validate_client(client_id):
            return ResponseBuilder.not_found(message="Client not found").to_response()

        service = _build_service(request, client_id)
        data = service.get_insights()
        return ResponseBuilder.success(
            data={"insights": data},
            message="Analytics insights retrieved successfully",
        ).to_response()


class ClientAnalyticsJobsEfficiencyAPIView(APIView):
    """Paginated jobs efficiency table with per-job metrics."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Client jobs efficiency table",
        manual_parameters=ANALYTICS_FILTER_PARAMS + [
            openapi.Parameter(
                "search", openapi.IN_QUERY, type=openapi.TYPE_STRING,
                description="Search jobs by name.",
            ),
            openapi.Parameter(
                "page", openapi.IN_QUERY, type=openapi.TYPE_INTEGER,
                description="Page number.",
            ),
            openapi.Parameter(
                "page_size", openapi.IN_QUERY, type=openapi.TYPE_INTEGER,
                description="Items per page (default 20, max 100).",
            ),
        ],
        responses={200: openapi.Response(description="Jobs efficiency data")},
        tags=["client-analytics"],
    )
    @handle_exceptions("Failed to fetch jobs efficiency")
    @log_api_call()
    def get(self, request, client_id):
        if not _validate_client(client_id):
            return ResponseBuilder.not_found(message="Client not found").to_response()

        service = _build_service(request, client_id)
        all_results = service.get_jobs_efficiency()

        # Search filter
        search = request.query_params.get("search", "").strip()
        if search:
            all_results = [
                r for r in all_results if search.lower() in r["job_name"].lower()
            ]

        # Manual pagination
        page = int(request.query_params.get("page", 1))
        page_size = min(int(request.query_params.get("page_size", 20)), 100)
        total_items = len(all_results)
        total_pages = max((total_items + page_size - 1) // page_size, 1)

        start = (page - 1) * page_size
        end = start + page_size
        page_data = all_results[start:end]

        return ResponseBuilder.success(
            data=page_data,
            message="Jobs efficiency retrieved successfully",
            pagination={
                "current_page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "total_items": total_items,
                "has_next": page < total_pages,
                "has_previous": page > 1,
            },
        ).to_response()



class ClientAnalyticsFiltersAPIView(APIView):
    """Returns all available filter options for the analytics dashboard."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get available analytics filter options",
        operation_description="Returns projects, source languages, target languages, linguists, and workflow stages available for a given client. Use these to populate filter dropdowns.",
        responses={200: openapi.Response(description="Filter options")},
        tags=["client-analytics"],
    )
    @handle_exceptions("Failed to fetch analytics filters")
    @log_api_call()
    def get(self, request, client_id):
        if not _validate_client(client_id):
            return ResponseBuilder.not_found(message="Client not found").to_response()

        # Get all non-deleted jobs for this client
        client_jobs = Job.objects.filter(
            project__client__client_id=client_id,
            is_deleted=False,
        )

        # Projects that have jobs for this client
        project_ids = client_jobs.values_list("project_id", flat=True).distinct()
        projects = Project.objects.filter(
            id__in=project_ids
        ).values("id", "project_name").order_by("project_name")

        # Source languages used in jobs
        source_lang_ids = client_jobs.exclude(
            source_language__isnull=True
        ).values_list("source_language_id", flat=True).distinct()
        source_languages = Language.objects.filter(
            id__in=source_lang_ids
        ).values("id", "code", "name").order_by("name")

        # Target languages used in jobs
        target_lang_ids = client_jobs.exclude(
            target_language__isnull=True
        ).values_list("target_language_id", flat=True).distinct()
        target_languages = Language.objects.filter(
            id__in=target_lang_ids
        ).values("id", "code", "name").order_by("name")

        # Linguists assigned to jobs (reviewer, translator, or arbitrator)
        linguist_ids = set()
        for field in ("reviewer_id", "translator_id", "arbitrator_id"):
            ids = client_jobs.exclude(
                **{field: None}
            ).values_list(field, flat=True).distinct()
            linguist_ids.update(ids)

        linguists = CustomUser.objects.filter(
            id__in=linguist_ids
        ).values("id", "email", "display_name", "first_name", "last_name").order_by("display_name")

        linguist_list = []
        for l in linguists:
            name = l["display_name"] or f"{l['first_name'] or ''} {l['last_name'] or ''}".strip() or l["email"]
            linguist_list.append({
                "id": l["id"],
                "name": name,
                "email": l["email"],
            })

        # Workflow stages (static list)
        workflows = [
            {"value": "ai1_processing", "label": "AI1 Processing"},
            {"value": "ai2_processing", "label": "AI2 Processing"},
            {"value": "reviewer", "label": "Reviewer Validation"},
            {"value": "translator", "label": "Translator"},
            {"value": "arbitrator", "label": "Arbitrator"},
        ]

        # Granularity options (static list)
        granularities = [
            {"value": "daily", "label": "Daily"},
            {"value": "weekly", "label": "Weekly"},
            {"value": "monthly", "label": "Monthly"},
            {"value": "yearly", "label": "Yearly"},
        ]

        return ResponseBuilder.success(
            data={
                "projects": list(projects),
                "source_languages": list(source_languages),
                "target_languages": list(target_languages),
                "linguists": linguist_list,
                "workflows": workflows,
                "granularities": granularities,
            },
            message="Analytics filter options retrieved successfully",
        ).to_response()
