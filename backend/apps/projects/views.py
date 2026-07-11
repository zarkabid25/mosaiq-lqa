import logging
import uuid

from celery.result import AsyncResult

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema

from rest_framework import serializers, status
from rest_framework.generics import RetrieveAPIView, UpdateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.models import Client, ClientProfile

from apps.common.decorators.response import handle_exceptions, log_api_call
from apps.common.pagination.standard import StandardPagination
from apps.common.utils.response import ResponseBuilder, StandardResponse, ResponseStatus

from apps.jobs.models import Job, JobLog
from apps.jobs.services.JobLogManagementService import JobLogManagementService

from apps.mqm_audible_apis.permissions import IsInternalOrHasApiScope
from apps.mqm_audible_apis.throttling import ApiKeyRateThrottle
from apps.mqm_audible_apis.utils import (
    assert_client_permitted,
    is_external_request,
    require_client_id,
    requested_client_id,
)

from apps.projects.models import Project, ProjectType
from apps.projects.permissions import CanDeleteProjectPermission
from apps.projects.serializers import (
    ProjectCreateSerializer,
    ProjectJobSerializer,
    ProjectSerializer,
    ProjectUpdateSerializer,
    ProjectAllDataSerializer
)
from apps.projects.serializers_external import (
    ExternalProjectCreateSerializer,
    ExternalProjectSerializer,
    ExternalProjectUpdateSerializer,
)
from apps.projects.services import ProjectService

logger = logging.getLogger(__name__)


class ClientProjectAPIView(APIView):
    permission_classes = [IsInternalOrHasApiScope.with_scope("projects:read")]
    throttle_classes = [ApiKeyRateThrottle]

    @handle_exceptions("Failed to retrieve config data for client")
    @log_api_call()
    def get(self, request, client_id):
        # External callers must be permitted by their key for this client_id
        # (legacy / allow-list / wildcard — `permits()` handles all three).
        if is_external_request(request):
            assert_client_permitted(request, int(client_id))

        client_obj = Client.objects.filter(id=client_id).first()
        projects = (
            Project.objects.filter(client__client_id=client_id)
            .prefetch_related("source_languages", "target_languages", "user", "jobs")
            .order_by("-created_at")
        )

        search = request.query_params.get("search")
        if search:
            projects = projects.filter(project_name__icontains=search)

        project_type = request.query_params.get("project_type")
        if project_type:
            projects = projects.filter(project_type=project_type)

        if is_external_request(request):
            serializer = ExternalProjectSerializer(projects, many=True)
        else:
            serializer = ProjectSerializer(projects, many=True)

        total_projects = projects.count()
        active_projects = (
            projects.filter(status="active").count() if total_projects else 0
        )
        total_jobs = (
            sum(project.jobs.count() for project in projects) if total_projects else 0
        )
        active_jobs = (
            sum(project.jobs.filter(status="active").count() for project in projects)
            if total_projects
            else 0
        )

        response_data = {
            "client": {
                "id": client_id,
                "company_name": getattr(client_obj, "name", None),
                "email": None,
                "created_at": None,
                "updated_at": None,
            },
            "projects": {
                "data": serializer.data,
                "summary": {
                    "total_projects": total_projects,
                    "active_projects": active_projects,
                    "total_jobs": total_jobs,
                    "active_jobs": active_jobs,
                },
            },
        }

        return Response(response_data, status=status.HTTP_200_OK)


class BulkDeleteSerializer(serializers.Serializer):
    project_ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=1,
        max_length=100,
        help_text="List of config IDs to delete",
    )


