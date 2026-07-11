from django.shortcuts import get_object_or_404
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.common.decorators.response import handle_exceptions, log_api_call
from apps.common.utils.response import ResponseBuilder
from apps.jobs.models import Job
from apps.lqa.permissions import JobRolePermission, LQAAuthenticatedPermission
from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory
from apps.taxonomy.permissions import IsClientMember
from apps.taxonomy.serializers import (
    TaxonomyCategoryCreateSerializer,
    TaxonomyCategoryListSerializer,
    TaxonomyCategoryRenameSerializer,
    TaxonomySubcategorySerializer,
)
from apps.taxonomy.services.seeding_service import TaxonomySeedingService


def _get_client_or_404(client_id):
    return get_object_or_404(Client, id=client_id, is_deleted=False)


def _categories_for_client(client):
    return (
        TaxonomyCategory.objects.filter(client=client)
        .prefetch_related("subcategories")
    )


def _resolve_client_for_job(job):
    """Resolve the ``Client`` that owns the taxonomy for ``job``.

    Chain: ``Job → Project → ClientProfile → Client``. The first two
    hops are nullable FKs (``SET_NULL``), so a missing link yields
    ``None`` and the caller decides the HTTP response. Returns a domain
    object (or ``None``) — no HTTP knowledge lives here.
    """
    project = job.project
    if project is None:
        return None
    profile = project.client  # ClientProfile (nullable FK on Project)
    if profile is None:
        return None
    # ClientProfile.client is a CASCADE FK → always present when profile exists.
    return profile.client


