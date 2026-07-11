from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.common.pagination.standard import StandardPagination
from apps.quality.constants import SCORING_MODELS, NORMALIZATION_TYPES
from apps.quality.models import QualityFramework, QualityResult
from apps.quality.serializers import (
    QualityFrameworkSerializer,
    QualityFrameworkCreateSerializer,
    QualityResultSerializer,
)


class ClientJobsQualityListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="List jobs with quality results for a client (paginated)",
        manual_parameters=[
            openapi.Parameter(
                "client_id",
                openapi.IN_PATH,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "page", openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=False
            ),
            openapi.Parameter(
                "page_size", openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=False
            ),
        ],
        responses={
            200: openapi.Response(description="Paginated jobs with quality results")
        },
        tags=["quality - Framework"],
    )
    def get(self, request, client_id: int):
        from apps.jobs.models import Job

        qs = Job.objects.filter(
            project__client_id=client_id, is_deleted=False
        ).order_by("-updated_at")

        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)

        job_ids = [j.id for j in page]
        results = QualityResult.objects.filter(job_id__in=job_ids).order_by(
            "job_id", "stage", "-updated_at"
        )

        latest_by_job_stage = {}
        for res in results:
            key = (res.job_id, res.stage)
            if key not in latest_by_job_stage:
                latest_by_job_stage[key] = res

        payload = []
        for job in page:
            item = {
                "job_id": job.id,
                "ai_processing": (
                    QualityResultSerializer(
                        latest_by_job_stage.get((job.id, "ai_processing"))
                    ).data
                    if latest_by_job_stage.get((job.id, "ai_processing"))
                    else None
                ),
                "translator": (
                    QualityResultSerializer(
                        latest_by_job_stage.get((job.id, "translator"))
                    ).data
                    if latest_by_job_stage.get((job.id, "translator"))
                    else None
                ),
                "reviewer_1": (
                    QualityResultSerializer(
                        latest_by_job_stage.get((job.id, "reviewer_1"))
                    ).data
                    if latest_by_job_stage.get((job.id, "reviewer_1"))
                    else None
                ),
                "reviewer_2": (
                    QualityResultSerializer(
                        latest_by_job_stage.get((job.id, "reviewer_2"))
                    ).data
                    if latest_by_job_stage.get((job.id, "reviewer_2"))
                    else None
                ),
                "arbitrator": (
                    QualityResultSerializer(
                        latest_by_job_stage.get((job.id, "arbitrator"))
                    ).data
                    if latest_by_job_stage.get((job.id, "arbitrator"))
                    else None
                ),
            }
            payload.append(item)

        return paginator.get_paginated_response(payload)


class QualityMetaAPIView(APIView):
    permission_classes = []

    @swagger_auto_schema(
        operation_summary="Quality meta (scoring models and normalization types)",
        responses={200: openapi.Response(description="Meta")},
        tags=["quality - Framework"],
    )
    def get(self, request):
        return Response(
            {
                "scoring_models": SCORING_MODELS,
                "normalization_types": NORMALIZATION_TYPES,
            }
        )


class ClientQualityFrameworkListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Create Quality Framework",
        operation_description="Create a quality framework for the specified client.",
        manual_parameters=[
            openapi.Parameter(
                "client_id",
                openapi.IN_PATH,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Framework name",
                    example="Default EPT",
                ),
                "severity_weights": openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    description="Severity weight mapping",
                    example={"neutral": 0, "minor": 1, "major": 5, "critical": 10},
                ),
                "repeated_error_severity_policy": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    enum=["neutral", "original"],
                    default="neutral",
                    description="How repeated instances of the same underlying issue should be scored",
                ),
                "scoring_model": openapi.Schema(
                    type=openapi.TYPE_STRING, enum=["EPT", "PERCENTAGE"], default="EPT"
                ),
                "normalization_factor": openapi.Schema(
                    type=openapi.TYPE_INTEGER, default=1000
                ),
                "pass_threshold": openapi.Schema(
                    type=openapi.TYPE_NUMBER, description="0-100", example=95.0
                ),
                "max_ept": openapi.Schema(
                    type=openapi.TYPE_NUMBER, nullable=True, example=10.0
                ),
                "is_default": openapi.Schema(type=openapi.TYPE_BOOLEAN, default=False),
            },
        ),
        responses={
            201: openapi.Response(
                description="Created", schema=openapi.Schema(type=openapi.TYPE_OBJECT)
            ),
            400: openapi.Response(
                description="Validation error",
                examples={
                    "application/json": {
                        "name": ["This field is required."],
                        "pass_threshold": ["This field is required."],
                    }
                },
            ),
        },
        tags=["quality - Framework"],
    )
    def post(self, request, client_id: int):
        client = get_object_or_404(Client, id=client_id)
        serializer = QualityFrameworkCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            framework: QualityFramework = QualityFramework.objects.create(
                client=client,
                **serializer.validated_data,
            )
        return Response(
            QualityFrameworkSerializer(framework).data,
            status=status.HTTP_201_CREATED,
        )

    @swagger_auto_schema(
        operation_summary="List Quality Frameworks for client",
        operation_description="List all quality frameworks associated with the specified client.",
        manual_parameters=[
            openapi.Parameter(
                "client_id",
                openapi.IN_PATH,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        responses={
            200: openapi.Response(description="List of frameworks"),
            404: openapi.Response(description="Not Found"),
        },
        tags=["quality - Framework"],
    )
    def get(self, request, client_id: int):
        client = get_object_or_404(Client, id=client_id)
        frameworks = QualityFramework.objects.filter(client=client).order_by(
            "-created_at"
        )
        data = QualityFrameworkSerializer(frameworks, many=True).data
        return Response(data)


class QualityFrameworkDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Update Quality Framework",
        operation_description="Update an existing quality framework by ID.",
        manual_parameters=[
            openapi.Parameter(
                "framework_id",
                openapi.IN_PATH,
                description="Framework ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Framework name",
                    example="Revised EPT",
                ),
                "severity_weights": openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    description="Severity weight mapping",
                    example={"neutral": 0, "minor": 1, "major": 5, "critical": 10},
                ),
                "repeated_error_severity_policy": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    enum=["neutral", "original"],
                    default="neutral",
                    description="How repeated instances of the same underlying issue should be scored",
                ),
                "scoring_model": openapi.Schema(
                    type=openapi.TYPE_STRING, enum=["EPT", "PERCENTAGE"], default="EPT"
                ),
                "normalization_factor": openapi.Schema(
                    type=openapi.TYPE_INTEGER, default=1000
                ),
                "pass_threshold": openapi.Schema(
                    type=openapi.TYPE_NUMBER, description="0-100", example=95.0
                ),
                "max_ept": openapi.Schema(
                    type=openapi.TYPE_NUMBER, nullable=True, example=10.0
                ),
                "is_default": openapi.Schema(type=openapi.TYPE_BOOLEAN, default=False),
            },
        ),
        responses={
            200: openapi.Response(
                description="Updated", schema=openapi.Schema(type=openapi.TYPE_OBJECT)
            ),
            400: openapi.Response(
                description="Validation error",
                examples={
                    "application/json": {
                        "name": ["This field is required."],
                        "pass_threshold": ["This field is required."],
                    }
                },
            ),
            404: openapi.Response(description="Not Found"),
        },
        tags=["quality - Framework"],
    )
    def put(self, request, framework_id: int):
        framework = get_object_or_404(QualityFramework, id=framework_id)
        serializer = QualityFrameworkCreateSerializer(
            instance=framework, data=request.data
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(QualityFrameworkSerializer(framework).data)

    @swagger_auto_schema(
        operation_summary="Delete Quality Framework",
        operation_description="Delete a quality framework by ID.",
        manual_parameters=[
            openapi.Parameter(
                "framework_id",
                openapi.IN_PATH,
                description="Framework ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        responses={
            204: openapi.Response(description="No Content"),
            404: openapi.Response(description="Not Found"),
        },
        tags=["quality - Framework"],
    )
    def delete(self, request, framework_id: int):
        framework = get_object_or_404(QualityFramework, id=framework_id)
        framework.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class QualityFrameworkActivateDeactivateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Activate or deactivate a quality framework",
        operation_description="Set is_active to true or false for a quality framework.",
        manual_parameters=[
            openapi.Parameter(
                "framework_id",
                openapi.IN_PATH,
                description="Framework ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "is_active": openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    description="Active status",
                    example=False,
                ),
            },
            required=["is_active"],
        ),
        responses={
            200: openapi.Response(description="Framework status updated"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Not Found"),
        },
        tags=["quality - Framework"],
    )
    def patch(self, request, framework_id: int):
        framework = get_object_or_404(QualityFramework, id=framework_id)
        is_active = request.data.get("is_active")

        if is_active is None:
            return Response(
                {"detail": "is_active field is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        framework.is_active = bool(is_active)
        framework.save(update_fields=["is_active", "updated_at"])

        return Response(QualityFrameworkSerializer(framework).data)


class QualityFrameworkSetDefaultAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Set framework as default for client",
        operation_description=(
            "Sets the provided framework as default for its client. "
            "Preferred path includes client_id for explicit scoping: /quality/clients/{client_id}/quality-frameworks/{framework_id}/set-default"
        ),
        responses={
            200: openapi.Response(description="Set as default"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Not Found"),
        },
        tags=["quality - Framework"],
    )
    def patch(self, request, framework_id: int, client_id: int = None):
        framework = get_object_or_404(QualityFramework, id=framework_id)
        if client_id is not None and framework.client_id != client_id:
            return Response(
                {"detail": "Framework does not belong to the specified client."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            if framework.is_default:
                # Already default — toggle it off
                framework.is_default = False
                framework.save(update_fields=["is_default", "updated_at"])
            else:
                # Not default — remove other defaults and set this one
                QualityFramework.objects.filter(
                    client=framework.client, is_default=True
                ).update(is_default=False)
                framework.refresh_from_db()
                framework.is_default = True
                framework.save(update_fields=["is_default", "updated_at"])
        return Response(QualityFrameworkSerializer(framework).data)


class ClientDefaultQualityFrameworkAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get client's default quality framework",
        operation_description="Return the default quality framework for the specified client.",
        manual_parameters=[
            openapi.Parameter(
                "client_id",
                openapi.IN_PATH,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        responses={
            200: openapi.Response(description="Default framework"),
            404: openapi.Response(
                description="Default framework not set for this client"
            ),
        },
        tags=["quality - Framework"],
    )
    def get(self, request, client_id: int):
        client = get_object_or_404(Client, id=client_id)
        framework = (
            QualityFramework.objects.filter(client=client, is_default=True)
            .order_by("-updated_at")
            .first()
        )
        if not framework:
            return Response(
                {"detail": "Default framework not set for this client."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(QualityFrameworkSerializer(framework).data)