class ProjectBulkDeleteAPIView(APIView):
    permission_classes = [
        IsInternalOrHasApiScope.with_scope("projects:write"),
        CanDeleteProjectPermission,
    ]
    throttle_classes = [ApiKeyRateThrottle]

    @swagger_auto_schema(
        operation_description="""
        **Bulk Delete Projects**
        
        This endpoint allows you to delete multiple projects at once by providing a list of config IDs.
        
        **Features:**
        - Soft delete (marks projects as deleted, doesn't physically remove from database)
        - Validates all config IDs before performing any deletions
        - Returns detailed results for each config (successful/failed deletions)
        - Transactional operation (all-or-nothing approach)
        
        **Important Notes:**
        - Only prevents deletion of projects that have active jobs being processed by Celery
        - Can delete projects that are not currently being used
        - Cannot delete projects that have jobs actively running in Celery
        - Returns detailed information about which projects were deleted and which failed
        """,
        operation_summary="Bulk delete multiple projects",
        request_body=BulkDeleteSerializer,
        responses={
            200: openapi.Response(
                description="Bulk delete operation completed",
                examples={
                    "application/json": {
                        "message": "Bulk delete completed. 2 projects deleted, 1 failed.",
                        "deleted_count": 2,
                        "failed_count": 1,
                        "deleted_projects": [
                            {
                                "id": 15,
                                "project_name": "Sample Project 1",
                                "deleted_at": "2025-10-03T10:00:00Z",
                            }
                        ],
                        "failed_projects": [
                            {
                                "id": 17,
                                "project_name": "Active Project",
                                "error": "Cannot delete config that has jobs currently being processed by Celery",
                            }
                        ],
                    }
                },
            ),
            400: "Invalid request data",
            403: "Permission denied",
        },
    )
    def delete(self, request):
        serializer = BulkDeleteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        project_ids = serializer.validated_data["project_ids"]

        try:
            with transaction.atomic():
                projects = Project.all_objects.filter(id__in=project_ids)

                # Hard tenant boundary for external API key callers.
                # Wildcard keys see everything; allow-list / legacy keys are
                # filtered to their permitted set.
                if is_external_request(request):
                    accessible = request.user.accessible_client_ids()
                    if accessible is not None:  # not wildcard
                        projects = projects.filter(client__client_id__in=accessible)

                deleted_by_user = (
                    None if is_external_request(request) else request.user
                )

                deleted_projects = []
                failed_projects = []

                for project in projects:
                    try:
                        if project.is_deleted:
                            failed_projects.append(
                                {
                                    "id": project.id,
                                    "project_name": project.project_name,
                                    "error": "Project is already deleted",
                                }
                            )
                            continue

                        active_jobs = project.jobs.filter(
                            is_deleted=False,
                            ai_processing_status__in=["in-progress", "processing"],
                        ).exists()

                        if active_jobs:
                            jobs_in_progress = project.jobs.filter(
                                is_deleted=False,
                                ai_processing_status="processing",
                                ai_processing_task_id__isnull=False,
                            )

                            has_active_celery_tasks = False
                            for job in jobs_in_progress:
                                try:
                                    task_result = AsyncResult(job.ai_processing_task_id)
                                    if task_result.status in [
                                        "PENDING",
                                        "STARTED",
                                        "PROGRESS",
                                    ]:
                                        has_active_celery_tasks = True
                                        break
                                except Exception:
                                    has_active_celery_tasks = True
                                    break

                            if has_active_celery_tasks:
                                failed_projects.append(
                                    {
                                        "id": project.id,
                                        "project_name": project.project_name,
                                        "error": "Cannot delete config that has jobs currently being processed by Celery",
                                    }
                                )
                                continue

                        project.soft_delete(deleted_by=deleted_by_user)

                        deleted_projects.append(
                            {
                                "id": project.id,
                                "project_name": project.project_name,
                                "deleted_at": project.deleted_at,
                            }
                        )

                    except Exception as e:
                        failed_projects.append(
                            {
                                "id": project.id,
                                "project_name": getattr(
                                    project, "project_name", "Unknown"
                                ),
                                "error": str(e),
                            }
                        )

                existing_ids = set(projects.values_list("id", flat=True))
                missing_ids = set(project_ids) - existing_ids

                for missing_id in missing_ids:
                    failed_projects.append(
                        {
                            "id": missing_id,
                            "project_name": "Unknown",
                            "error": "Project not found",
                        }
                    )

                return Response(
                    {
                        "message": f"Bulk delete completed. {len(deleted_projects)} projects deleted, {len(failed_projects)} failed.",
                        "deleted_count": len(deleted_projects),
                        "failed_count": len(failed_projects),
                        "deleted_projects": deleted_projects,
                        "failed_projects": failed_projects,
                    },
                    status=status.HTTP_200_OK,
                )

        except Exception as e:
            return Response(
                {"error": f"Bulk delete failed: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )




class ProjectCreateAPIView(APIView):
    permission_classes = [IsInternalOrHasApiScope.with_scope("projects:write")]
    throttle_classes = [ApiKeyRateThrottle]

    @swagger_auto_schema(request_body=ProjectCreateSerializer)
    def post(self, request):
        if is_external_request(request):
            return self._create_external(request)

        serializer = ProjectCreateSerializer(
            data=request.data, context={"request": request}
        )
        if serializer.is_valid():
            try:
                with transaction.atomic():
                    project = serializer.save()

                    # Fire-and-forget partner notification. No-ops unless
                    # MQM_AUDIBLE_INTEGRATION_ENABLED is True AND the project
                    # is of type "mqm_books"; the task self-gates on both.
                    # Wrapped because broker outages must never break the
                    # CREATE response — the local insert already succeeded.
                    try:
                        from apps.mqm_audible_apis.tasks import notify_project_created
                        notify_project_created.delay(project.id, request.user.id)
                    except Exception:  # noqa: BLE001
                        logger.exception(
                            "mqm_audible enqueue failed for project=%s", project.id,
                        )

                    return Response(
                        ProjectSerializer(project).data, status=status.HTTP_201_CREATED
                    )
            except Exception as e:
                return Response({"error": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def _create_external(self, request):
        """
        External-API project creation.

        - The request body MUST include `client_id` (or legacy `client`) —
          partner keys can act on many tenants, so the caller has to be
          explicit about which one.
        - We validate that client_id is permitted by the API key.
        - `user` is left null — the API key is a service account, not a person.
        - We attach the project to an existing `ClientProfile` for that
          client. If no profile exists we surface 409 so the operator knows
          to seed one (rather than silently creating phantom rows).
        """
        serializer = ExternalProjectCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        target_client_id = require_client_id(request)
        assert_client_permitted(request, target_client_id)

        client_profile = (
            ClientProfile.objects.filter(client_id=target_client_id, is_deleted=False)
            .order_by("id")
            .first()
        )
        if not client_profile:
            return Response(
                {
                    "error": (
                        "No ClientProfile exists for this client. An internal "
                        "operator must create one before external project "
                        "creation is allowed."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        validated = serializer.validated_data
        try:
            with transaction.atomic():
                project = Project.objects.create(
                    project_name=validated["project_name"],
                    description=validated.get("description"),
                    status=validated.get("status", "active"),
                    project_type=validated.get("project_type", ProjectType.NORMAL),
                    client=client_profile,
                    user=None,
                )
                project.source_languages.set(validated["source_languages"])
                project.target_languages.set(validated["target_languages"])
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_409_CONFLICT)

        # Fire-and-forget partner notification. Same gating as the internal
        # path. ``request.user`` may be None for external/API-key callers;
        # pass that through — the task handles a missing user gracefully.
        try:
            from apps.mqm_audible_apis.tasks import notify_project_created
            user_id = getattr(request.user, "id", None) if request.user else None
            notify_project_created.delay(project.id, user_id)
        except Exception:  # noqa: BLE001
            logger.exception(
                "mqm_audible enqueue failed for project=%s", project.id,
            )

        return Response(
            ExternalProjectSerializer(project).data,
            status=status.HTTP_201_CREATED,
        )





class ProjectDeleteAPIView(APIView):
    permission_classes = [IsAuthenticated, CanDeleteProjectPermission]

    @swagger_auto_schema(
        operation_description="Soft delete a config",
        operation_summary="Delete a single config",
        responses={
            200: "Project deleted successfully",
            400: "Project is already deleted",
            404: "Project not found",
            403: "Permission denied",
        },
    )
    def delete(self, request, project_id):
        try:
            with transaction.atomic():
                project = get_object_or_404(Project.all_objects, id=project_id)

                if project.is_deleted:
                    return Response(
                        {"error": "Project is already deleted"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                project.soft_delete(deleted_by=request.user)

                # Fire-and-forget partner notification. No-ops unless
                # MQM_AUDIBLE_INTEGRATION_ENABLED is True AND the project
                # is of type "mqm_books"; the task self-gates on both.
                # Wrapped because broker outages must never break the
                # DELETE response — the local soft-delete already succeeded.
                try:
                    from apps.mqm_audible_apis.tasks import notify_project_deleted
                    notify_project_deleted.delay(project.id, request.user.id)
                except Exception:  # noqa: BLE001
                    logger.exception(
                        "mqm_audible enqueue failed for project=%s", project.id,
                    )

                return Response(
                    {
                        "message": "Project deleted successfully",
                        "config": ProjectSerializer(project).data,
                    },
                    status=status.HTTP_200_OK,
                )

        except Project.DoesNotExist:
            return Response(
                {"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )




class ProjectDetailAPIView(RetrieveAPIView):
    permission_classes = [IsInternalOrHasApiScope.with_scope("projects:read")]
    throttle_classes = [ApiKeyRateThrottle]

    queryset = Project.objects.all()
    serializer_class = ProjectSerializer
    lookup_field = "id"  # actual field name in the model

    def get_serializer_class(self):
        if is_external_request(self.request):
            return ExternalProjectSerializer
        return ProjectSerializer

    def get_object(self):
        project_id = self.kwargs.get("project_id")
        qs = Project.objects.filter(is_deleted=False)
        if is_external_request(self.request):
            accessible = self.request.user.accessible_client_ids()
            if accessible is not None:  # not wildcard
                qs = qs.filter(client__client_id__in=accessible)
        if project_id:
            return get_object_or_404(qs, id=project_id)
        return get_object_or_404(qs, **self.kwargs)

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)

        return response


class ProjectAllDataAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, project_id: int):
        project = ProjectService.get_project_with_all_data(project_id)

        if not project:
            return ResponseBuilder.not_found(message= "Project not found").to_response()

        serializer = ProjectAllDataSerializer(project)

        return ResponseBuilder.success(
            data=serializer.data,
            message="Project Data retrieved successfully"
        ).to_response()


class ProjectJobListView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    @handle_exceptions("Failed to retrieve config jobs")
    @log_api_call()
    def get(self, request, project_id):
        queryset = (
            Job.objects.filter(project_id=project_id)
            .select_related(
                "project",
                "source_language",
                "target_language",
                "user",
                "reviewer",
                "translator",
                "arbitrator",
                "file_upload",
                "term_base",
            )
            .prefetch_related("quality_results")
        )

        filter_map = {
            "language": "source_language",
        }
        filter_kwargs = {}
        for param, field in filter_map.items():
            value = request.GET.get(param)
            if value is not None:
                filter_kwargs[field] = value

        queryset = queryset.filter(**filter_kwargs)

        status = request.GET.get("status")
        if status:
            queryset = queryset.filter(status=status)

        search = request.GET.get("search")
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(description__icontains=search)
            )

        ordering = request.GET.get("ordering")
        if ordering:
            queryset = queryset.order_by(ordering)
        else:
            queryset = queryset.order_by("-id")

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)
        serializer = ProjectJobSerializer(page, many=True)

        paginated_response = paginator.get_paginated_response(serializer.data)
        pagination_meta = paginated_response.data.get("pagination", {})

        response = {
            "status": "success",
            "message": "Project jobs retrieved successfully",
            "data": serializer.data,
            "meta": {
                "timestamp": str(timezone.now()),
                "request_id": str(uuid.uuid4()),
                "version": "1.0",
            },
            "pagination": pagination_meta,
        }
        return Response(response, status=200)





class ProjectSourceLanguagesAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get config source languages",
        manual_parameters=[
            openapi.Parameter(
                "project_id",
                openapi.IN_PATH,
                type=openapi.TYPE_INTEGER,
                required=True,
                description="Project ID",
            )
        ],
        responses={
            200: openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    "project_id": openapi.Schema(type=openapi.TYPE_INTEGER),
                    "source_languages": openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(type=openapi.TYPE_INTEGER),
                                "name": openapi.Schema(type=openapi.TYPE_STRING),
                                "code": openapi.Schema(type=openapi.TYPE_STRING),
                            },
                        ),
                    ),
                },
            ),
            404: "Project not found",
        },
    )
    def get(self, request, project_id: int):
        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response(
                {"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND
            )

        source = project.source_languages.all().values("id", "name", "code")

        return Response(
            {
                "project_id": project.id,
                "source_languages": list(source),
            },
            status=status.HTTP_200_OK,
        )


class ProjectTargetLanguagesAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get config target languages",
        manual_parameters=[
            openapi.Parameter(
                "project_id",
                openapi.IN_PATH,
                type=openapi.TYPE_INTEGER,
                required=True,
                description="Project ID",
            )
        ],
        responses={
            200: openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    "project_id": openapi.Schema(type=openapi.TYPE_INTEGER),
                    "target_languages": openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(type=openapi.TYPE_INTEGER),
                                "name": openapi.Schema(type=openapi.TYPE_STRING),
                                "code": openapi.Schema(type=openapi.TYPE_STRING),
                            },
                        ),
                    ),
                },
            ),
            404: "Project not found",
        },
    )
    def get(self, request, project_id: int):
        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response(
                {"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND
            )

        target = project.target_languages.all().values("id", "name", "code")

        return Response(
            {
                "project_id": project.id,
                "target_languages": list(target),
            },
            status=status.HTTP_200_OK,
        )


class ProjectListView(APIView):
    """
    API endpoint to list projects with pagination, filtering, searching, and ordering
    """

    permission_classes = [IsInternalOrHasApiScope.with_scope("projects:read")]
    throttle_classes = [ApiKeyRateThrottle]
    pagination_class = StandardPagination

    @swagger_auto_schema(
        operation_summary="Get Projects List with Fuzzy Search",
        operation_description="""
        **Get Projects List with Fuzzy Search on Multiple Fields**
        
        Retrieve a paginated list of projects with comprehensive fuzzy search functionality for:
        - **Project Name**: Case-insensitive partial matching on config names
        - **Created By**: Search by creator's name or email
        - **Client**: Search by client name
        - **Created On**: Date-based filtering on creation date
        - **Languages**: Search by source/target language names
        
        **🔍 Search Features:**
        
        **Project Name Fuzzy Search:**
        - **Case-insensitive matching**: "TEST" matches "test", "Test", "TeSt"
        - **Partial matching**: "proj" matches "config", "projects", "my-config"
        - **Multi-word search**: "test config" finds projects with both "test" AND "config" in the name
        
        **Created By Search:**
        - **User name search**: Search by creator's first name, last name, or display name
        - **Email search**: Search by creator's email address
        
        **Client Search:**
        - **Client name search**: Search by client company name
        - **Case-insensitive matching**: "AMAZON" matches "amazon", "Amazon"
        
        **Created On Date Filtering:**
        - **Date range filtering**: Filter projects by creation date range
        - **Date format**: Use YYYY-MM-DD format (e.g., "2024-01-01")
        - **From date**: Find projects created after a specific date
        - **To date**: Find projects created before a specific date
        
        **Languages Search:**
        - **Source language search**: Search by source language name or code
        - **Target language search**: Search by target language name or code
        - **Multi-language support**: Search across multiple languages
        
        **📋 Query Parameters:**
        - `search`: Fuzzy search term for config name, description (optional)
        - `created_by`: Search by creator's name or email (optional)
        - `client_name`: Search by client name (optional)
        - `created_at_from`: Filter projects created after this date (YYYY-MM-DD format) (optional)
        - `created_at_to`: Filter projects created before this date (YYYY-MM-DD format) (optional)
        - `languages`: Search by language name or code (optional)
        - `page`: Page number for pagination (default: 1)
        - `page_size`: Number of results per page (default: 20, max: 100)
        
        **💡 Usage Examples:**
        ```
        # Basic list
        GET /api/projects/list/
        
        # Search by config name
        GET /api/projects/list/?search=test
        
        # Search by creator
        GET /api/projects/list/?created_by=admin
        
        # Search by client
        GET /api/projects/list/?client_name=amazon
        
        # Filter by creation date
        GET /api/projects/list/?created_at_from=2024-01-01
        GET /api/projects/list/?created_at_to=2024-12-31
        
        # Search by languages
        GET /api/projects/list/?languages=english
        
        # Combined search and filtering
        GET /api/projects/list/?search=test&created_by=admin&created_at_from=2024-01-01
        ```
        """,
        manual_parameters=[
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Fuzzy search term for config name and description - case-insensitive partial matching",
                type=openapi.TYPE_STRING,
                required=False,
                example="test config",
            ),
            openapi.Parameter(
                "created_by",
                openapi.IN_QUERY,
                description="Search by creator name or email - case-insensitive partial matching",
                type=openapi.TYPE_STRING,
                required=False,
                example="admin",
            ),
            openapi.Parameter(
                "client_name",
                openapi.IN_QUERY,
                description="Search by client name - case-insensitive partial matching",
                type=openapi.TYPE_STRING,
                required=False,
                example="amazon",
            ),
            openapi.Parameter(
                "created_at_from",
                openapi.IN_QUERY,
                description="Filter projects created after this date (YYYY-MM-DD format)",
                type=openapi.TYPE_STRING,
                required=False,
                example="2024-01-01",
            ),
            openapi.Parameter(
                "created_at_to",
                openapi.IN_QUERY,
                description="Filter projects created before this date (YYYY-MM-DD format)",
                type=openapi.TYPE_STRING,
                required=False,
                example="2024-12-31",
            ),
            openapi.Parameter(
                "languages",
                openapi.IN_QUERY,
                description="Search by language name or code - case-insensitive partial matching",
                type=openapi.TYPE_STRING,
                required=False,
                example="english",
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of results per page (max: 100)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Projects retrieved successfully",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "Projects retrieved successfully",
                        "data": [
                            {
                                "id": 1,
                                "project_name": "Test Project",
                                "description": "A test config",
                                "client": 1,
                                "client_name": "Test Company",
                                "created_at": "2024-01-01T00:00:00Z",
                            }
                        ],
                        "pagination": {
                            "count": 25,
                            "next": "http://example.com/api/projects/list/?page=2",
                            "previous": None,
                            "page": 1,
                            "page_size": 20,
                        },
                    }
                },
            ),
            400: openapi.Response(
                description="Bad request - Invalid parameters",
                examples={
                    "application/json": {
                        "error": "Invalid date format. Use YYYY-MM-DD format for date parameters."
                    }
                },
            ),
            403: openapi.Response(
                description="Forbidden - Insufficient permissions",
                examples={
                    "application/json": {
                        "error": "You do not have permission to access projects list"
                    }
                },
            ),
        },
        tags=["projects"],
    )
    @handle_exceptions("Failed to retrieve projects")
    @log_api_call()
    def get(self, request):
        user = request.user

        # External API key callers — every list call MUST name a target
        # client_id (partner keys can permit many tenants). Wildcard keys
        # are still required to specify which one — keeps the contract
        # explicit and prevents accidental cross-tenant aggregation.
        if is_external_request(request):
            target_client_id = require_client_id(request)
            assert_client_permitted(request, target_client_id)
            queryset = Project.objects.filter(
                client__client_id=target_client_id, is_deleted=False
            )

        # Role-based filtering
        # Check if this is a CustomerUser (from customer_users table)
        elif hasattr(user, "_is_customer_user") and user._is_customer_user:
            # CustomerUser: See only their client's projects
            queryset = Project.objects.filter(
                client_id=user.client_id, is_deleted=False
            )

        elif user.is_superuser or user.is_staff:
            # Admin/Superuser/Staff: See all projects
            queryset = Project.objects.all()

        elif hasattr(user, "role") and user.role in ["project_manager", "admin"]:
            # PM/Admin: See all projects
            queryset = Project.objects.all()

        elif hasattr(user, "role") and user.role in ["client"]:
            # Client User (CustomUser with client role): See only their client's projects
            from apps.clients.models import ClientProfile

            client_profiles = ClientProfile.objects.filter(user=user, is_deleted=False)
            client_ids = list(client_profiles.values_list("client_id", flat=True))

            if client_ids:
                queryset = Project.objects.filter(
                    client_id__in=client_ids, is_deleted=False
                )
            else:
                queryset = Project.objects.none()

        else:
            # Other roles (linguist, translator, reviewer) - deny access
            from rest_framework import status as http_status

            return Response(
                {
                    "status": "error",
                    "message": "You do not have permission to access projects list",
                    "error": "This API is only accessible to Admin and Client users",
                },
                status=http_status.HTTP_403_FORBIDDEN,
            )

        filter_map = {
            "status": "status",
            "client": "client_id",
            "is_deleted": "is_deleted",
            "project_type": "project_type",
        }
        filter_kwargs = {}
        for param, field in filter_map.items():
            value = request.GET.get(param)
            if value is not None:
                # External callers' tenant scope is fixed by the API key +
                # the explicit `client_id` they passed. Don't let them apply
                # additional client filters.
                if param == "client" and is_external_request(request):
                    continue
                filter_kwargs[field] = value

        queryset = queryset.filter(**filter_kwargs)

        # Apply fuzzy search filters
        queryset = self.apply_search_filters(queryset, request)

        ordering = request.GET.get("ordering")
        if ordering:
            queryset = queryset.order_by(ordering)
        else:
            queryset = queryset.order_by("-id")

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)
        if is_external_request(request):
            serializer = ExternalProjectSerializer(page, many=True)
        else:
            serializer = ProjectSerializer(page, many=True)

        # Get pagination metadata
        paginated_response = paginator.get_paginated_response(serializer.data)
        pagination_meta = paginated_response.data.get("pagination", {})

        # Get search information for response
        search_info = self.get_search_info(request)

        response = {
            "status": "success",
            "message": "Projects retrieved successfully",
            "data": serializer.data,
            "meta": {
                "timestamp": str(timezone.now()),
                "request_id": str(uuid.uuid4()),
                "version": "1.0",
                **search_info,
            },
            "pagination": pagination_meta,
        }
        return Response(response)

    def apply_search_filters(self, queryset, request):
        search = request.GET.get("search", "").strip()
        search = request.GET.get("search", "").strip()
        if search:
            queryset = self.apply_project_search(queryset, search)

        created_by = request.GET.get("created_by", "").strip()
        if created_by:
            queryset = self.apply_created_by_search(queryset, created_by)

        client_name = request.GET.get("client_name", "").strip()
        if client_name:
            queryset = self.apply_client_search(queryset, client_name)

        queryset = self.apply_date_filters(queryset, request)

        languages = request.GET.get("languages", "").strip()
        if languages:
            queryset = self.apply_language_search(queryset, languages)

        return queryset

    def apply_project_search(self, queryset, search_query):
        search_filters = Q()
        search_words = search_query.strip().split()

        for word in search_words:
            word_filters = Q()

            # Search in config name and description with case-insensitive matching
            word_filters |= Q(project_name__icontains=word)
            word_filters |= Q(description__icontains=word)

            # Combine all word filters with AND (all words must match)
            search_filters &= word_filters

        return queryset.filter(search_filters)

    def apply_created_by_search(self, queryset, search_query):
        search_filters = Q()

        # Split search query into individual words
        search_words = search_query.strip().split()

        for word in search_words:
            word_filters = Q()

            # Search in user fields with case-insensitive matching
            word_filters |= Q(user__first_name__icontains=word)
            word_filters |= Q(user__last_name__icontains=word)
            word_filters |= Q(user__email__icontains=word)

            # If user has display_name field
            if hasattr(self.request.user, "display_name"):
                word_filters |= Q(user__display_name__icontains=word)

            # Combine all word filters with AND (all words must match)
            search_filters &= word_filters

        return queryset.filter(search_filters)

    def apply_client_search(self, queryset, search_query):
        search_filters = Q()

        # Split search query into individual words
        search_words = search_query.strip().split()

        for word in search_words:
            word_filters = Q()

            # Search in client name with case-insensitive matching
            word_filters |= Q(client__client__name__icontains=word)

            # Combine all word filters with AND (all words must match)
            search_filters &= word_filters

        return queryset.filter(search_filters)

    def apply_date_filters(self, queryset, request):
        filters = Q()

        # Filter by creation date range
        created_at_from = request.query_params.get("created_at_from")
        created_at_to = request.query_params.get("created_at_to")

        if created_at_from:
            filters &= Q(created_at__date__gte=created_at_from)

        if created_at_to:
            filters &= Q(created_at__date__lte=created_at_to)

        return queryset.filter(filters)

    def apply_language_search(self, queryset, search_query):
        search_filters = Q()

        # Split search query into individual words
        search_words = search_query.strip().split()

        for word in search_words:
            word_filters = Q()

            # Search in source and target languages
            word_filters |= Q(source_languages__name__icontains=word)
            word_filters |= Q(source_languages__code__icontains=word)
            word_filters |= Q(target_languages__name__icontains=word)
            word_filters |= Q(target_languages__code__icontains=word)

            # Combine all word filters with AND (all words must match)
            search_filters &= word_filters

        return queryset.filter(search_filters).distinct()

    def get_search_info(self, request):
        search_info = {}

        if request.GET.get("search"):
            search_info["search_query"] = request.GET.get("search")

        if request.GET.get("created_by"):
            search_info["created_by_query"] = request.GET.get("created_by")

        if request.GET.get("client_name"):
            search_info["client_name_query"] = request.GET.get("client_name")

        if request.GET.get("created_at_from"):
            search_info["created_at_from"] = request.GET.get("created_at_from")

        if request.GET.get("created_at_to"):
            search_info["created_at_to"] = request.GET.get("created_at_to")

        if request.GET.get("languages"):
            search_info["languages_query"] = request.GET.get("languages")

        return search_info