class TaxonomyCategoryListCreateAPIView(APIView):
    """List or create taxonomy categories for a client."""

    permission_classes = [IsAuthenticated, IsClientMember]

    @swagger_auto_schema(
        operation_summary="List taxonomy categories for a client",
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to list taxonomy categories")
    @log_api_call()
    def get(self, request, client_id):
        client = _get_client_or_404(client_id)
        categories = _categories_for_client(client)
        data = TaxonomyCategoryListSerializer(categories, many=True).data
        return ResponseBuilder.success(data=data).to_response()

    @swagger_auto_schema(
        operation_summary="Create a custom taxonomy category",
        request_body=TaxonomyCategoryCreateSerializer,
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to create taxonomy category")
    @log_api_call()
    def post(self, request, client_id):
        client = _get_client_or_404(client_id)
        serializer = TaxonomyCategoryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save(client=client)
        data = TaxonomyCategoryListSerializer(category).data
        return ResponseBuilder.created(data=data).to_response()


class TaxonomyCategoryDetailAPIView(APIView):
    """Rename or delete a taxonomy category."""

    permission_classes = [IsAuthenticated, IsClientMember]

    @swagger_auto_schema(
        operation_summary="Rename a taxonomy category",
        request_body=TaxonomyCategoryRenameSerializer,
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to rename taxonomy category")
    @log_api_call()
    def patch(self, request, client_id, category_id):
        category = get_object_or_404(
            TaxonomyCategory, id=category_id, client_id=client_id
        )
        serializer = TaxonomyCategoryRenameSerializer(
            category, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        # Re-fetch with prefetched subcategories so the list-shape response is consistent.
        category = (
            TaxonomyCategory.objects.prefetch_related("subcategories")
            .get(id=category.id)
        )
        data = TaxonomyCategoryListSerializer(category).data
        return ResponseBuilder.success(data=data).to_response()

    @swagger_auto_schema(
        operation_summary="Delete a taxonomy category (cascade)",
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to delete taxonomy category")
    @log_api_call()
    def delete(self, request, client_id, category_id):
        category = get_object_or_404(
            TaxonomyCategory, id=category_id, client_id=client_id
        )
        category.delete()
        return ResponseBuilder.no_content().to_response()


class TaxonomySubcategoryCreateAPIView(APIView):
    """Create a subcategory under a given category."""

    permission_classes = [IsAuthenticated, IsClientMember]

    @swagger_auto_schema(
        operation_summary="Create a subcategory",
        request_body=TaxonomySubcategorySerializer,
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to create subcategory")
    @log_api_call()
    def post(self, request, client_id, category_id):
        category = get_object_or_404(
            TaxonomyCategory, id=category_id, client_id=client_id
        )
        serializer = TaxonomySubcategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        subcategory = serializer.save(
            category=category, origin=TaxonomyCategory.CUSTOM
        )
        data = TaxonomySubcategorySerializer(subcategory).data
        return ResponseBuilder.created(data=data).to_response()


class TaxonomySubcategoryDetailAPIView(APIView):
    """Rename or delete a subcategory."""

    permission_classes = [IsAuthenticated, IsClientMember]

    @swagger_auto_schema(
        operation_summary="Rename a subcategory",
        request_body=TaxonomySubcategorySerializer,
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to rename subcategory")
    @log_api_call()
    def patch(self, request, client_id, category_id, subcategory_id):
        subcategory = get_object_or_404(
            TaxonomySubcategory,
            id=subcategory_id,
            category_id=category_id,
            category__client_id=client_id,
        )
        serializer = TaxonomySubcategorySerializer(
            subcategory, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        data = TaxonomySubcategorySerializer(subcategory).data
        return ResponseBuilder.success(data=data).to_response()

    @swagger_auto_schema(
        operation_summary="Delete a subcategory",
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to delete subcategory")
    @log_api_call()
    def delete(self, request, client_id, category_id, subcategory_id):
        subcategory = get_object_or_404(
            TaxonomySubcategory,
            id=subcategory_id,
            category_id=category_id,
            category__client_id=client_id,
        )
        subcategory.delete()
        return ResponseBuilder.no_content().to_response()


class TaxonomyResetAPIView(APIView):
    """Wipe all taxonomy rows for a client and re-seed the system defaults."""

    permission_classes = [IsAuthenticated, IsClientMember]

    @swagger_auto_schema(
        operation_summary="Reset client taxonomy to system defaults",
        tags=["taxonomy"],
    )
    @handle_exceptions("Failed to reset taxonomy")
    @log_api_call()
    def post(self, request, client_id):
        client = _get_client_or_404(client_id)
        TaxonomySeedingService.reset_for_client(client)
        categories = _categories_for_client(client)
        data = TaxonomyCategoryListSerializer(categories, many=True).data
        return ResponseBuilder.success(data=data).to_response()


class JobTaxonomyAPIView(APIView):
    """Read a job's client's taxonomy for the vendor segment-review screen.

    ``GET /api/jobs/<job_id>/taxonomy/?role=<role>``

    Resolves the job's owning ``Client`` server-side and returns that
    client's taxonomy (categories + nested subcategories) — identical in
    shape to ``GET /api/clients/<client_id>/taxonomy/categories/`` — so the
    vendor error-card dropdown reads the same per-client taxonomy that PMs
    edit in the Client → Taxonomy tab. Read-only: ``POST``/``PATCH``/
    ``DELETE`` are not defined and return 405.

    Authorization mirrors the segments-index endpoint: internal staff / PM /
    admin always pass; otherwise the caller must be the linguist assigned to
    this job in the role named by ``?role=``. The ``role`` value is used
    **only** for the permission check — the taxonomy payload is identical for
    every role. ``reviewer2`` shares the ``reviewer`` job role (R1 and R2 are
    the same FK; see backend/CLAUDE.md tech-debt #7).
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]

    # Map the ``role`` query param to ``JobRolePermission.required_job_role``.
    # Verbatim mirror of SegmentsIndexAPIView so the vendor app sends the same
    # ``role`` value it already sends to segments-index.
    _ROLE_TO_JOB_ROLE = {
        "reviewer": "reviewer",
        "translator": "translator",
        "reviewer2": "reviewer",
        "arbitrator": "arbitrator",
    }

    def initialize_request(self, request, *args, **kwargs):
        # Set ``required_job_role`` from the query param BEFORE
        # JobRolePermission.has_permission runs (called from initial(), which
        # happens after initialize_request). Missing/invalid role falls back
        # to ``"reviewer"`` — same as segments-index; the vendor route always
        # supplies a valid role.
        request = super().initialize_request(request, *args, **kwargs)
        role = (request.query_params.get("role") or "").strip().lower()
        self.required_job_role = self._ROLE_TO_JOB_ROLE.get(role, "reviewer")
        return request

    @swagger_auto_schema(
        operation_summary="Taxonomy for a job's client (vendor read)",
        tags=["taxonomy"],
        manual_parameters=[
            openapi.Parameter(
                "role",
                openapi.IN_QUERY,
                description=(
                    "Caller's review role on this job. Used for authorization "
                    "only; the taxonomy payload is the same for every role. "
                    "One of reviewer / translator / reviewer2 / arbitrator."
                ),
                type=openapi.TYPE_STRING,
                required=True,
                enum=["reviewer", "translator", "reviewer2", "arbitrator"],
            ),
        ],
        responses={
            200: openapi.Response("Client taxonomy (categories + subcategories)"),
            403: openapi.Response("Not the assigned linguist for this job"),
            404: openapi.Response("Unknown job, or job has no resolvable client"),
        },
    )
    @handle_exceptions("Failed to load taxonomy for job")
    @log_api_call()
    def get(self, request, job_id):
        # select_related collapses the Job → Project → ClientProfile → Client
        # walk into a single query. SoftDeleteManager already excludes deleted
        # jobs; the explicit is_deleted=False mirrors segments-index.
        job = get_object_or_404(
            Job.objects.select_related("project__client__client"),
            id=job_id,
            is_deleted=False,
        )
        client = _resolve_client_for_job(job)
        if client is None:
            return ResponseBuilder.not_found(
                message="No taxonomy available for this job"
            ).to_response()
        categories = _categories_for_client(client)
        data = TaxonomyCategoryListSerializer(categories, many=True).data
        return ResponseBuilder.success(data=data).to_response()