class ProjectUpdateAPIView(UpdateAPIView):
    permission_classes = [IsInternalOrHasApiScope.with_scope("projects:write")]
    throttle_classes = [ApiKeyRateThrottle]

    queryset = Project.objects.all()
    serializer_class = ProjectUpdateSerializer
    lookup_field = "id"  # actual field name in the model

    def get_serializer_class(self):
        if is_external_request(self.request):
            return ExternalProjectUpdateSerializer
        return ProjectUpdateSerializer

    def get_object(self):
        project_id = self.kwargs.get("project_id")
        qs = Project.objects.all()
        if is_external_request(self.request):
            accessible = self.request.user.accessible_client_ids()
            if accessible is not None:  # not wildcard
                qs = qs.filter(client__client_id__in=accessible)
        if project_id:
            return get_object_or_404(qs, id=project_id)
        return get_object_or_404(qs, **self.kwargs)

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        if response.status_code in (200, 201):
            # Fire-and-forget partner notification. No-ops unless the project
            # is mqm_books AND the integration flag is on (task self-gates).
            # request.user is None for external/API-key callers; pass that
            # through so the task can send without an identity.
            try:
                from apps.mqm_audible_apis.tasks import notify_project_updated
                user_id = getattr(request.user, "id", None) if request.user else None
                notify_project_updated.delay(self.get_object().id, user_id)
            except Exception:  # noqa: BLE001
                logger.exception(
                    "mqm_audible enqueue failed for project_update=%s",
                    self.kwargs.get("project_id"),
                )
            # External callers get the sanitized read shape after a successful update.
            if is_external_request(request):
                instance = self.get_object()
                response.data = ExternalProjectSerializer(instance).data
        return response




@login_required
def project_logs(request, project_id):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    include_deleted = request.GET.get("include_deleted", "false").lower() == "true"
    level_filter = request.GET.get("level", "")
    step_filter = request.GET.get("step", "")
    log_service = JobLogManagementService(request.user)
    logs = log_service.get_project_logs(project_id, include_deleted)
    if level_filter:
        logs = logs.filter(level=level_filter)
    if step_filter:
        logs = logs.filter(step=step_filter)
    paginator = Paginator(logs, 50)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    step_choices = JobLog.STEP_CHOICES
    level_choices = JobLog.LOG_LEVELS
    context = {
        "config": project,
        "logs": page_obj,
        "step_choices": step_choices,
        "level_choices": level_choices,
        "current_filters": {
            "level": level_filter,
            "step": step_filter,
            "include_deleted": include_deleted,
        },
    }
    return render(request, "lqa/project_logs.html", context)


@login_required
def delete_log(request, log_id):
    if request.method == "POST":
        try:
            log_entry = JobLog.objects.get(id=log_id, job__user=request.user)
            log_entry.soft_delete(deleted_by=request.user)
            return JsonResponse(
                {"success": True, "message": "Log entry deleted successfully"}
            )
        except JobLog.DoesNotExist:
            return JsonResponse({"success": False, "message": "Log entry not found"})
    return JsonResponse({"success": False, "message": "Invalid request"})


@login_required
def restore_log(request, log_id):
    if request.method == "POST":
        try:
            log_entry = JobLog.all_objects.get(
                id=log_id, job__user=request.user, is_deleted=True
            )
            log_entry.restore()
            return JsonResponse(
                {"success": True, "message": "Log entry restored successfully"}
            )
        except JobLog.DoesNotExist:
            return JsonResponse(
                {"success": False, "message": "Deleted log entry not found"}
            )
    return JsonResponse({"success": False, "message": "Invalid request"})


@login_required
def project_analytics(request, project_id):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    total_logs = JobLog.objects.filter(job__project=project).count()
    error_logs = JobLog.objects.filter(job__project=project, level="ERROR").count()
    step_stats = (
        JobLog.objects.filter(job__project=project)
        .values("step")
        .annotate(
            count=models.Count("id"),
            error_count=models.Count("id", filter=models.Q(level="ERROR")),
        )
        .order_by("-count")
    )
    recent_logs = JobLog.objects.filter(job__project=project)[:10]
    context = {
        "config": project,
        "total_logs": total_logs,
        "error_logs": error_logs,
        "step_stats": step_stats,
        "recent_logs": recent_logs,
    }
    return render(request, "lqa/project_analytics.html", context)


