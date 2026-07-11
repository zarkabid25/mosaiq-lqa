import logging
import os
import time
from django.core.cache import cache

# Django imports
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404

# Third-party imports
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from fuzzywuzzy import fuzz
import pandas as pd
from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

# Local application imports
from apps.ai_providers.models import AIProvider
from apps.common.decorators.response import (
    handle_exceptions,
    log_api_call,
    validate_request_data,
)
from apps.common.exceptions.custom import ValidationException
from apps.common.permissions.role_based import IsProjectManager
from apps.common.utils.response import ResponseBuilder
from apps.jobs.choices import JOB_CREATION_STEPS, STATUS_CHOICES
from django.conf import settings as django_settings
from apps.jobs.models import Job, JobAgentConfig, JobLog
from apps.jobs.serializers import (
    JobCreateSerializer,
    JobDraftSerializer,
    JobDraftStartSerializer,
    JobListSerializer,
    JobSerializer,
    JobSourceFileSerializer,
    JobUpdateSerializer,
    UndoJobSerializer,
)
from apps.jobs.services.job_start_service import JobStartService
from apps.jobs.services.mqm_audible_dashboard_service import (
    MQMAudibleDashboardService,
)
from apps.jobs.services.undo_service import UndoService
from apps.projects.models import ProjectType
from apps.lqa.models import (
    Arbitrator,
    FirstReview,
    LQAFileProcessing,
    Reviewer2,
    Translation,
)
from apps.lqa.serializers import FileUploadResponseSerializer
from apps.lqa.services.ai_processing_service import AIProcessingService
from apps.lqa.services.queue_priority_service import QueuePriorityService
from apps.lqa.services.queue_service import QueueService
from apps.quality.services.quality_scoring_service import QualityScoringService
from apps.style_guide.models import StyleGuideConfig

# Logger setup
logger = logging.getLogger("apps.jobs.views")


class AgentTypeChoices:
    PRIMARY = "primary"
    SECONDARY = "secondary"


class JobAgentCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    # @swagger_auto_schema(request_body=JobSourceFileSerializer)
    @handle_exceptions("Failed to create job agents")
    @log_api_call()
    @validate_request_data(
        required_fields=[],
        optional_fields=[
            # "created_by"
        ],
    )
    def post(self, request, job_id=None):
        try:
            data = request.data
            agent_1 = data.get("agent1")
            agent_2 = data.get("agent2")
            if not agent_1 and not agent_2:
                raise ValidationException("At least one agent must be provided")

            if not job_id:
                raise ValidationException("Job ID is required")

            job = Job.objects.filter(id=job_id).first()

            if not job:
                logger.error(f"Job with ID {job_id} not found")
                raise ValidationException("Job not found")

            if agent_1 and agent_2:
                provider_1 = AIProvider.objects.filter(
                    id=agent_1.get("provider")
                ).first()
                provider_2 = AIProvider.objects.filter(
                    id=agent_2.get("provider")
                ).first()
                if not provider_1 or not provider_2:
                    raise ValidationException("Both providers must be valid")

                # Get model names (strings now, not FK IDs)
                model_name_1 = agent_1.get("model_name") or agent_1.get("model")
                model_name_2 = agent_2.get("model_name") or agent_2.get("model")
                
                if not model_name_1 or not model_name_2:
                    raise ValidationException("Both model names must be provided")

                agent_1_data = {
                    **agent_1,
                    "job": job,
                    "agent_type": AgentTypeChoices.PRIMARY,
                }

                JobAgentConfig.objects.update_or_create(
                    job=job,
                    agent_type=AgentTypeChoices.PRIMARY,
                    defaults={
                        "provider": provider_1,
                        "model_name": model_name_1,
                        "settings": {
                            "temperature": agent_1.get("temperature", 1),
                            "batchSize": agent_1.get("batchSize", 50),
                        },
                    },
                )
                agent_2_data = {
                    **agent_2,
                    "job": job,
                    "agent_type": AgentTypeChoices.SECONDARY,
                }
                JobAgentConfig.objects.update_or_create(
                    job=job,
                    agent_type=AgentTypeChoices.SECONDARY,
                    defaults={
                        "provider": provider_2,
                        "model_name": model_name_2,
                        "settings": {
                            "temperature": agent_2.get("temperature", 1),
                            "batchSize": agent_2.get("batchSize", 50),
                        },
                    },
                )

                # job.status = STATUS_CHOICES.IN_PROGRESS
                job.current_step = JOB_CREATION_STEPS.COMPLETED
                job.completed_steps = job.completed_steps + [
                    JOB_CREATION_STEPS.JOB_AGENT_CREATION
                ]
                job.save()
                logger.info(f"Job agents created successfully for job ID {job_id}")
            else:
                raise ValidationException("Both agent1 and agent2 must be provided")
            return ResponseBuilder.created(
                data={}, message="Job file successfully"
            ).to_response()

        except ValidationException as ve:
            logger.error(f"Validation error during job agents creation: {str(ve)}")
            return ResponseBuilder.validation_error(
                message=str(ve), error_details={"error": str(ve)}
            ).to_response(status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            logger.error(f"Unexpected error during job creation: {str(e)}")
            raise

class JobCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Create Job",
        operation_description="Create a new job with the specified configuration. The job will be created with 'Ready to Start' status.",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=[
                "job_name",
                "source_language_id",
                "target_language_id",
                "source_column",
                "target_column",
                "file_upload_id",
                "project_id",
                "ai1_provider_id",
                "ai1_model_id",
                "ai2_provider_id",
                "ai2_model_id",
            ],
            properties={
                "job_name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Name of the job",
                    example="testing",
                ),
                "source_language_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Source language ID",
                    example=21,
                ),
                "target_language_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Target language ID",
                    example=7,
                ),
                "source_column": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Source column name for translation",
                    example="string",
                ),
                "target_column": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Target column name for translation",
                    example="string",
                ),
                "file_upload_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="File upload ID from LQA module",
                    example=16,
                ),
                "project_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Project ID that this job belongs to",
                    example=1,
                ),
                "ai1_provider_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="AI provider ID for first AI agent",
                    example=1,
                ),
                "ai1_model_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="AI model ID for first AI agent",
                    example=1,
                ),
                "ai2_provider_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="AI provider ID for second AI agent",
                    example=2,
                ),
                "ai2_model_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="AI model ID for second AI agent",
                    example=2,
                ),
                "term_base_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Term base configuration ID (optional)",
                    example=114,
                ),
                "style_guide_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Style guide configuration ID (optional)",
                    example=1,
                ),
                "reviewer_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Reviewer user ID (optional)",
                    example=54,
                ),
                "translator_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Translator user ID (optional)",
                    example=54,
                ),
                "arbitrator_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Arbitrator user ID (optional)",
                    example=54,
                ),
                "initial_row_number": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="First row (1-based) to include during AI processing (optional)",
                    example=1,
                ),
                "final_row_number": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Last row (1-based) to include during AI processing (optional, use 0 to read to the end)",
                    example=250,
                ),
            },
        ),
        responses={
            201: openapi.Response(description="Job created successfully"),
            400: openapi.Response(description="Bad request - validation error"),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def post(self, request):

        try:
            serializer = JobCreateSerializer(
                data=request.data, context={"request": request}
            )
            if not serializer.is_valid():
                logger.warning(f"Job creation validation failed: {serializer.errors}")
                return ResponseBuilder.error(
                    message="Validation error",
                    error_details=serializer.errors,
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()

            job = serializer.save()
            logger.info(f"Job created successfully: {job.name} (ID: {job.id})")

            # Fire-and-forget partner notification. No-ops unless
            # MQM_AUDIBLE_INTEGRATION_ENABLED is True AND the parent
            # project is an mqm_books one. Without this, downstream
            # notify_job_status_updated calls 404 on the partner side.
            try:
                from apps.mqm_audible_apis.tasks import notify_job_created
                from apps.s3_ingest.selectors import file_source_kind
                from apps.audible_s3.selectors import delivery_object_id_for_file
                source = file_source_kind(job.file_upload_id)
                delivery_object_id = delivery_object_id_for_file(job.file_upload_id)
                notify_job_created.delay(
                    job.id, request.user.id,
                    source=source, delivery_object_id=delivery_object_id,
                )
            except Exception:  # noqa: BLE001
                logger.exception(
                    "mqm_audible enqueue failed for job=%s", job.id,
                )

            return ResponseBuilder.success(
                data={
                    "id": job.id,
                    "name": job.name,
                    "status": job.status,
                    "current_step": job.current_step,
                    "completed_steps": job.completed_steps,
                    "total_words_count": job.total_words_count,
                },
                message="Job created successfully",
                status_code=status.HTTP_201_CREATED,
            ).to_response()

        except Exception as e:
            logger.error(f"Unexpected error during job creation: {str(e)}")
            return ResponseBuilder.error(
                message=f"Failed to create job: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()




class JobDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @handle_exceptions("Failed to retrieve job details")
    @log_api_call()
    def get(self, request, pk):
        job = get_object_or_404(
            Job.objects.select_related(
                "user",  # Job creator (mapped to created_by in serializer)
                "reviewer",
                "translator",
                "arbitrator",
                "project",
                "source_language",
                "target_language",
                "file_upload",  # needed by get_total_segments / get_total_words
            ).prefetch_related(
                "quality_results",  # avoid N+1 in get_quality_framework_scores
            ),
            pk=pk,
        )
        serializer = JobSerializer(job)
        logger.info(f"Retrieved job details for job ID: {pk}")
        return ResponseBuilder.success(
            data=serializer.data,
            message="Job details retrieved successfully",
            status_code=status.HTTP_200_OK,
        ).to_response()

    @handle_exceptions("Failed to update job")
    @log_api_call()
    @validate_request_data(
        required_fields=[],
        optional_fields=["reviewer_id", "translator_id", "arbitrator_id"],
    )
    def patch(self, request, pk):

        job = get_object_or_404(Job, pk=pk)
        serializer = JobCreateSerializer(job, data=request.data, partial=True)

        if not serializer.is_valid():
            logger.warning(f"Job update validation failed: {serializer.errors}")
            return ResponseBuilder.validation_error(
                message="Job update validation failed", error_details=serializer.errors
            ).to_response()

        updated_job = serializer.save()
        response_serializer = JobSerializer(updated_job)

        logger.info(f"Updated job team members for job ID: {pk}")
        return ResponseBuilder.success(
            data=response_serializer.data,
            message="Job team members updated successfully",
            status_code=status.HTTP_200_OK,
        ).to_response()

    @handle_exceptions("Failed to delete job")
    @log_api_call()
    def delete(self, request, pk):

        job = get_object_or_404(Job, pk=pk)
        job.soft_delete(deleted_by=request.user)

        logger.info(f"Soft deleted job ID: {pk}")
        return ResponseBuilder.success(
            data={"id": pk},
            message="Job soft deleted successfully",
            status_code=status.HTTP_200_OK,
        ).to_response()

class MQMAudibleDashboardView(APIView):
    """Post-AI-processing dashboard for ``mqm_books`` jobs.

    Thin view: fetches the Job, gates on ``project.project_type``, delegates
    payload construction to :py:class:`MQMAudibleDashboardService`.
    """

    permission_classes = [IsAuthenticated]

    @handle_exceptions("Failed to retrieve MQM Audible dashboard")
    @log_api_call()
    def get(self, request, pk):
        job = get_object_or_404(
            Job.objects.select_related(
                "user",
                "project",
                "source_language",
                "target_language",
                "file_upload",
            ).prefetch_related("quality_results"),
            pk=pk,
        )

        if job.project is None or job.project.project_type != ProjectType.MQM_BOOKS:
            return ResponseBuilder.error(
                message="This dashboard is only available for mqm_books projects.",
                error_code="PROJECT_TYPE_MISMATCH",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()

        data = MQMAudibleDashboardService.build(job)
        return ResponseBuilder.success(
            data=data,
            message="MQM Audible dashboard retrieved successfully",
        ).to_response()


class JobFileCancelAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Cancel/Remove File from Job",
        operation_description="""
        Detaches the uploaded file from a job and deletes it from the system.
        
        **Process:**
        1. Validates that the job exists and belongs to the authenticated user
        2. Checks if the job has an associated file upload
        3. If other jobs are using the same file, only detaches it from this job (doesn't delete the file)
        4. If no other jobs use the file, deletes the FileUpload record and the physical file from storage
        5. Clears the file_upload, source_column, and target_column fields from the job
        
        **Note:** This action is irreversible. Once a file is deleted, it cannot be recovered.
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to remove file from",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=1,
            )
        ],
        responses={
            200: openapi.Response(
                description="File removed successfully",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "File removed from job successfully",
                        "data": {
                            "job_id": 1,
                            "file_upload_id": 5,
                            "file_name": "example.xlsx",
                            "file_deleted": True,
                            "detached_only": False,
                        },
                    }
                },
            ),
            404: openapi.Response(description="Job not found or no file attached"),
            400: openapi.Response(description="Job is not in draft/pending state"),
        },
        tags=["Job File Management"],
    )
    def delete(self, request, job_id):

        try:
            # Get the job and verify ownership
            job = get_object_or_404(
                Job,
                id=job_id,
                user=request.user,
            )

            # Check if job has a file upload
            if not job.file_upload:
                return ResponseBuilder.error(
                    message="No file attached to this job",
                    status_code=status.HTTP_404_NOT_FOUND,
                ).to_response()

            # Store file info before deletion
            file_upload = job.file_upload
            file_upload_id = file_upload.id
            file_name = file_upload.file_name
            file_path = file_upload.file_source.name if file_upload.file_source else None

            logger.info(
                f"Attempting to remove file {file_name} (ID: {file_upload_id}) from job {job_id}"
            )

            # Check if other jobs are using this file
            other_jobs_count = Job.objects.filter(
                file_upload=file_upload
            ).exclude(id=job_id).count()

            file_deleted = False
            detached_only = False

            if other_jobs_count > 0:
                # Other jobs are using this file, only detach from this job
                logger.info(
                    f"File {file_name} is used by {other_jobs_count} other job(s). Only detaching from job {job_id}."
                )
                detached_only = True
            else:
                # No other jobs use this file, safe to delete
                logger.info(
                    f"No other jobs use file {file_name}. Proceeding with deletion."
                )

                # Delete the physical file from storage
                if file_path and file_upload.file_source:
                    try:
                        if default_storage.exists(file_path):
                            default_storage.delete(file_path)
                            file_deleted = True
                            logger.info(f"Deleted file from storage: {file_path}")
                        else:
                            logger.warning(
                                f"File not found in storage: {file_path}"
                            )
                    except Exception as e:
                        logger.error(
                            f"Error deleting file {file_path} from storage: {str(e)}"
                        )
                        # Continue with database deletion even if file deletion fails

                # Delete the FileUpload record
                file_upload.delete()
                logger.info(f"Deleted FileUpload record (ID: {file_upload_id})")

            # Detach file from job and clear related columns
            job.file_upload = None
            job.source_column = None
            job.target_column = None
            job.save(update_fields=["file_upload", "source_column", "target_column"])

            logger.info(
                f"Successfully removed file {file_name} from job {job_id}. "
                f"File deleted: {file_deleted}, Detached only: {detached_only}"
            )

            return ResponseBuilder.success(
                data={
                    "job_id": job_id,
                    "file_upload_id": file_upload_id,
                    "file_name": file_name,
                    "file_deleted": file_deleted,
                    "detached_only": detached_only,
                },
                message="File removed from job successfully",
            ).to_response()

        except Http404:
            return ResponseBuilder.error(
                message="Job not found or you don't have permission to access it",
                status_code=status.HTTP_404_NOT_FOUND,
            ).to_response()
        except Exception as e:
            logger.error(f"Error removing file from job {job_id}: {str(e)}")
            return ResponseBuilder.error(
                message=f"Failed to remove file: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()


class JobListAPIView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    queryset = Job.objects.select_related(
        "project",
        "source_language",
        "target_language",
        "user",
        "reviewer",
        "translator",
        "arbitrator",
        "file_upload",
        "term_base",
    ).prefetch_related("quality_results")
    serializer_class = JobListSerializer

class JobSourceFileUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(request_body=JobSourceFileSerializer)
    @handle_exceptions("Failed to create job")
    @log_api_call()
    @validate_request_data(
        required_fields=[
            "name",
            "src_column",
            "trg_column",
            "is_include_hidden_rows",
            "file",
            "job",
        ],
        optional_fields=["created_by"],
    )
    def post(self, request):

        try:
            serializer = JobSourceFileSerializer(data=request.data)
            if not serializer.is_valid():
                logger.warning(f"Job file validation failed: {serializer.errors}")
                return ResponseBuilder.validation_error(
                    message="Job file validation failed",
                    error_details=serializer.errors,
                ).to_response()
            job_file = serializer.save(created_by=request.user)
            job = Job.objects.get(id=request.data.get("job"))
            job.src_file = job_file
            job.current_step = JOB_CREATION_STEPS.TERM_BASE_STEP
            job.completed_steps.append(JOB_CREATION_STEPS.UPLOAD_SRC_FILE)
            job.save()
            if not job:
                logger.error(f"Job with ID {request.data.get('job')} not found")
                return ResponseBuilder.not_found(message="Job not found").to_response()
            return ResponseBuilder.created(
                data={
                    "id": job.id,
                    "name": job.name,
                    "current_step": job.current_step,
                    "completed_steps": job.completed_steps,
                },
                message="Job file successfully",
            ).to_response()

        except Exception as e:
            logger.error(f"Unexpected error during job creation: {str(e)}")
            raise



class JobStyleGuideCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(request_body=JobSerializer)
    @handle_exceptions("Failed to assign style guide to job")
    @log_api_call()
    @validate_request_data(
        required_fields=["job_id", "style_guide_id"], optional_fields=["created_by"]
    )
    def post(self, request):

        try:
            job_id = request.data.get("job_id")
            style_guide_id = request.data.get("style_guide_id")

            # Get the job
            try:
                job = Job.objects.get(id=job_id)
            except Job.DoesNotExist:
                logger.error(f"Job with ID {job_id} not found")
                return ResponseBuilder.not_found(message="Job not found").to_response()

            # Check if style guide exists
            try:
                style_guide_config = StyleGuideConfig.objects.get(id=style_guide_id)
            except StyleGuideConfig.DoesNotExist:
                logger.error(f"Style guide with ID {style_guide_id} not found")
                return ResponseBuilder.not_found(
                    message="Style guide not found"
                ).to_response()

            # Update the job's style guide
            job.style_guide_file = style_guide_config
            job.save()

            logger.info(
                f"Style guide assigned to job successfully: Job ID {job_id}, Style Guide ID {style_guide_id}"
            )
            return ResponseBuilder.success(
                data={
                    "job_id": job.id,
                    "job_name": job.name,
                    "style_guide_id": style_guide_config.id,
                    "style_guide_name": style_guide_config.name,
                },
                message="Style guide assigned to job successfully",
            ).to_response()
        except Exception as e:
            logger.error(f"Unexpected error during style guide assignment: {str(e)}")
            return ResponseBuilder.error(
                message="Failed to assign style guide to job",
                error_details={"error": str(e)},
            ).to_response()

class JobUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Update Job",
        operation_description="""
        Update an existing job with the specified configuration. 
        All fields are optional - only the fields provided in the request will be updated.
        
        **Note:** You cannot update jobs that are currently running or completed.
        """,
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "job_name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Name of the job",
                    example="Updated Job Name",
                ),
                "description": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Job description",
                    example="Updated job description",
                ),
                "source_language_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Source language ID",
                    example=21,
                ),
                "target_language_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Target language ID",
                    example=7,
                ),
                "source_column": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Source column name for translation",
                    example="source_text",
                ),
                "target_column": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Target column name for translation",
                    example="target_text",
                ),
                "file_upload_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="File upload ID from LQA module",
                    example=16,
                ),
                "project_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Project ID that this job belongs to",
                    example=1,
                ),
                "ai1_provider_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="AI provider ID for first AI agent (from /api/ai-providers/)",
                    example=1,
                ),
                "ai1_model_name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="AI model name for first AI agent (string, e.g., 'gpt-4', 'claude-opus-4.5') - get from /api/ai-providers/{id}/models/",
                    example="gpt-4",
                ),
                "ai2_provider_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="AI provider ID for second AI agent (from /api/ai-providers/)",
                    example=2,
                ),
                "ai2_model_name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="AI model name for second AI agent (string, e.g., 'gpt-4', 'claude-opus-4.5') - get from /api/ai-providers/{id}/models/",
                    example="claude-opus-4.5",
                ),
                "term_base_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Term base configuration ID (optional, use null to remove)",
                    example=114,
                ),
                "style_guide_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Style guide configuration ID (optional, use null to remove)",
                    example=1,
                ),
                "reviewer_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Reviewer user ID (optional, use null to remove)",
                    example=54,
                ),
                "translator_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Translator user ID (optional, use null to remove)",
                    example=54,
                ),
                "arbitrator_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Arbitrator user ID (optional, use null to remove)",
                    example=54,
                ),
                "initial_row_number": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="First row (1-based) to include during AI processing",
                    example=1,
                ),
                "final_row_number": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Last row (1-based) to include during AI processing (use 0 to read to the end)",
                    example=250,
                ),
            },
        ),
        responses={
            200: openapi.Response(
                description="Job updated successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Job updated successfully",
                        "data": {
                            "id": 123,
                            "name": "Updated Job Name",
                            "status": "ready",
                            "current_step": "basic_step",
                            "completed_steps": ["basic_step"],
                            "total_words_count": 1000,
                        },
                    }
                },
            ),
            400: openapi.Response(description="Bad request - validation error"),
            401: openapi.Response(description="Authentication required"),
            404: openapi.Response(description="Job not found"),
            403: openapi.Response(
                description="Cannot update job - job is running or completed"
            ),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def patch(self, request, job_id):

        try:
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            non_updatable_statuses = [
                "running",
                "ai1_processing",
                "ai2_processing",
                "completed",
            ]
            if job.status in non_updatable_statuses:
                logger.warning(
                    f"Attempt to update job {job_id} with status '{job.status}'"
                )
                return ResponseBuilder.error(
                    message=f"Cannot update job with status '{job.status}'. Only jobs with status 'pending', 'ready', or 'failed' can be updated.",
                    status_code=status.HTTP_403_FORBIDDEN,
                ).to_response()

            serializer = JobUpdateSerializer(
                job, data=request.data, partial=True, context={"request": request}
            )

            if not serializer.is_valid():
                logger.warning(f"Job update validation failed: {serializer.errors}")
                return ResponseBuilder.error(
                    message="Validation error",
                    error_details=serializer.errors,
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()

            updated_job = serializer.save()
            logger.info(
                f"Job updated successfully: {updated_job.name} (ID: {updated_job.id})"
            )

            return ResponseBuilder.success(
                data={
                    "id": updated_job.id,
                    "name": updated_job.name,
                    "status": updated_job.status,
                    "current_step": updated_job.current_step,
                    "completed_steps": updated_job.completed_steps,
                    "total_words_count": updated_job.total_words_count,
                },
                message="Job updated successfully",
                status_code=status.HTTP_200_OK,
            ).to_response()

        except Exception as e:
            logger.error(f"Unexpected error during job update: {str(e)}")
            return ResponseBuilder.error(
                message=f"Failed to update job: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()


@swagger_auto_schema(
    method="post",
    tags=["AI Processing"],
    operation_description="""
    **Start AI Processing for Multiple Jobs**
    
    This endpoint initiates the AI processing workflow for multiple jobs.
    Each job will be loaded into a DataFrame and prepared for AI processing.
    
    **Workflow:**
    1. Loads each job's translation file into a DataFrame
    2. Adds segment IDs for tracking
    3. Prepares each job for AI processing
    4. Initiates the MosAIQ-LQA AI processing pipeline for all jobs
    
    **Prerequisites:**
    - Jobs must be in 'pending' or 'ready' status
    - Jobs must have valid translation files uploaded
    - Source and target columns must be configured
    - AI processing status must not be 'in-progress' or 'completed'
    
    **AI Processing Stages:**
    - AI1 Processing: Initial LQA analysis
    - AI2 Processing: Review and correction
    - Reviewer 1: Human review (if errors found)
    - Translator: Translation updates (if needed)
    - Reviewer 2: Second review
    - Arbitrator: Final decision
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["job_ids"],
        properties={
            "job_ids": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_INTEGER),
                description="List of job IDs to start AI processing for",
                example=[102, 103, 104],
            )
        },
    ),
    responses={
        200: openapi.Response(
            description="AI Processing started successfully",
            examples={
                "application/json": {
                    "success": True,
                    "data": {
                        "successful_jobs": [
                            {
                                "job_id": 102,
                                "job_name": "Sample Translation Job 1",
                                "status": "ai1_processing",
                                "total_segments": 150,
                                "file_path": "/path/to/translation_file1.parquet",
                                "processing_record_id": "proc_12345",
                                "task_id": "celery-task-12345",
                                "message": "AI processing started successfully",
                            },
                            {
                                "job_id": 103,
                                "job_name": "Sample Translation Job 2",
                                "status": "ai1_processing",
                                "total_segments": 200,
                                "file_path": "/path/to/translation_file2.parquet",
                                "processing_record_id": "proc_12346",
                                "task_id": "celery-task-12346",
                                "message": "AI processing started successfully",
                            },
                        ],
                        "failed_jobs": [],
                        "total_processed": 2,
                        "total_successful": 2,
                        "total_failed": 0,
                    },
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Invalid job_ids or AI processing cannot be started",
            examples={
                "application/json": {
                    "success": False,
                    "data": {
                        "successful_jobs": [],
                        "failed_jobs": [
                            {
                                "job_id": 102,
                                "error": "AI processing cannot be started. Current AI status: in-progress",
                            }
                        ],
                        "total_processed": 1,
                        "total_successful": 0,
                        "total_failed": 1,
                    },
                }
            },
        ),
        404: openapi.Response(
            description="Jobs not found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "No valid jobs found. Some job IDs may not exist or be inaccessible",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error during AI processing start",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Internal server error: Failed to load translation file",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_ai_processing_api(request):

    start_time = time.time()

    try:
        # Get job_ids from request
        job_ids = request.data.get("job_ids")

        if not job_ids:
            return Response(
                {"success": False, "error": "job_ids is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate job_ids is a list
        if not isinstance(job_ids, list):
            return Response(
                {"success": False, "error": "job_ids must be a list of integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate each job_id is an integer
        try:
            job_ids = [int(job_id) for job_id in job_ids]
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "All job_ids must be valid integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not job_ids:
            return Response(
                {"success": False, "error": "At least one job_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Process each job
        successful_jobs = []
        failed_jobs = []

        for job_id in job_ids:
            job_start_time = time.time()

            try:
                # Step 1: Get job (should be fast)
                step1_start = time.time()
                try:
                    job = Job.objects.get(id=job_id, is_deleted=False)
                    step1_time = time.time() - step1_start
                except Job.DoesNotExist:
                    failed_jobs.append(
                        {"job_id": job_id, "error": f"Job with ID {job_id} not found"}
                    )
                    continue

                # Step 2: Validate job status and queue (should be fast)
                step2_start = time.time()

                # Check if AI processing can be started based on ai_processing_status
                if job.ai_processing_status not in ["pending", "failed", None]:
                    step2_time = time.time() - step2_start
                    failed_jobs.append(
                        {
                            "job_id": job_id,
                            "error": f"AI processing cannot be started. Current AI status: {job.ai_processing_status}",
                        }
                    )
                    continue

                # Check if job is already in queue
                from apps.lqa.models import AIProcessingQueue

                existing_queue_entry = AIProcessingQueue.objects.filter(
                    job=job, status__in=["pending", "processing"]
                ).first()

                if existing_queue_entry:
                    step2_time = time.time() - step2_start
                    failed_jobs.append(
                        {
                            "job_id": job_id,
                            "error": f"Job is already in queue with status: {existing_queue_entry.status}",
                        }
                    )
                    continue

                step2_time = time.time() - step2_start

                # Step 3: Start the job using the service (this is where the bottleneck likely is)
                step3_start = time.time()

                result = JobStartService.start_job(job_id)

                step3_time = time.time() - step3_start

                if result["success"]:
                    from apps.jobs.services.job_processing_logger import JobProcessingLogger
                    jpl = JobProcessingLogger(job_id=job_id, actor=request.user)
                    jpl.log_job_initiated(extra={
                        "total_segments": result.get("total_segments", 0),
                        "term_base_enabled": result.get("term_base_enabled", False),
                    })

                    updated_job = Job.objects.get(id=job_id, is_deleted=False)

                    successful_jobs.append(
                        {
                            "job_id": result["job_id"],
                            "job_name": result["job_name"],
                            "status": result["status"],
                            "total_segments": result["total_segments"],
                            "file_path": result["file_path"],
                            "processing_record_id": result["processing_record_id"],
                            "message": result["message"],
                            "task_id": updated_job.ai_processing_task_id,
                            "performance_metrics": {
                                "job_processing_time": f"{time.time() - job_start_time:.3f}s",
                                "job_lookup_time": f"{step1_time:.3f}s",
                                "validation_time": f"{step2_time:.3f}s",
                                "processing_time": f"{step3_time:.3f}s",
                                "term_base_matches": result.get("term_base_matches", 0),
                                "term_base_enabled": result.get(
                                    "term_base_enabled", False
                                ),
                                "ai_processing_started": result.get(
                                    "ai_processing_started", False
                                ),
                            },
                        }
                    )
                else:
                    failed_jobs.append({"job_id": job_id, "error": result["error"]})

            except Exception as e:
                failed_jobs.append(
                    {
                        "job_id": job_id,
                        "error": f"Internal error processing job: {str(e)}",
                    }
                )

        total_time = time.time() - start_time

        # Determine overall success
        overall_success = len(successful_jobs) > 0

        response_data = {
            "successful_jobs": successful_jobs,
            "failed_jobs": failed_jobs,
            "total_processed": len(job_ids),
            "total_successful": len(successful_jobs),
            "total_failed": len(failed_jobs),
            "performance_metrics": {"total_api_time": f"{total_time:.3f}s"},
        }

        # Return appropriate status code
        if overall_success:
            if len(failed_jobs) > 0:
                # Some succeeded, some failed - return 200 with details
                return Response(
                    {"success": True, "data": response_data}, status=status.HTTP_200_OK
                )
            else:
                # All succeeded
                return Response(
                    {"success": True, "data": response_data}, status=status.HTTP_200_OK
                )
        else:
            # All failed
            return Response(
                {"success": False, "data": response_data},
                status=status.HTTP_400_BAD_REQUEST,
            )

    except Exception as e:
        total_time = time.time() - start_time
        return Response(
            {
                "success": False,
                "error": f"Internal server error: {str(e)}",
                "performance_metrics": {"total_api_time": f"{total_time:.3f}s"},
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="post",
    tags=["AI Processing"],
    operation_description="""
    **Restart Failed AI Processing**
    
    This endpoint allows you to restart AI processing for a job that has failed.
    Only jobs with `ai_processing_status = 'failed'` can be restarted.
    
    **Use Cases:**
    - AI processing failed due to API rate limits
    - AI processing failed due to network issues
    - AI processing failed due to model errors
    - Manual restart after fixing configuration issues
    
    **What Happens:**
    1. Validates that the job can be restarted
    2. Resets the AI processing status to 'pending'
    3. Initiates a new AI processing task via Celery
    4. The job will go through the complete AI processing workflow again
    
    **Prerequisites:**
    - Job must exist and be accessible
    - Job must have `ai_processing_status = 'failed'`
    - User must have permission to restart the job
    
    **Note:** This will restart the entire AI processing workflow from the beginning.
    Any previous AI processing results will be preserved but may be overwritten.
    """,
    manual_parameters=[
        openapi.Parameter(
            "job_id",
            openapi.IN_PATH,
            description="ID of the job to restart AI processing for",
            type=openapi.TYPE_INTEGER,
            required=True,
            example=102,
        )
    ],
    responses={
        200: openapi.Response(
            description="AI Processing restarted successfully",
            examples={
                "application/json": {
                    "success": True,
                    "message": "AI processing restarted successfully for job 102",
                    "data": {
                        "job_id": 102,
                        "job_name": "Sample Translation Job",
                        "ai_processing_status": "pending",
                        "task_id": "celery_task_12345",
                    },
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Job cannot be restarted",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Job is not in a failed state and cannot be restarted",
                }
            },
        ),
        404: openapi.Response(
            description="Job not found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Job with ID 102 not found",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error during restart",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Internal server error: Failed to restart AI processing",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def restart_ai_processing_api(request, job_id):

    try:
        # Validate job_id
        try:
            job_id = int(job_id)
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "Invalid job ID"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the job
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": f"Job with ID {job_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Check if job can be restarted (either ai_processing_status='failed' or status='ai_failed')
        ai_processing_failed = (
            job.ai_processing_status == "failed" or job.status == "ai_failed"
        )

        if not ai_processing_failed:
            return Response(
                {
                    "success": False,
                    "error": f"Job is not in a failed state and cannot be restarted. Current AI status: {job.ai_processing_status}, Main status: {job.status}",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update job status to pending and reset main status from 'ai_failed' to 'running'
        job.ai_processing_status = "pending"
        if job.status == "ai_failed":
            job.status = "running"
        job.save()

        # Add job to AI processing queue instead of starting directly
        from apps.lqa.services.queue_service import QueueService

        queue_result = QueueService.add_job_to_queue(job.id, priority=2)

        if queue_result["success"]:
            return Response(
                {
                    "success": True,
                    "message": f"AI processing restarted successfully for job {job_id} and added to queue",
                    "data": {
                        "job_id": job.id,
                        "job_name": job.name,
                        "ai_processing_status": job.ai_processing_status,
                        "queue_entry": queue_result.get("queue_entry", {}),
                    },
                },
                status=status.HTTP_200_OK,
            )
        else:
            return Response(
                {
                    "success": False,
                    "error": f'Failed to add job to queue: {queue_result.get("error", "Unknown error")}',
                    "data": {
                        "job_id": job.id,
                        "job_name": job.name,
                        "ai_processing_status": job.ai_processing_status,
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    except Exception as e:
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def stop_ai_processing(request, job_id):


    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response({"success": False, "error": "Job not found"}, status=status.HTTP_404_NOT_FOUND)

    if job.ai_processing_status != "in-progress":
        return Response(
            {"success": False, "error": f"Job is not processing (current status: {job.ai_processing_status})"},
            status=status.HTTP_409_CONFLICT,
        )

    cache.set(f"lqa:job:{job_id}:stop", "1", timeout=3600)
    logger.info("Stop signal sent for job %d by user %s", job_id, request.user)

    from apps.jobs.services.job_processing_logger import JobProcessingLogger
    jpl = JobProcessingLogger(job_id=job_id, actor=request.user)
    jpl.log_job_paused(reason="user_request")

    import time
    MAX_WAIT = 60  # seconds
    POLL_INTERVAL = 1  # second
    elapsed = 0
    final_status = "in-progress"
    while elapsed < MAX_WAIT:
        time.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL
        job.refresh_from_db(fields=["ai_processing_status"])
        final_status = job.ai_processing_status
        if final_status != "in-progress":
            break

    if final_status == "in-progress":
        # Timed out — task hasn't stopped yet
        return Response({
            "success": True,
            "job_id": job_id,
            "message": "Stop signal sent but task has not stopped yet. It may take longer to finish current batch.",
            "status": final_status,
            "timed_out": True,
        })

    return Response({
        "success": True,
        "job_id": job_id,
        "message": f"Processing stopped. Job is now '{final_status}'.",
        "status": final_status,
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def resume_ai_processing(request, job_id):
    """
    Resume a paused AI processing job from its last checkpoint.

    Requires the job to be in 'paused' or 'model_failed' state.
    Context data must still be in Redis (24h TTL from initial start).
    """
    from django.core.cache import cache
    from apps.lqa.tasks import ai_processing_task

    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response({"success": False, "error": "Job not found"}, status=status.HTTP_404_NOT_FOUND)

    if job.ai_processing_status not in ("paused", "model_failed"):
        return Response(
            {"success": False, "error": f"Job must be in 'paused' or 'model_failed' state to resume (current: {job.ai_processing_status})"},
            status=status.HTTP_409_CONFLICT,
        )

    context_data = cache.get(f"lqa:job:{job_id}:context")
    if not context_data:
        return Response(
            {"success": False, "error": "Context data has expired (>24h). Please re-queue the job."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Clear stop flag if it was set
    cache.delete(f"lqa:job:{job_id}:stop")

    # Dispatch task first so we have the new task ID before touching job status.
    # This order prevents a race where a poll sees SUCCESS old task + in-progress
    # job status and auto-completes the queue entry before celery_task_id is updated.
    # context_data is NOT passed in the message — the task loads it from Redis.
    task = ai_processing_task.apply_async(
        args=[job_id],
        kwargs={"resume": True},
        queue="ai",
        priority=9,
    )

    # Ensure the queue entry is in "processing" status with the new task ID.
    # It may have been auto-completed (status="completed") by a previous poll bug,
    # so we reset it regardless of current status.
    from apps.lqa.models import AIProcessingQueue
    updated = AIProcessingQueue.objects.filter(job_id=job_id, status="processing").update(
        celery_task_id=task.id
    )
    if not updated:
        # Queue entry was already completed — reset it back to processing
        AIProcessingQueue.objects.filter(job_id=job_id).order_by("-id").update(
            status="processing",
            celery_task_id=task.id,
            completed_at=None,
            error_message=None,
        )

    # Now safe to flip job status — polls will see the new PENDING task, not old SUCCESS
    job.ai_processing_status = "in-progress"
    job.ai_processing_task_id = task.id
    job.save(update_fields=["ai_processing_status", "ai_processing_task_id"])

    a1_done = cache.get(f"lqa:job:{job_id}:a1_done") or []
    a2_done = cache.get(f"lqa:job:{job_id}:a2_done") or []

    from apps.jobs.services.job_processing_logger import JobProcessingLogger
    jpl = JobProcessingLogger(job_id=job_id, actor=request.user)
    jpl.log_job_resumed(extra={"a1_done": len(a1_done), "a2_done": len(a2_done), "task_id": task.id})

    logger.info("Job %d resumed from checkpoint by user %s (a1=%d, a2=%d)", job_id, request.user, len(a1_done), len(a2_done))
    return Response({
        "success": True,
        "job_id": job_id,
        "task_id": task.id,
        "checkpoint": {"a1_done": len(a1_done), "a2_done": len(a2_done)},
        "message": f"Processing resumed from checkpoint ({len(a1_done)} Agent-1 segments already done).",
    })


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def switch_ai_model(request, job_id):
    """
    Switch the AI model after a model_failed state, then resume from checkpoint.

    Body:
        agent      (str):  "ai1" or "ai2"
        model_name (str):  New model name (e.g. "gpt-4o", "claude-opus-4-5")
        provider_id (int): Optional — new AIProvider FK
    """
    from django.core.cache import cache
    from apps.lqa.tasks import ai_processing_task

    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response({"success": False, "error": "Job not found"}, status=status.HTTP_404_NOT_FOUND)

    if job.ai_processing_status != "model_failed":
        return Response(
            {"success": False, "error": f"Job must be in 'model_failed' state to switch model (current: {job.ai_processing_status})"},
            status=status.HTTP_409_CONFLICT,
        )

    agent = request.data.get("agent")
    model_name = request.data.get("model_name", "").strip()
    provider_id = request.data.get("provider_id")

    if agent not in ("ai1", "ai2") or not model_name:
        return Response(
            {"success": False, "error": "Required: agent ('ai1' or 'ai2') and model_name"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Update model on the job
    update_fields = ["ai_processing_status", "ai_failure_reason"]
    if agent == "ai1":
        job.ai1_model_name = model_name
        update_fields.append("ai1_model_name")
        if provider_id:
            job.ai1_provider_id = provider_id
            update_fields.append("ai1_provider_id")
    else:
        job.ai2_model_name = model_name
        update_fields.append("ai2_model_name")
        if provider_id:
            job.ai2_provider_id = provider_id
            update_fields.append("ai2_provider_id")

    job.ai_failure_reason = None
    job.save(update_fields=[f for f in update_fields if f != "ai_processing_status"])

    context_data = cache.get(f"lqa:job:{job_id}:context")
    if not context_data:
        return Response(
            {"success": False, "error": "Context data has expired (>24h). Please re-queue the job."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Clear stop flag
    cache.delete(f"lqa:job:{job_id}:stop")

    # Dispatch task first, then update queue entry celery_task_id, then flip job status.
    # This order prevents the auto-complete race condition.
    # context_data is NOT passed in the message — the task loads it from Redis.
    task = ai_processing_task.apply_async(
        args=[job_id],
        kwargs={"resume": True},
        queue="ai",
        priority=9,
    )

    from apps.lqa.models import AIProcessingQueue
    updated = AIProcessingQueue.objects.filter(job_id=job_id, status="processing").update(
        celery_task_id=task.id
    )
    if not updated:
        AIProcessingQueue.objects.filter(job_id=job_id).order_by("-id").update(
            status="processing",
            celery_task_id=task.id,
            completed_at=None,
            error_message=None,
        )

    job.ai_processing_status = "in-progress"
    job.ai_processing_task_id = task.id
    job.save(update_fields=["ai_processing_status", "ai_processing_task_id"])

    a1_done = cache.get(f"lqa:job:{job_id}:a1_done") or []
    a2_done = cache.get(f"lqa:job:{job_id}:a2_done") or []

    from apps.jobs.services.job_processing_logger import JobProcessingLogger
    old_model = job.ai_failure_model or "unknown"
    jpl = JobProcessingLogger(job_id=job_id, actor=request.user)
    jpl.log_model_switched(agent=agent, old_model=old_model, new_model=model_name, extra={
        "provider_id": provider_id, "a1_done": len(a1_done), "a2_done": len(a2_done),
    })

    logger.info("Job %d: switched Agent-%s model to '%s', resuming (a1=%d, a2=%d done)",
                job_id, agent[-1], model_name, len(a1_done), len(a2_done))
    return Response({
        "success": True,
        "job_id": job_id,
        "task_id": task.id,
        "agent": agent,
        "new_model": model_name,
        "checkpoint": {"a1_done": len(a1_done), "a2_done": len(a2_done)},
        "message": f"Model switched to '{model_name}' and processing resumed from checkpoint.",
    })


@swagger_auto_schema(
    method="get",
    tags=["AI Processing"],
    operation_description="""
    **Get AI Processing Progress for One or More Jobs**
    
    This endpoint returns the current AI processing progress for one or more jobs.
    It provides detailed progress information including percentage completion,
    current step, and segment processing statistics.
    
    **Usage:**
    - Single job: `/api/jobs/102/ai-processing/progress/`
    - Multiple jobs: `/api/jobs/102/ai-processing/progress/?additional_jobs=103,104`
    
    **Progress Information:**
    - Overall percentage completion
    - Current processing step
    - Segment statistics (total, processed, remaining, successful, failed)
    - Celery task status and information
    """,
    manual_parameters=[
        openapi.Parameter(
            "job_id",
            openapi.IN_PATH,
            description="Primary Job ID to get progress for",
            type=openapi.TYPE_INTEGER,
            required=True,
            example=102,
        ),
        openapi.Parameter(
            "additional_jobs",
            openapi.IN_QUERY,
            description="Comma-separated list of additional job IDs (optional)",
            type=openapi.TYPE_STRING,
            required=False,
            example="103,104",
        ),
    ],
    responses={
        200: openapi.Response(
            description="Progress information retrieved successfully",
            examples={
                "application/json": {
                    "success": True,
                    "data": {
                        "jobs_progress": [
                            {
                                "job_id": 102,
                                "job_name": "Sample Translation Job",
                                "ai_processing_status": "in-progress",
                                "current_stage": "AI Processing",
                                "progress": {
                                    "percentage": 45.5,
                                    "current_step": "Processing segments",
                                    "segments": {
                                        "total": 100,
                                        "processed": 45,
                                        "remaining": 55,
                                        "successful": 42,
                                        "failed": 3,
                                    },
                                },
                                "task_info": {
                                    "task_id": "celery-task-12345",
                                    "task_status": "PROGRESS",
                                },
                            }
                        ],
                        "summary": {
                            "total_jobs": 1,
                            "completed": 0,
                            "in_progress": 1,
                            "failed": 0,
                            "pending": 0,
                            "overall_progress": 45.5,
                        },
                    },
                }
            },
        ),
        404: openapi.Response(
            description="Job not found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Job with ID 102 not found",
                }
            },
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_ai_processing_progress_unified(request, job_id=None):
    """
    Get AI processing progress for one or more jobs

    Path Parameters:
    - job_id: Primary Job ID to get progress for

    Query Parameters:
    - additional_jobs: Comma-separated list of additional job IDs (optional)

    Returns:
    - Progress information for the specified job(s)
    - Summary statistics if multiple jobs
    """
    try:
        # Collect all job IDs
        job_ids = [job_id] if job_id else []

        # Add additional jobs from query parameter
        additional_jobs_param = request.GET.get("additional_jobs")
        if additional_jobs_param:
            try:
                additional_jobs = [
                    int(job_id.strip())
                    for job_id in additional_jobs_param.split(",")
                    if job_id.strip()
                ]
                job_ids.extend(additional_jobs)
            except ValueError:
                return Response(
                    {
                        "success": False,
                        "error": 'Invalid additional_jobs format. Use comma-separated integers (e.g., "103,104")',
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if not job_ids:
            return Response(
                {"success": False, "error": "At least one job ID is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Remove duplicates while preserving order
        job_ids = list(dict.fromkeys(job_ids))

        # If only one job, return single job format for backward compatibility
        if len(job_ids) == 1:
            progress_data = AIProcessingService.get_processing_status(job_ids[0])

            if not progress_data.get("success"):
                return Response(progress_data, status=status.HTTP_404_NOT_FOUND)

            return Response(progress_data, status=status.HTTP_200_OK)

        # Multiple jobs - return array format with summary
        jobs_progress = []
        summary = {
            "total_jobs": len(job_ids),
            "completed": 0,
            "in_progress": 0,
            "failed": 0,
            "pending": 0,
            "overall_progress": 0,
        }

        total_percentage = 0
        valid_jobs = 0

        for job_id in job_ids:
            progress_data = AIProcessingService.get_processing_status(job_id)

            if progress_data.get("success"):
                jobs_progress.append(progress_data)

                # Update summary
                ai_status = progress_data.get("ai_processing_status", "pending")
                if ai_status == "completed":
                    summary["completed"] += 1
                elif ai_status == "in-progress":
                    summary["in_progress"] += 1
                elif ai_status == "failed":
                    summary["failed"] += 1
                else:
                    summary["pending"] += 1

                # Calculate overall progress
                percentage = progress_data.get("progress", {}).get("percentage", 0)
                total_percentage += percentage
                valid_jobs += 1
            else:
                # Job not found or error
                jobs_progress.append(
                    {
                        "success": False,
                        "job_id": job_id,
                        "error": progress_data.get("error", "Job not found"),
                    }
                )

        # Calculate overall progress percentage
        if valid_jobs > 0:
            summary["overall_progress"] = round(total_percentage / valid_jobs, 2)

        # Determine if we found any valid jobs
        if valid_jobs == 0:
            return Response(
                {"success": False, "error": "No valid jobs found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "success": True,
                "data": {"jobs_progress": jobs_progress, "summary": summary},
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="delete",
    tags=["jobs"],
    operation_description="""
    **Bulk Delete Jobs**
    
    This endpoint allows you to delete multiple jobs at once by providing a list of job IDs.
    
    **Features:**
    - Soft delete (marks jobs as deleted, doesn't physically remove from database)
    - Validates all job IDs before performing any deletions
    - Returns detailed results for each job (successful/failed deletions)
    - Transactional operation (all-or-nothing approach)
    
    **Use Cases:**
    - Clean up multiple completed or failed jobs
    - Bulk removal of test jobs
    - Administrative cleanup operations
    
    **Important Notes:**
    - Only prevents deletion of jobs that are actively being processed by Celery
    - Can delete jobs marked as 'in-progress' if they're not actively running
    - Cannot delete jobs that have active Celery tasks running
    - Returns detailed information about which jobs were deleted and which failed
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["job_ids"],
        properties={
            "job_ids": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_INTEGER),
                description="List of job IDs to delete",
                example=[102, 103, 104, 105],
            )
        },
    ),
    responses={
        200: openapi.Response(
            description="Bulk delete operation completed",
            examples={
                "application/json": {
                    "success": True,
                    "data": {
                        "successful_deletions": [
                            {
                                "job_id": 102,
                                "job_name": "Sample Translation Job 1",
                                "message": "Job deleted successfully",
                            },
                            {
                                "job_id": 103,
                                "job_name": "Sample Translation Job 2",
                                "message": "Job deleted successfully",
                            },
                        ],
                        "failed_deletions": [
                            {
                                "job_id": 104,
                                "job_name": "Active Processing Job",
                                "error": "Cannot delete job that is currently being processed by Celery (task status: PROGRESS)",
                            }
                        ],
                        "total_processed": 3,
                        "total_successful": 2,
                        "total_failed": 1,
                    },
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Invalid job_ids or missing parameters",
            examples={
                "application/json": {"success": False, "error": "job_ids is required"}
            },
        ),
        404: openapi.Response(
            description="No valid jobs found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "No valid jobs found. Some job IDs may not exist or be inaccessible",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error during bulk delete operation",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Internal server error: Database transaction failed",
                }
            },
        ),
    },
)
@api_view(["DELETE", "POST"])
@permission_classes([IsAuthenticated])
def bulk_delete_jobs_api(request):
    """
    Bulk delete multiple jobs

    Args:
        request: HTTP request containing job_ids list

    Returns:
        Response with deletion results for each job
    """
    try:
        # Validate request data
        job_ids = request.data.get("job_ids")

        if not job_ids:
            return Response(
                {"success": False, "error": "job_ids is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate job_ids is a list
        if not isinstance(job_ids, list):
            return Response(
                {"success": False, "error": "job_ids must be a list of integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate each job_id is an integer
        try:
            job_ids = [int(job_id) for job_id in job_ids]
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "All job_ids must be valid integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not job_ids:
            return Response(
                {"success": False, "error": "At least one job_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Process each job
        successful_deletions = []
        failed_deletions = []

        with transaction.atomic():
            for job_id in job_ids:
                try:
                    # Get the job
                    try:
                        job = Job.objects.get(id=job_id, is_deleted=False)
                    except Job.DoesNotExist:
                        failed_deletions.append(
                            {
                                "job_id": job_id,
                                "job_name": None,
                                "error": f"Job with ID {job_id} not found",
                            }
                        )
                        continue

                    # Check if job can be deleted (only prevent if actively being processed by Celery)
                    # Allow deletion of jobs that are just marked as 'in-progress' but not actively processing
                    # Only prevent deletion if there's an active Celery task
                    if (
                        job.ai_processing_status == "processing"
                        and job.ai_processing_task_id
                    ):
                        # Check if the Celery task is actually running
                        try:
                            from celery.result import AsyncResult

                            task_result = AsyncResult(job.ai_processing_task_id)
                            if task_result.status in ["PENDING", "STARTED", "PROGRESS"]:
                                failed_deletions.append(
                                    {
                                        "job_id": job_id,
                                        "job_name": job.name,
                                        "error": f"Cannot delete job that is currently being processed by Celery (task status: {task_result.status})",
                                    }
                                )
                                continue
                        except Exception:
                            # If we can't check Celery status, allow deletion
                            pass

                    # Perform soft delete
                    job.is_deleted = True
                    job.save()

                    successful_deletions.append(
                        {
                            "job_id": job_id,
                            "job_name": job.name,
                            "message": "Job deleted successfully",
                        }
                    )

                except Exception as e:
                    failed_deletions.append(
                        {
                            "job_id": job_id,
                            "job_name": (
                                getattr(job, "name", None)
                                if "job" in locals()
                                else None
                            ),
                            "error": f"Failed to delete job: {str(e)}",
                        }
                    )

        # Prepare response
        total_processed = len(job_ids)
        total_successful = len(successful_deletions)
        total_failed = len(failed_deletions)

        if total_successful == 0 and total_failed > 0:
            return Response(
                {
                    "success": False,
                    "error": "No valid jobs found. Some job IDs may not exist or be inaccessible",
                    "data": {
                        "successful_deletions": successful_deletions,
                        "failed_deletions": failed_deletions,
                        "total_processed": total_processed,
                        "total_successful": total_successful,
                        "total_failed": total_failed,
                    },
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "success": True,
                "data": {
                    "successful_deletions": successful_deletions,
                    "failed_deletions": failed_deletions,
                    "total_processed": total_processed,
                    "total_successful": total_successful,
                    "total_failed": total_failed,
                },
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# === From job_draft_api.py ===


class JobDraftCreateAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Start Job Creation Wizard",
        request_body=JobDraftStartSerializer,
        responses={201: JobDraftSerializer, 400: "Validation error"},
    )
    def post(self, request):
        serializer = JobDraftStartSerializer(
            data=request.data, context={"request": request}
        )
        if not serializer.is_valid():
            return ResponseBuilder.error(
                message="Validation error",
                error_details=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()

        job = serializer.save()
        logger.info(f"Job draft created: {job.name} (ID: {job.id})")

        return ResponseBuilder.success(
            data=JobDraftSerializer(job, context={"request": request}).data,
            message="Job creation started successfully",
            status_code=status.HTTP_201_CREATED,
        ).to_response()


class JobDraftUpdateAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self, pk):
        try:
            job = Job.objects.get(
                pk=pk, user=self.request.user, status="pending", is_draft=True
            )
            self.check_object_permissions(self.request, job)
            return job
        except Job.DoesNotExist:
            return None

    def get(self, request, pk):
        job = self.get_object(pk)
        if not job:
            return ResponseBuilder.error(
                message="Draft job not found or already submitted",
                status_code=status.HTTP_404_NOT_FOUND,
            ).to_response()

        serializer = JobDraftSerializer(job, context={"request": request})
        response_data = serializer.data
        
        # Add file upload data in the same format as file upload API
        if job.file_upload:
            file_upload_serializer = FileUploadResponseSerializer(
                job.file_upload, context={"request": request}
            )
            response_data["file_upload_data"] = file_upload_serializer.data
        
        return ResponseBuilder.success(
            data=response_data,
            message=f"Draft loaded - {job.wizard_progress}% complete",
        ).to_response()

    def patch(self, request, pk):
        job = self.get_object(pk)
        if not job:
            return ResponseBuilder.error("Not found", 404).to_response()

        job._incoming_data = request.data

        # Deduplicate job name before serializer to prevent IntegrityError
        data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
        logger.info(
            f"PATCH /api/jobs/draft/{pk}/ - incoming keys: {list(data.keys())}, "
            f"job_name={'job_name' in data}, name={'name' in data}, "
            f"current job.name={job.name!r}"
        )
        if "job_name" in data:
            from apps.jobs.serializers import _ensure_unique_job_name
            new_name = data["job_name"]
            deduped = _ensure_unique_job_name(new_name)
            logger.info(f"DEDUP: job_name={new_name!r} -> {deduped!r}")
            data["job_name"] = deduped
        if "name" in data:
            from apps.jobs.serializers import _ensure_unique_job_name
            new_name = data["name"]
            deduped = _ensure_unique_job_name(new_name)
            logger.info(f"DEDUP name field: name={new_name!r} -> {deduped!r}")
            data["name"] = deduped

        serializer = JobDraftSerializer(
            job, data=data, partial=True, context={"request": request}
        )

        if not serializer.is_valid():
            if hasattr(job, "_incoming_data"):
                delattr(job, "_incoming_data")
            return ResponseBuilder.error(serializer.errors, 400).to_response()

        logger.info(f"Validated data keys: {list(serializer.validated_data.keys())}, name={serializer.validated_data.get('name', 'NOT_PRESENT')!r}")

        job = serializer.save()

        # NEW: Permanently save skip flag
        if "skip_term_base" in request.data:
            job.skip_term_base = bool(request.data["skip_term_base"])
            job.save(update_fields=["skip_term_base"])
        # THIS LINE WAS MISSING — THIS IS THE FINAL BUG
        job.refresh_from_db()

        # Now run wizard state — now it sees the latest data
        job.update_wizard_state()

        if hasattr(job, "_incoming_data"):
            delattr(job, "_incoming_data")

        fresh_serializer = JobDraftSerializer(job, context={"request": request})

        return ResponseBuilder.success(
            data=fresh_serializer.data,
            message=f"Step saved! {job.wizard_progress}% complete",
        ).to_response()


class JobDraftSubmitAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self, pk):
        try:
            job = Job.objects.get(
                pk=pk, user=self.request.user, status="pending", is_draft=True
            )
            self.check_object_permissions(self.request, job)
            return job
        except Job.DoesNotExist:
            return None

    @swagger_auto_schema(
        operation_summary="Submit Draft Job",
        request_body=openapi.Schema(type=openapi.TYPE_OBJECT, required=[]),
        responses={200: JobDraftSerializer, 400: "Missing fields", 404: "Not found"},
    )
    def post(self, request, pk):
        job = self.get_object(pk)
        if not job:
            return ResponseBuilder.error("Not found", 404).to_response()

        # CRITICAL: Pass incoming data so skip flags work even on empty body
        job._incoming_data = request.data or {}

        # Force update wizard state with latest data
        job.update_wizard_state()

        if job.is_draft:
            if hasattr(job, "_incoming_data"):
                delattr(job, "_incoming_data")
            return ResponseBuilder.error(
                message="Please complete all required steps before submitting.",
                status_code=400,
            ).to_response()

        # Finalize
        job.status = "ready"
        job.is_draft = False
        job.save()

        # Clean up
        if hasattr(job, "_incoming_data"):
            delattr(job, "_incoming_data")

        # Trigger file processing
        if job.file_upload:
            LQAFileProcessing.objects.create(
                job=job,
                src_column=job.source_column,
                trg_column=job.target_column,
                file_type=job.file_upload.file_type.lstrip("."),
                parsing_status="pending",
            )

        return ResponseBuilder.success(
            data=JobDraftSerializer(job, context={"request": request}).data,
            message="Job submitted successfully! Processing will begin shortly.",
        ).to_response()


class JobDraftListAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="List User's Draft Jobs",
        responses={200: JobDraftSerializer(many=True)},
    )
    def get(self, request):
        drafts = Job.objects.filter(
            user=request.user, status="pending", is_draft=True
        ).order_by("-updated_at")

        serializer = JobDraftSerializer(drafts, many=True, context={"request": request})

        return ResponseBuilder.success(
            data=serializer.data,
            message=f"Found {drafts.count()} unfinished draft(s)",
            status_code=status.HTTP_200_OK,
        ).to_response()


# === From job_file_data_api.py ===

"""
Job File Data API Views
Django views for retrieving full file data for jobs with extensible design for review stages
"""


class JobFileDataPagination(PageNumberPagination):
    """Custom pagination for job file data"""

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 1000


class JobFileDataFilterAPIView(APIView):
    """
    API view to get filter options and data for job file data

    This endpoint provides filter options, search suggestions, and metadata
    for filtering the job file data without returning the actual data.
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Filter Options for Job File Data",
        operation_description="""
        **Get Filtered Job File Data**
        
        This endpoint filters job file data based on source or target column values.
        The frontend specifies which column to filter on and the filter value,
        and the backend applies the filter to the correct database column for the job.
        
        **How it works:**
        1. Frontend sends `filter_column` (source/target) and `filter_value`
        2. Backend maps the column to the job's actual database column names
        3. Returns filtered file data with the same structure as `/jobs/{job_id}/file-data/`
        
        **Filter Logic:**
        - `filter_column`: "source" or "target" (maps to job's configured columns)
        - `filter_value`: Text to search for in the specified column
        - `filter_type`: "exact" match or "contains" (default: "contains")
        
        **Response:**
        - Same structure as main file data API
        - Only rows matching the filter criteria
        - Includes pagination and metadata
        - Filter options for frontend reference
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to filter file data for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "filter_column",
                openapi.IN_QUERY,
                description='Column to filter on: "source" or "target"',
                type=openapi.TYPE_STRING,
                required=False,
                enum=["source", "target"],
                example="source",
            ),
            openapi.Parameter(
                "filter_value",
                openapi.IN_QUERY,
                description="Value to filter by (exact match or contains)",
                type=openapi.TYPE_STRING,
                required=False,
                example="chromatography",
            ),
            openapi.Parameter(
                "filter_type",
                openapi.IN_QUERY,
                description='Type of filter: "exact" or "contains" (default: "contains")',
                type=openapi.TYPE_STRING,
                required=False,
                enum=["exact", "contains"],
                example="contains",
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
                description="Number of results per page (max 1000)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=50,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Filtered data retrieved successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "data": {
                            "job_info": {
                                "id": 102,
                                "name": "Sample Job",
                                "status": "running",
                            },
                            "file_info": {
                                "file_name": "sample.csv",
                                "total_rows": 100,
                                "filtered_rows": 3,
                                "total_columns": 3,
                            },
                            "filter_options": {
                                "searchable_columns": ["Source", "Target"],
                                "available_filter_types": ["exact", "contains"],
                            },
                            "columns": [
                                {
                                    "name": "Source",
                                    "type": "object",
                                    "is_searchable": True,
                                    "is_source": True,
                                }
                            ],
                            "file_data": [
                                {
                                    "segment_order": 1,
                                    "source_text": "Agilent InfinityLab LC Solutions provide chromatography",
                                    "target_text": "Les solutions LC Agilent InfinityLab offrent la chromatographie",
                                },
                                {
                                    "segment_order": 5,
                                    "source_text": "Advanced chromatography techniques",
                                    "target_text": "Techniques de chromatographie avancées",
                                },
                            ],
                            "pagination": {
                                "current_page": 1,
                                "total_pages": 1,
                                "total_items": 3,
                                "page_size": 50,
                            },
                            "search_suggestions": [
                                "chromatography",
                                "liquid",
                                "analysis",
                            ],
                        },
                    }
                },
            ),
            404: openapi.Response(
                description="Job not found",
                examples={
                    "application/json": {
                        "success": False,
                        "error": "Job with ID 102 not found",
                    }
                },
            ),
        },
        tags=["Job File Data"],
    )
    def get(self, request, job_id):
        """
        Get filter options and metadata for job file data

        Args:
            job_id: ID of the job to get filter options for

        Returns:
            Filter options, column metadata, and sample data
        """
        try:
            # Validate job_id
            try:
                job_id = int(job_id)
            except (ValueError, TypeError):
                return Response(
                    {"success": False, "error": "Invalid job ID"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get the job
            try:
                job = Job.objects.select_related(
                    "source_language", "target_language", "project", "file_upload"
                ).get(id=job_id, is_deleted=False)
            except Job.DoesNotExist:
                return Response(
                    {"success": False, "error": f"Job with ID {job_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if job has a file
            if not job.file_upload:
                return Response(
                    {"success": False, "error": f"No file found for job {job_id}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get file path
            file_path = job.file_upload.file_source.path
            if not default_storage.exists(job.file_upload.file_source.name):
                return Response(
                    {
                        "success": False,
                        "error": f"File not found on disk for job {job_id}",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get filter metadata
            filter_data = self._get_filter_metadata(file_path, job)

            # Read file data for filtering
            file_data = self._read_file_data(file_path, job)

            # Apply column-based filter if provided
            filtered_rows = self._apply_column_filter(
                file_data["rows"],
                request.query_params.get("filter_column"),
                request.query_params.get("filter_value"),
                request.query_params.get("filter_type", "contains"),
                file_data["headers"],
            )

            # Apply pagination
            paginated_data = self._apply_pagination(
                filtered_rows,
                request.query_params.get("page", 1),
                request.query_params.get("page_size", 50),
            )

            # Prepare response
            response_data = {
                "success": True,
                "data": {
                    "job_info": {
                        "id": job.id,
                        "name": job.name,
                        "status": job.status,
                        "source_language": (
                            job.source_language.name if job.source_language else None
                        ),
                        "target_language": (
                            job.target_language.name if job.target_language else None
                        ),
                        "project": job.project.project_name if job.project else None,
                    },
                    "file_info": {
                        "file_name": job.file_upload.file_name,
                        "total_rows": filter_data["total_rows"],
                        "filtered_rows": len(filtered_rows),
                        "total_columns": len(filter_data["columns"]),
                    },
                    "filter_options": filter_data["filter_options"],
                    "columns": filter_data["columns"],
                    "file_data": paginated_data["results"],
                    "pagination": paginated_data["pagination"],
                    "search_suggestions": filter_data["search_suggestions"],
                },
            }

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error getting filter options for job {job_id}: {str(e)}")
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _get_filter_metadata(self, file_path, job):
        """
        Get filter metadata from file

        Args:
            file_path: Path to the file
            job: Job instance

        Returns:
            Dictionary with filter metadata
        """
        try:
            # Read file data
            xliff_extensions = (".xlf", ".xliff", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff")
            if file_path.endswith(".csv"):
                df = pd.read_csv(file_path)
            elif file_path.endswith(".parquet"):
                df = pd.read_parquet(file_path)
            elif file_path.endswith((".xlsx", ".xls")):
                df = pd.read_excel(file_path)
            elif file_path.endswith(xliff_extensions):
                import os
                from apps.lqa.services.file_parser_service import FileParserService
                file_ext = os.path.splitext(file_path)[1].lower()
                file_type = FileParserService.SUPPORTED_EXTENSIONS.get(file_ext)
                if file_type:
                    parse_file_func, _, _ = FileParserService.get_file_processor(file_type)
                    df = parse_file_func(file_path)
                else:
                    raise ValueError(f"Unsupported XLIFF extension: {file_ext}")
            else:
                raise ValueError(f"Unsupported file format: {file_path}")

            # Get headers
            all_headers = df.columns.tolist()
            source_header = job.source_column or "source"
            target_header = job.target_column or "target"
            segment_order_header = (
                "segment_order" if "segment_order" in all_headers else None
            )

            # Prepare columns metadata
            columns = []
            for header in all_headers:
                column_info = {
                    "name": header,
                    "type": str(df[header].dtype),
                    "is_searchable": header in [source_header, target_header],
                    "is_source": header == source_header,
                    "is_target": header == target_header,
                    "is_segment_order": header == segment_order_header,
                }
                columns.append(column_info)

            # Get sample data (first 5 rows)
            sample_data = []
            for index, row in df.head(5).iterrows():
                sample_row = {}
                for header in all_headers:
                    value = row[header]
                    if pd.isna(value):
                        sample_row[header] = None
                    else:
                        sample_row[header] = str(value)
                sample_data.append(sample_row)

            # Generate search suggestions from source and target columns
            search_suggestions = []
            if source_header in all_headers:
                source_values = df[source_header].dropna().astype(str).tolist()
                # Get unique words from source text
                source_words = set()
                for text in source_values[
                    :100
                ]:  # Limit to first 100 rows for performance
                    words = text.lower().split()
                    source_words.update([word for word in words if len(word) > 3])
                search_suggestions.extend(list(source_words)[:20])  # Top 20 words

            if target_header in all_headers:
                target_values = df[target_header].dropna().astype(str).tolist()
                # Get unique words from target text
                target_words = set()
                for text in target_values[
                    :100
                ]:  # Limit to first 100 rows for performance
                    words = text.lower().split()
                    target_words.update([word for word in words if len(word) > 3])
                search_suggestions.extend(list(target_words)[:20])  # Top 20 words

            # Remove duplicates and limit
            search_suggestions = list(set(search_suggestions))[:30]

            # Filter options
            filter_options = {
                "searchable_columns": [
                    col["name"] for col in columns if col["is_searchable"]
                ],
                "search_threshold_range": {"min": 0, "max": 100, "default": 60},
                "pagination_options": {
                    "default_page_size": 50,
                    "max_page_size": 1000,
                    "available_page_sizes": [10, 25, 50, 100, 250, 500, 1000],
                },
            }

            return {
                "total_rows": len(df),
                "columns": columns,
                "sample_data": sample_data,
                "search_suggestions": search_suggestions,
                "filter_options": filter_options,
            }

        except Exception as e:
            logger.error(
                f"Error getting filter metadata from file {file_path}: {str(e)}"
            )
            raise

    def _apply_column_filter(
        self, rows, filter_column, filter_value, filter_type, headers
    ):
        """
        Apply column-based filter to rows

        Args:
            rows: List of row dictionaries
            filter_column: Column to filter on ('source' or 'target')
            filter_value: Value to filter by
            filter_type: Type of filter ('exact' or 'contains')
            headers: Dictionary with actual column names from job configuration

        Returns:
            Filtered list of rows
        """
        if not filter_column or not filter_value:
            return rows

        # Map frontend column names to actual data keys
        column_mapping = {"source": "source_text", "target": "target_text"}

        # Get the actual data key to filter on
        data_key = column_mapping.get(filter_column)
        if not data_key:
            return rows  # Invalid column, return all rows

        filtered_rows = []

        for row in rows:
            text_value = row.get(data_key, "") or ""

            # Apply filter based on type
            if filter_type == "exact":
                # Exact match (case-insensitive)
                if text_value.lower() == filter_value.lower():
                    filtered_rows.append(row)
            else:  # 'contains' (default)
                # Contains match (case-insensitive)
                if filter_value.lower() in text_value.lower():
                    filtered_rows.append(row)

        return filtered_rows

    def _read_file_data(self, file_path, job):
        """
        Read and process file data

        Args:
            file_path: Path to the file
            job: Job instance

        Returns:
            Dictionary with headers, rows, and statistics
        """
        try:
            # Determine file type and read accordingly
            xliff_extensions = (".xlf", ".xliff", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff")
            if file_path.endswith(".csv"):
                df = pd.read_csv(file_path)
            elif file_path.endswith(".parquet"):
                df = pd.read_parquet(file_path)
            elif file_path.endswith((".xlsx", ".xls")):
                df = pd.read_excel(file_path)
            elif file_path.endswith(xliff_extensions):
                import os
                from apps.lqa.services.file_parser_service import FileParserService
                file_ext = os.path.splitext(file_path)[1].lower()
                file_type = FileParserService.SUPPORTED_EXTENSIONS.get(file_ext)
                if file_type:
                    parse_file_func, _, _ = FileParserService.get_file_processor(file_type)
                    df = parse_file_func(file_path)
                else:
                    raise ValueError(f"Unsupported XLIFF extension: {file_ext}")
            else:
                raise ValueError(f"Unsupported file format: {file_path}")

            # Get headers
            all_headers = df.columns.tolist()
            source_header = job.source_column or "source"
            target_header = job.target_column or "target"

            # For XLIFF files, map common column names
            if file_path.endswith(xliff_extensions):
                # XLIFF parsers use "Source"/"Target", views expect job column names
                col_map = {c.lower(): c for c in all_headers}
                if source_header not in all_headers and "source" in col_map:
                    source_header = col_map["source"]
                if target_header not in all_headers and "target" in col_map:
                    target_header = col_map["target"]

            segment_order_header = (
                "segment_order" if "segment_order" in all_headers else None
            )
            # XLIFF parsers use "Segment ID" instead of "segment_order"
            segment_id_header = (
                "Segment ID" if "Segment ID" in all_headers else None
            )

            # Validate that required columns exist
            if source_header not in all_headers:
                raise ValueError(
                    f"Source column '{source_header}' not found in file headers: {all_headers}"
                )
            if target_header not in all_headers:
                raise ValueError(
                    f"Target column '{target_header}' not found in file headers: {all_headers}"
                )

            # Prepare rows data - only include required columns
            rows = []
            total_source_length = 0
            total_target_length = 0

            for index, row in df.iterrows():
                row_data = {}

                # Add segment order if available
                if segment_order_header and segment_order_header in all_headers:
                    segment_value = row[segment_order_header]
                    if pd.isna(segment_value):
                        row_data["segment_order"] = None
                    else:
                        row_data["segment_order"] = (
                            int(segment_value)
                            if isinstance(segment_value, (int, float))
                            else str(segment_value)
                        )
                elif segment_id_header:
                    # XLIFF-family files expose a native trans-unit id ("t1",
                    # "tu3", …) under "Segment ID". That is NOT the sequential
                    # position the review pipeline navigates by: at job start
                    # JobStartService._add_segment_order assigns
                    # segment_order = 1..N over the full parsed file (XLIFF has
                    # no segment_order column), so the "#" column / segment
                    # navigation must use the same 1-based row position.
                    # Surface the native trans-unit id separately as "segment_id".
                    segment_value = row[segment_id_header]
                    row_data["segment_order"] = index + 1
                    row_data["segment_id"] = (
                        str(segment_value) if not pd.isna(segment_value) else None
                    )
                else:
                    # If no segment_order column, use index + 1
                    row_data["segment_order"] = index + 1

                # Add source and target columns
                source_value = row[source_header]
                target_value = row[target_header]

                # Handle NaN values
                if pd.isna(source_value):
                    row_data["source_text"] = None
                else:
                    row_data["source_text"] = str(source_value)
                    total_source_length += len(str(source_value))

                if pd.isna(target_value):
                    row_data["target_text"] = None
                else:
                    row_data["target_text"] = str(target_value)
                    total_target_length += len(str(target_value))

                rows.append(row_data)

            # Calculate statistics
            total_rows = len(rows)
            statistics = {
                "total_segments": total_rows,
                "processed_segments": total_rows,
                "average_source_length": (
                    round(total_source_length / total_rows, 1) if total_rows > 0 else 0
                ),
                "average_target_length": (
                    round(total_target_length / total_rows, 1) if total_rows > 0 else 0
                ),
            }

            return {
                "headers": {
                    "source_header": source_header,
                    "target_header": target_header,
                    "segment_order_header": segment_order_header,
                    "configured_columns": (
                        [segment_order_header, source_header, target_header]
                        if segment_order_header
                        else [source_header, target_header]
                    ),
                },
                "rows": rows,
                "statistics": statistics,
            }

        except Exception as e:
            logger.error(f"Error reading file {file_path}: {str(e)}")
            raise

    def _apply_pagination(self, rows, page, page_size):
        """
        Apply pagination to rows

        Args:
            rows: List of row dictionaries
            page: Page number (1-based)
            page_size: Number of items per page

        Returns:
            Dictionary with paginated results and pagination info
        """
        try:
            page = int(page)
            page_size = int(page_size)
        except (ValueError, TypeError):
            page = 1
            page_size = 50

        # Validate page size
        if page_size > 1000:
            page_size = 1000
        elif page_size < 1:
            page_size = 50

        # Create paginator
        paginator = Paginator(rows, page_size)

        # Get the requested page
        try:
            page_obj = paginator.page(page)
        except:
            # If page is out of range, return the last page
            page_obj = paginator.page(paginator.num_pages)

        return {
            "results": list(page_obj.object_list),
            "pagination": {
                "current_page": page_obj.number,
                "total_pages": paginator.num_pages,
                "total_items": paginator.count,
                "page_size": page_size,
                "has_next": page_obj.has_next(),
                "has_previous": page_obj.has_previous(),
                "next_page": (
                    page_obj.next_page_number() if page_obj.has_next() else None
                ),
                "previous_page": (
                    page_obj.previous_page_number() if page_obj.has_previous() else None
                ),
            },
        }


class JobFileDataAPIView(APIView):
    """
    API view to retrieve full file data for a specific job

    This endpoint reads the job's translation file and returns structured data
    including source/target headers and all row data. Designed to be extensible
    for future review stages (Review1, Review2, Translator, Arbitrator).
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["Job File Data"],
        operation_description="""
        **Retrieve Full File Data for a Job with Pagination**
        
        This endpoint retrieves the complete file data associated with a specific job.
        It reads the job's translation file and returns structured data including
        source/target headers and all row data with pagination.
        
        **Process:**
         1. Locate and read the file associated with the given job_id
         2. Identify the source_header and target_headers from the job configuration
         3. Extract segment_order if available in the file
         4. Apply pagination to the results
         5. Return structured JSON response with file data
        
        **Pagination Parameters:**
        - `page`: Page number (default: 1)
        - `page_size`: Results per page (default: 50, max: 1000)

        **Search Parameters:**
        - `source_search`: Filter results by source text (case-insensitive substring match)
        - `target_search`: Filter results by target text (case-insensitive substring match)

        **File Formats Supported:**
        - CSV files
        - Parquet files
        - Excel files (xlsx, xls)
        
        **Response Structure:**
         - Job metadata (id, name, file info)
         - File headers (source, target, segment_order)
         - Search filters applied (if any)
         - Paginated row data with only configured columns
         - Pagination metadata (current_page, total_pages, etc.)
         - File processing statistics

        **Note:** Search filters are applied before pagination, so pagination counts reflect the filtered results.
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to retrieve file data for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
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
                description="Number of results per page (max 1000)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=50,
            ),
            openapi.Parameter(
                "include_review_data",
                openapi.IN_QUERY,
                description="Optional: Include review stage data (future feature)",
                type=openapi.TYPE_BOOLEAN,
                required=False,
                example=False,
            ),
            openapi.Parameter(
                "source_search",
                openapi.IN_QUERY,
                description="Search query for filtering source text (case-insensitive)",
                type=openapi.TYPE_STRING,
                required=False,
                example="translation",
            ),
            openapi.Parameter(
                "target_search",
                openapi.IN_QUERY,
                description="Search query for filtering target text (case-insensitive)",
                type=openapi.TYPE_STRING,
                required=False,
                example="traduction",
            ),
        ],
    )
    def get(self, request, job_id):
        """
        Retrieve full file data for a specific job

        Args:
            job_id: ID of the job to retrieve file data for

        Returns:
            Structured JSON response with job file data
        """
        try:
            # Validate job_id
            try:
                job_id = int(job_id)
            except (ValueError, TypeError):
                return Response(
                    {"success": False, "error": "Invalid job ID"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get the job
            try:
                job = Job.objects.select_related(
                    "source_language", "target_language", "project", "file_upload"
                ).get(id=job_id, is_deleted=False)
            except Job.DoesNotExist:
                return Response(
                    {"success": False, "error": f"Job with ID {job_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if job has a file
            if not job.file_upload:
                return Response(
                    {"success": False, "error": f"No file found for job {job_id}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get file path and check existence
            try:
                file_path = job.file_upload.file_source.path
                # Try multiple methods to check file existence
                if not (os.path.exists(file_path) or default_storage.exists(job.file_upload.file_source.name)):
                    return Response(
                        {
                            "success": False,
                            "error": f"File not found on disk for job {job_id}. Path: {file_path}",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            except Exception as file_check_error:
                logger.error(f"Error checking file existence for job {job_id}: {str(file_check_error)}")
                return Response(
                    {
                        "success": False,
                        "error": f"Error accessing file for job {job_id}: {str(file_check_error)}",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Read file data
            file_data = self._read_file_data(file_path, job)

            # Apply search filters if provided
            source_search = request.query_params.get("source_search", "").strip()
            target_search = request.query_params.get("target_search", "").strip()

            filtered_rows = file_data["rows"]
            if source_search or target_search:
                filtered_rows = self._apply_search_filters(
                    file_data["rows"],
                    source_search,
                    target_search
                )

            # Apply pagination
            paginated_data = self._apply_pagination(
                filtered_rows,
                request.query_params.get("page", 1),
                request.query_params.get("page_size", 50),
            )

            # Get review stages information
            review_stages = self._get_review_stages_info(job)

            # Prepare response
            response_data = {
                "success": True,
                "data": {
                    "job_info": {
                        "id": job.id,
                        "name": job.name,
                        "status": job.status,
                        "source_language": (
                            job.source_language.name if job.source_language else None
                        ),
                        "target_language": (
                            job.target_language.name if job.target_language else None
                        ),
                        "config": job.project.project_name if job.project else None,
                        "created_at": job.created_at.isoformat(),
                        "updated_at": job.updated_at.isoformat(),
                    },
                    "file_info": {
                        "file_name": job.file_upload.file_name,
                        "file_path": file_path,
                        "file_size": (
                            job.file_upload.file_source.size
                            if job.file_upload.file_source
                            else 0
                        ),
                        "total_rows": len(file_data["rows"]),
                        "filtered_rows": len(filtered_rows),
                        "total_columns": len(
                            file_data["headers"]["configured_columns"]
                        ),
                    },
                    "search_filters": {
                        "source_search": source_search if source_search else None,
                        "target_search": target_search if target_search else None,
                    },
                    "headers": file_data["headers"],
                    "file_data": paginated_data["results"],
                    "pagination": paginated_data["pagination"],
                    "statistics": file_data["statistics"],
                    "review_stages": review_stages,
                },
            }

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error retrieving file data for job {job_id}: {str(e)}")
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _read_file_data(self, file_path, job):
        """
        Read and process file data

        Args:
            file_path: Path to the file
            job: Job instance

        Returns:
            Dictionary with headers, rows, and statistics
        """
        try:
            # Determine file type and read accordingly
            xliff_extensions = (".xlf", ".xliff", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff")
            if file_path.endswith(".csv"):
                df = pd.read_csv(file_path)
            elif file_path.endswith(".parquet"):
                df = pd.read_parquet(file_path)
            elif file_path.endswith((".xlsx", ".xls")):
                df = pd.read_excel(file_path)
            elif file_path.endswith(xliff_extensions):
                import os
                from apps.lqa.services.file_parser_service import FileParserService
                file_ext = os.path.splitext(file_path)[1].lower()
                file_type = FileParserService.SUPPORTED_EXTENSIONS.get(file_ext)
                if file_type:
                    parse_file_func, _, _ = FileParserService.get_file_processor(file_type)
                    df = parse_file_func(file_path)
                else:
                    raise ValueError(f"Unsupported XLIFF extension: {file_ext}")
            else:
                raise ValueError(f"Unsupported file format: {file_path}")

            # Get headers
            all_headers = df.columns.tolist()
            source_header = job.source_column or "source"
            target_header = job.target_column or "target"

            # For XLIFF files, map common column names
            if file_path.endswith(xliff_extensions):
                # XLIFF parsers use "Source"/"Target", views expect job column names
                col_map = {c.lower(): c for c in all_headers}
                if source_header not in all_headers and "source" in col_map:
                    source_header = col_map["source"]
                if target_header not in all_headers and "target" in col_map:
                    target_header = col_map["target"]

            segment_order_header = (
                "segment_order" if "segment_order" in all_headers else None
            )
            # XLIFF parsers use "Segment ID" instead of "segment_order"
            segment_id_header = (
                "Segment ID" if "Segment ID" in all_headers else None
            )

            # Validate that required columns exist
            if source_header not in all_headers:
                raise ValueError(
                    f"Source column '{source_header}' not found in file headers: {all_headers}"
                )
            if target_header not in all_headers:
                raise ValueError(
                    f"Target column '{target_header}' not found in file headers: {all_headers}"
                )

            # Prepare rows data - only include required columns
            rows = []
            total_source_length = 0
            total_target_length = 0

            for index, row in df.iterrows():
                row_data = {}

                # Add segment order if available
                if segment_order_header and segment_order_header in all_headers:
                    segment_value = row[segment_order_header]
                    if pd.isna(segment_value):
                        row_data["segment_order"] = None
                    else:
                        row_data["segment_order"] = (
                            int(segment_value)
                            if isinstance(segment_value, (int, float))
                            else str(segment_value)
                        )
                elif segment_id_header:
                    # XLIFF-family files expose a native trans-unit id ("t1",
                    # "tu3", …) under "Segment ID". That is NOT the sequential
                    # position the review pipeline navigates by: at job start
                    # JobStartService._add_segment_order assigns
                    # segment_order = 1..N over the full parsed file (XLIFF has
                    # no segment_order column), so the "#" column / segment
                    # navigation must use the same 1-based row position.
                    # Surface the native trans-unit id separately as "segment_id".
                    segment_value = row[segment_id_header]
                    row_data["segment_order"] = index + 1
                    row_data["segment_id"] = (
                        str(segment_value) if not pd.isna(segment_value) else None
                    )
                else:
                    # If no segment_order column, use index + 1
                    row_data["segment_order"] = index + 1

                # Add source and target columns
                source_value = row[source_header]
                target_value = row[target_header]

                # Handle NaN values
                if pd.isna(source_value):
                    row_data["source_text"] = None
                else:
                    row_data["source_text"] = str(source_value)
                    total_source_length += len(str(source_value))

                if pd.isna(target_value):
                    row_data["target_text"] = None
                else:
                    row_data["target_text"] = str(target_value)
                    total_target_length += len(str(target_value))

                rows.append(row_data)

            # Calculate statistics
            total_rows = len(rows)
            statistics = {
                "total_segments": total_rows,
                "processed_segments": total_rows,
                "average_source_length": (
                    round(total_source_length / total_rows, 1) if total_rows > 0 else 0
                ),
                "average_target_length": (
                    round(total_target_length / total_rows, 1) if total_rows > 0 else 0
                ),
            }

            return {
                "headers": {
                    "source_header": source_header,
                    "target_header": target_header,
                    "segment_order_header": segment_order_header,
                    "configured_columns": (
                        [segment_order_header, source_header, target_header]
                        if segment_order_header
                        else [source_header, target_header]
                    ),
                },
                "rows": rows,
                "statistics": statistics,
            }

        except Exception as e:
            logger.error(f"Error reading file {file_path}: {str(e)}")
            raise

    def _apply_search_filters(self, rows, source_search, target_search):

        filtered_rows = rows

        # Apply source search filter
        if source_search:
            source_search_lower = source_search.lower()
            filtered_rows = [
                row for row in filtered_rows
                if row.get("source_text") and source_search_lower in str(row["source_text"]).lower()
            ]

        # Apply target search filter
        if target_search:
            target_search_lower = target_search.lower()
            filtered_rows = [
                row for row in filtered_rows
                if row.get("target_text") and target_search_lower in str(row["target_text"]).lower()
            ]

        return filtered_rows

    def _get_review_stages_info(self, job):

        return {
            "ai_processing": {
                "status": job.ai_processing_status,
                "results_count": getattr(job, "ai_processing_results_count", 0),
                "completed_at": getattr(job, "ai_processing_completed_at", None),
            },
            "reviewer_1": {
                "status": job.reviewer_1_status,
                "assigned_to": job.reviewer.email if job.reviewer else None,
                "due_date": getattr(job, "reviewer_1_due_date", None),
            },
            "translator": {
                "status": job.translator_status,
                "assigned_to": job.translator.email if job.translator else None,
                "due_date": getattr(job, "translator_due_date", None),
            },
            "reviewer_2": {
                "status": job.reviewer_2_status,
                "assigned_to": getattr(job, "reviewer_2", None),
                "due_date": getattr(job, "reviewer_2_due_date", None),
            },
            "arbitrator": {
                "status": job.arbitrator_status,
                "assigned_to": job.arbitrator.email if job.arbitrator else None,
                "due_date": getattr(job, "arbitrator_due_date", None),
            },
        }

    def _apply_search_filter(self, rows, search_term, search_field, threshold, headers):

        if not search_term:
            return rows

        # Get actual column names from job configuration
        source_header = headers.get("source_header", "source")
        target_header = headers.get("target_header", "target")

        # Validate search_field parameter
        valid_search_fields = [source_header, target_header, "both"]
        if search_field not in valid_search_fields:
            # If invalid search_field provided, default to 'both'
            search_field = "both"

        filtered_rows = []

        for row in rows:
            match_found = False

            # Search in source column if requested
            if search_field in [source_header, "both"]:
                source_text = row.get("source_text", "") or ""
                if (
                    source_text
                    and fuzz.partial_ratio(search_term.lower(), source_text.lower())
                    >= threshold
                ):
                    match_found = True

            # Search in target column if requested and no match found yet
            if not match_found and search_field in [target_header, "both"]:
                target_text = row.get("target_text", "") or ""
                if (
                    target_text
                    and fuzz.partial_ratio(search_term.lower(), target_text.lower())
                    >= threshold
                ):
                    match_found = True

            if match_found:
                filtered_rows.append(row)

        return filtered_rows

    def _apply_column_filter(
        self, rows, filter_column, filter_value, filter_type, headers
    ):

        if not filter_column or not filter_value:
            return rows

        # Map frontend column names to actual data keys
        column_mapping = {"source": "source_text", "target": "target_text"}

        # Get the actual data key to filter on
        data_key = column_mapping.get(filter_column)
        if not data_key:
            return rows  # Invalid column, return all rows

        filtered_rows = []

        for row in rows:
            text_value = row.get(data_key, "") or ""

            # Apply filter based on type
            if filter_type == "exact":
                # Exact match (case-insensitive)
                if text_value.lower() == filter_value.lower():
                    filtered_rows.append(row)
            else:  # 'contains' (default)
                # Contains match (case-insensitive)
                if filter_value.lower() in text_value.lower():
                    filtered_rows.append(row)

        return filtered_rows

    def _apply_pagination(self, rows, page, page_size):

        try:
            page = int(page)
            page_size = int(page_size)
        except (ValueError, TypeError):
            page = 1
            page_size = 50

        # Validate page size
        if page_size > 1000:
            page_size = 1000
        elif page_size < 1:
            page_size = 50

        # Create paginator
        paginator = Paginator(rows, page_size)

        # Get the requested page
        try:
            page_obj = paginator.page(page)
        except:
            # If page is out of range, return the last page
            page_obj = paginator.page(paginator.num_pages)

        return {
            "results": list(page_obj.object_list),
            "pagination": {
                "current_page": page_obj.number,
                "total_pages": paginator.num_pages,
                "total_items": paginator.count,
                "page_size": page_size,
                "has_next": page_obj.has_next(),
                "has_previous": page_obj.has_previous(),
                "next_page": (
                    page_obj.next_page_number() if page_obj.has_next() else None
                ),
                "previous_page": (
                    page_obj.previous_page_number() if page_obj.has_previous() else None
                ),
            },
        }

"""
Job Project API Views
Simple API to get config information using job_id
"""


@swagger_auto_schema(
    method="get",
    tags=["Job Project"],
    operation_description="""
    **Get Project Name by Job ID**
    
    This endpoint returns the config name associated with a specific job ID.
    
    **Use Cases:**
    - Quick lookup of config information for a job
    - Display config context in job-related operations
    - Project validation and verification
    
    **Response:**
    - Returns the config name if job exists and has a config
    - Returns null if job has no associated config
    - Includes created_by information for the job
    """,
    manual_parameters=[
        openapi.Parameter(
            "job_id",
            openapi.IN_PATH,
            description="ID of the job to get config name for",
            type=openapi.TYPE_INTEGER,
            required=True,
            example=102,
        )
    ],
    responses={
        200: openapi.Response(
            description="Project name retrieved successfully",
            examples={
                "application/json": {
                    "success": True,
                    "job_id": 102,
                    "project_name": "Sample Translation Project",
                    "project_id": 15,
                    "created_by": "John Doe",
                }
            },
        ),
        404: openapi.Response(
            description="Job not found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Job with ID 102 not found",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {"success": False, "error": "Internal server error"}
            },
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_project_name_by_job_id(request, job_id):

    try:
        # Get the job
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": f"Job with ID {job_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Get config information
        project_name = None
        project_id = None

        if hasattr(job, "config") and job.project:
            project_name = job.project.project_name
            project_id = job.project.id
        elif hasattr(job, "client") and job.client:
            # If job has client but no direct config, try to get config from client
            try:
                if hasattr(job.client, "config"):
                    project_name = job.client.project.project_name
                    project_id = job.client.project.id
            except:
                pass

        # Get created_by information
        created_by = None
        if job.user:
            # Try display_name first, then first_name + last_name, then email
            if job.user.display_name:
                created_by = job.user.display_name
            elif job.user.first_name and job.user.last_name:
                created_by = f"{job.user.first_name} {job.user.last_name}".strip()
            elif job.user.first_name:
                created_by = job.user.first_name
            else:
                created_by = job.user.email

        return Response(
            {
                "success": True,
                "job_id": job_id,
                "project_name": project_name,
                "project_id": project_id,
                "created_by": created_by,
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# === From job_start_views.py ===

"""
Job Start Views
Django views for job starting functionality
"""


@swagger_auto_schema(
    method="post",
    tags=["Job Management"],
    operation_description="Start processing a job by loading its translation file into a DataFrame and adding segment IDs",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["job_id"],
        properties={
            "job_id": openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="ID of the job to start processing",
            )
        },
    ),
    responses={
        200: openapi.Response(description="Job started successfully"),
        400: openapi.Response(
            description="Bad request - Invalid job_id or job cannot be started"
        ),
        500: openapi.Response(description="Internal server error"),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_job_api(request):

    try:
        # Get job_id from request
        job_id = request.data.get("job_id")

        if not job_id:
            return Response(
                {"success": False, "error": "job_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate job_id is an integer
        try:
            job_id = int(job_id)
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "job_id must be a valid integer"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Start the job using the service
        result = JobStartService.start_job(job_id)

        if result["success"]:
            return Response(
                {
                    "success": True,
                    "data": {
                        "job_id": result["job_id"],
                        "job_name": result["job_name"],
                        "status": result["status"],
                        "total_segments": result["total_segments"],
                        "file_path": result["file_path"],
                        "processing_record_id": result["processing_record_id"],
                        "message": result["message"],
                    },
                },
                status=status.HTTP_200_OK,
            )
        else:
            return Response(
                {"success": False, "error": result["error"]},
                status=status.HTTP_400_BAD_REQUEST,
            )

    except Exception as e:
        logger.error(f"Error in start_job_api: {str(e)}")
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="get",
    tags=["Job Management"],
    operation_description="Get detailed processing information for a specific job",
    manual_parameters=[
        openapi.Parameter(
            "job_id",
            openapi.IN_PATH,
            description="ID of the job to get processing information for",
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    responses={
        200: openapi.Response(
            description="Job processing information retrieved successfully"
        ),
        400: openapi.Response(description="Bad request - Invalid job_id"),
        404: openapi.Response(description="Job not found"),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_job_processing_info_api(request, job_id):
    """
    Get Job Processing Information API

    Returns processing information for a specific job
    """
    try:
        # Validate job_id is an integer
        try:
            job_id = int(job_id)
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "job_id must be a valid integer"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get processing information
        result = JobStartService.get_job_processing_info(job_id)

        if result["success"]:
            return Response(
                {"success": True, "data": result}, status=status.HTTP_200_OK
            )
        else:
            return Response(
                {"success": False, "error": result["error"]},
                status=status.HTTP_404_NOT_FOUND,
            )

    except Exception as e:
        logger.error(f"Error in get_job_processing_info_api: {str(e)}")
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def generate_job_processing_report(request, job_id):
    """Generate (or regenerate) the processing log report for a job."""
    from apps.jobs.services.job_processing_logger import JobProcessingLogger

    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response(
            {"success": False, "error": "Job not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    report_path = JobProcessingLogger.generate_report(job_id)

    if report_path:
        return Response({
            "success": True,
            "job_id": job_id,
            "report_path": report_path,
            "message": "Processing log report generated successfully",
        })
    else:
        return Response(
            {"success": False, "error": "Failed to generate report"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_job_processing_report(request, job_id):
    """Get the download URL for an existing processing log report."""
    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response(
            {"success": False, "error": "Job not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    if job.processing_log_report:
        return Response({
            "success": True,
            "job_id": job_id,
            "has_report": True,
        })
    else:
        return Response({
            "success": True,
            "job_id": job_id,
            "has_report": False,
            "message": "No report generated yet for this job",
        })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_job_processing_report(request, job_id):
    """Download the processing log report file directly."""
    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response(
            {"success": False, "error": "Job not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    if not job.processing_log_report:
        return Response(
            {"success": False, "error": "No report has been generated for this job"},
            status=status.HTTP_404_NOT_FOUND,
        )

    file_path = os.path.join(django_settings.MEDIA_ROOT, str(job.processing_log_report))
    if not os.path.exists(file_path):
        return Response(
            {"success": False, "error": "Report file not found on disk"},
            status=status.HTTP_404_NOT_FOUND,
        )

    return FileResponse(
        open(file_path, "rb"),
        content_type="application/json",
        as_attachment=True,
        filename=os.path.basename(file_path),
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_job_processing_logs(request, job_id):
    """Get all processing logs for a job as a paginated list."""
    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response(
            {"success": False, "error": "Job not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    logs = (
        JobLog.objects.filter(job_id=job_id)
        .select_related("actor", "created_by")
        .order_by("-created_at")
    )

    level_filter = request.GET.get("level")
    if level_filter:
        logs = logs.filter(level=level_filter.upper())

    step_filter = request.GET.get("step")
    if step_filter:
        logs = logs.filter(step=step_filter)

    page_size = int(request.GET.get("page_size", 50))
    page = int(request.GET.get("page", 1))
    offset = (page - 1) * page_size
    total_count = logs.count()

    log_entries = []
    for log_entry in logs[offset:offset + page_size]:
        actor_name = None
        if log_entry.actor:
            actor_name = log_entry.actor.get_full_name() or log_entry.actor.email
        log_entries.append({
            "id": log_entry.id,
            "timestamp": log_entry.created_at.isoformat(),
            "level": log_entry.level,
            "step": log_entry.step,
            "step_display": log_entry.get_step_display() if log_entry.step else "",
            "message": log_entry.message,
            "agent": log_entry.agent_identifier,
            "actor": actor_name,
            "details": log_entry.details,
        })

    return Response({
        "success": True,
        "job_id": job_id,
        "total_count": total_count,
        "page": page,
        "page_size": page_size,
        "logs": log_entries,
    })


@swagger_auto_schema(
    method="get",
    tags=["Job Management"],
    operation_description="Get current status and basic information for a job",
    manual_parameters=[
        openapi.Parameter(
            "job_id",
            openapi.IN_PATH,
            description="ID of the job to get status for",
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    responses={
        200: openapi.Response(description="Job status retrieved successfully"),
        400: openapi.Response(description="Bad request - Invalid job_id"),
        404: openapi.Response(description="Job not found"),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_job_status_api(request, job_id):

    try:
        # Validate job_id is an integer
        try:
            job_id = int(job_id)
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "job_id must be a valid integer"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get job
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Return job status information
        return Response(
            {
                "success": True,
                "data": {
                    "job_id": job.id,
                    "job_name": job.name,
                    "status": job.status,
                    "status_display": job.get_status_display(),
                    "created_at": job.created_at,
                    "updated_at": job.updated_at,
                    "source_language": (
                        job.source_language.name if job.source_language else None
                    ),
                    "target_language": (
                        job.target_language.name if job.target_language else None
                    ),
                    "config": job.project.project_name if job.project else None,
                    "file_upload": (
                        job.file_upload.file_name if job.file_upload else None
                    ),
                    "source_column": job.source_column,
                    "target_column": job.target_column,
                    "total_words_count": job.total_words_count,
                    "current_step": job.current_step,
                    "completed_steps": job.completed_steps,
                },
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        logger.error(f"Error in get_job_status_api: {str(e)}")
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="post",
    tags=["Job Management"],
    operation_description="Validate if a job can be started without actually starting it",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["job_id"],
        properties={
            "job_id": openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="ID of the job to validate for starting",
            )
        },
    ),
    responses={
        200: openapi.Response(description="Job validation completed"),
        400: openapi.Response(description="Bad request - Invalid job_id"),
        404: openapi.Response(description="Job not found"),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def validate_job_start_api(request):

    try:
        # Get job_id from request
        job_id = request.data.get("job_id")

        if not job_id:
            return Response(
                {"success": False, "error": "job_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate job_id is an integer
        try:
            job_id = int(job_id)
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "job_id must be a valid integer"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get job
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Validate job status
        allowed_statuses = ["pending", "ready"]
        can_start = job.status in allowed_statuses

        # Check if file upload exists
        has_file_upload = (
            job.file_upload is not None or job.lqa_translation_uploads.exists()
        )

        # Prepare validation result
        validation_result = {
            "can_start": can_start,
            "current_status": job.status,
            "allowed_statuses": allowed_statuses,
            "has_file_upload": has_file_upload,
            "file_upload_name": job.file_upload.file_name if job.file_upload else None,
            "source_column": job.source_column,
            "target_column": job.target_column,
            "issues": [],
        }

        # Add specific issues if any
        if not can_start:
            validation_result["issues"].append(
                f'Job status "{job.status}" is not in allowed statuses: {allowed_statuses}'
            )

        if not has_file_upload:
            validation_result["issues"].append("No file upload found for this job")

        if not job.source_column:
            validation_result["issues"].append("Source column not configured")

        if not job.target_column:
            validation_result["issues"].append("Target column not configured")

        return Response(
            {"success": True, "data": validation_result}, status=status.HTTP_200_OK
        )

    except Exception as e:
        logger.error(f"Error in validate_job_start_api: {str(e)}")
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# === From job_status_api.py ===


def get_job_status_data(job):

    if job.is_draft:
        return {
            "job_id": job.id,
            "job_name": job.name,
            "is_draft": True,
            "current_stage": "Draft",
            "current_stage_status": "draft",
        }

    # Determine current stage and status
    current_stage = None
    current_status = None

    if job.ai_processing_status == "in-progress":
        current_stage = "AI Processing"
        current_status = job.ai_processing_status
    elif job.ai_processing_status == "completed":
        if job.reviewer_1_status in ["pending", "in-progress"]:
            current_stage = "Reviewer 1"
            current_status = job.reviewer_1_status
        elif job.reviewer_1_status == "completed":
            if job.translator_status == "pending":
                current_stage = "Translator"
                current_status = job.translator_status
            elif job.translator_status == "in-progress":
                current_stage = "Translator"
                current_status = job.translator_status
            elif job.translator_status in ["completed", "skipped"]:
                if job.reviewer_2_status == "pending":
                    current_stage = "Reviewer 2"
                    current_status = job.reviewer_2_status
                elif job.reviewer_2_status == "in-progress":
                    current_stage = "Reviewer 2"
                    current_status = job.reviewer_2_status
                elif job.reviewer_2_status in ["completed", "skipped"]:
                    if job.arbitrator_status == "pending":
                        current_stage = "Arbitrator"
                        current_status = job.arbitrator_status
                    elif job.arbitrator_status == "in-progress":
                        current_stage = "Arbitrator"
                        current_status = job.arbitrator_status
                    elif job.arbitrator_status in ["completed", "skipped"]:
                        current_stage = "Completed"
                        current_status = "completed"
                    else:
                        current_stage = "Arbitrator"
                        current_status = job.arbitrator_status
                else:
                    current_stage = "Reviewer 2"
                    current_status = job.reviewer_2_status
            else:
                current_stage = "Translator"
                current_status = job.translator_status
        else:
            current_stage = "Reviewer 1"
            current_status = job.reviewer_1_status
    elif job.ai_processing_status == "failed":
        current_stage = "AI Processing"
        current_status = "failed"
    elif job.ai_processing_status == "pending":
        current_stage = "AI Processing"
        current_status = job.ai_processing_status
    elif job.ai_processing_status == "queued":
        current_stage = "AI Processing"
        current_status = "queued"
    else:
        # Covers "getting_ready" and any other initial status — AI Processing hasn't started yet
        current_stage = "AI Processing"
        current_status = "pending"

    # Fetch queue info for queued jobs
    queue_info = None
    if job.ai_processing_status == "queued":
        try:
            from apps.lqa.models import AIProcessingQueue

            queue_entry = AIProcessingQueue.objects.filter(
                job=job, status__in=["pending", "processing"]
            ).first()
            if queue_entry:
                queue_info = {
                    "position": queue_entry.position,
                    "queue_status": queue_entry.status,
                    "queued_at": queue_entry.created_at,
                }
        except Exception:
            pass

    # Build response data
    return {
        "job_id": job.id,
        "job_name": job.name,
        "is_draft": False,
        "overall_status": job.status,
        "current_stage": current_stage,
        "current_stage_status": current_status,
        "all_stages": {
            "ai_processing": {
                "stage_name": "AI Processing",
                "status": job.ai_processing_status if job.ai_processing_status not in ["getting_ready"] else "pending",
                "is_current": current_stage == "AI Processing",
            },
            "reviewer_1": {
                "stage_name": "Reviewer 1",
                "status": job.reviewer_1_status,
                "is_current": current_stage == "Reviewer 1",
            },
            "translator": {
                "stage_name": "Translator",
                "status": job.translator_status,
                "is_current": current_stage == "Translator",
            },
            "reviewer_2": {
                "stage_name": "Reviewer 2",
                "status": job.reviewer_2_status,
                "is_current": current_stage == "Reviewer 2",
            },
            "arbitrator": {
                "stage_name": "Arbitrator",
                "status": job.arbitrator_status,
                "is_current": current_stage == "Arbitrator",
            },
        },
        "workflow_progress": {
            "total_stages": 5,
            "completed_stages": sum(
                [
                    1 if job.ai_processing_status in ["completed", "skipped"] else 0,
                    1 if job.reviewer_1_status in ["completed", "skipped"] else 0,
                    1 if job.translator_status in ["completed", "skipped"] else 0,
                    1 if job.reviewer_2_status in ["completed", "skipped"] else 0,
                    1 if job.arbitrator_status in ["completed", "skipped"] else 0,
                ]
            ),
            "percentage": round(
                (
                    sum(
                        [
                            1 if job.ai_processing_status in ["completed", "skipped"] else 0,
                            1 if job.reviewer_1_status in ["completed", "skipped"] else 0,
                            1 if job.translator_status in ["completed", "skipped"] else 0,
                            1 if job.reviewer_2_status in ["completed", "skipped"] else 0,
                            1 if job.arbitrator_status in ["completed", "skipped"] else 0,
                        ]
                    )
                    / 5
                )
                * 100,
                1,
            ),
        },
        **({"queue_info": queue_info} if queue_info else {}),
    }


@swagger_auto_schema(
    method="get",
    tags=["Job Management"],
    operation_description="""Get current status of job(s) including current stage and all stage statuses.

**Two modes of operation:**

1. **Single Job**: Use single job ID
   - Example: `/jobs/102/current-status/`

2. **Multiple Jobs**: Use comma-separated job IDs
   - Example: `/jobs/102,103,104,105/current-status/`
   - Returns status for all specified jobs

**Response Format:**
- Single job: Returns job data directly
- Multiple jobs: Returns array of jobs with summary""",
    manual_parameters=[
        openapi.Parameter(
            "job_ids",
            openapi.IN_PATH,
            description='Job ID(s) - single ID or comma-separated list (e.g., "102" or "102,103,104")',
            type=openapi.TYPE_STRING,
            required=True,
            example="102,103,104",
        )
    ],
    responses={
        200: openapi.Response(
            description="Job status(es) retrieved successfully",
            examples={
                "application/json": {
                    "Single Job Response": {
                        "success": True,
                        "data": {
                            "job_id": 102,
                            "job_name": "Translation Job",
                            "overall_status": "in-progress",
                            "current_stage": "Reviewer 1",
                            "current_stage_status": "in-progress",
                            "all_stages": {
                                "ai_processing": {
                                    "stage_name": "AI Processing",
                                    "status": "completed",
                                    "is_current": False,
                                },
                                "reviewer_1": {
                                    "stage_name": "Reviewer 1",
                                    "status": "in-progress",
                                    "is_current": True,
                                },
                                "translator": {
                                    "stage_name": "Translator",
                                    "status": "pending",
                                    "is_current": False,
                                },
                                "reviewer_2": {
                                    "stage_name": "Reviewer 2",
                                    "status": "pending",
                                    "is_current": False,
                                },
                                "arbitrator": {
                                    "stage_name": "Arbitrator",
                                    "status": "pending",
                                    "is_current": False,
                                },
                            },
                            "workflow_progress": {
                                "total_stages": 5,
                                "completed_stages": 1,
                                "percentage": 20.0,
                            },
                        },
                    },
                    "Multiple Jobs Response": {
                        "success": True,
                        "data": {
                            "jobs": [
                                {
                                    "job_id": 102,
                                    "job_name": "Job 1",
                                    "overall_status": "in-progress",
                                    "...": "...",
                                },
                                {
                                    "job_id": 103,
                                    "job_name": "Job 2",
                                    "overall_status": "completed",
                                    "...": "...",
                                },
                            ],
                            "summary": {
                                "total_jobs": 2,
                                "successful": 2,
                                "not_found": 0,
                                "errors": 0,
                            },
                        },
                    },
                }
            },
        ),
        404: openapi.Response(description="Job not found"),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def job_current_status_api(request, job_ids):

    try:
        # Parse job IDs from path parameter
        try:
            job_id_list = [int(id.strip()) for id in job_ids.split(",") if id.strip()]
        except ValueError:
            return Response(
                {
                    "success": False,
                    "error": "Invalid job_ids format. Please provide comma-separated integers.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not job_id_list:
            return Response(
                {"success": False, "error": "At least one job ID is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Remove duplicates while preserving order
        seen = set()
        unique_job_ids = []
        for jid in job_id_list:
            if jid not in seen:
                seen.add(jid)
                unique_job_ids.append(jid)

        # Limit the number of jobs
        if len(unique_job_ids) > 50:
            return Response(
                {"success": False, "error": "Maximum 50 jobs can be queried at once"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Single job mode
        if len(unique_job_ids) == 1:
            job = Job.objects.get(id=unique_job_ids[0], is_deleted=False)
            response_data = get_job_status_data(job)

            return Response({"success": True, "data": response_data})

        # Multiple jobs mode
        else:
            # Fetch jobs
            jobs = Job.objects.filter(id__in=unique_job_ids, is_deleted=False)
            found_job_ids = set(job.id for job in jobs)
            not_found_job_ids = set(unique_job_ids) - found_job_ids

            # Process each job
            jobs_data = []
            errors = []

            for job in jobs:
                try:
                    job_data = get_job_status_data(job)
                    jobs_data.append(job_data)
                except Exception as e:
                    errors.append({"job_id": job.id, "error": str(e)})

            # Sort jobs_data by the order of unique_job_ids
            job_data_dict = {job_data["job_id"]: job_data for job_data in jobs_data}
            jobs_data = [
                job_data_dict[job_id]
                for job_id in unique_job_ids
                if job_id in job_data_dict
            ]

            # Build response
            response_data = {
                "jobs": jobs_data,
                "summary": {
                    "total_jobs": len(unique_job_ids),
                    "successful": len(jobs_data),
                    "not_found": len(not_found_job_ids),
                    "errors": len(errors),
                },
            }

            if not_found_job_ids:
                response_data["not_found_job_ids"] = list(not_found_job_ids)

            if errors:
                response_data["errors"] = errors

            return Response({"success": True, "data": response_data})

    except Job.DoesNotExist:
        return Response(
            {
                "success": False,
                "error": f'Job with ID {unique_job_ids[0] if unique_job_ids else "unknown"} not found',
            },
            status=status.HTTP_404_NOT_FOUND,
        )
    except Exception as e:
        return Response(
            {"success": False, "error": f"Error retrieving job status: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# === From queue_api.py ===

"""
AI Processing Queue Management API Views
"""


@swagger_auto_schema(
    method="get",
    tags=["AI Processing Queue"],
    operation_description="""
    **Get Available Order Positions**
    
    Returns information about available order positions in the queue.
    This helps you understand what order numbers you can use when adding jobs.
    
    **Response includes:**
    - Next available order number (to add to end of queue)
    - Currently used orders
    - Available gaps in the sequence
    - Current queue information
    - Helpful suggestions
    
    **Use Cases:**
    - Check what order to use before adding a job
    - Find gaps in the queue sequence
    - See all current jobs and their orders
    """,
    responses={
        200: openapi.Response(
            description="Available orders retrieved successfully",
            examples={
                "application/json": {
                    "success": True,
                    "next_available_order": 4,
                    "used_orders": [1, 2, 3],
                    "available_gaps": [],
                    "total_jobs_in_queue": 3,
                    "queue_info": {
                        "processing": {
                            "order": 1,
                            "job_id": 101,
                            "job_name": "Current Job",
                        },
                        "pending_orders": [
                            {"order": 2, "job_id": 102, "job_name": "Next Job"},
                            {"order": 3, "job_id": 103, "job_name": "Third Job"},
                        ],
                    },
                    "suggestions": {
                        "add_to_end": "Use order 4 to add to the end of queue",
                        "add_to_start": "Use order 1 to add to the start (will shift others)",
                        "fill_gaps": "No gaps in queue sequence",
                    },
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Failed to get available orders: Database error",
                }
            },
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_available_orders(request):
    """
    Get available order positions in the queue
    """
    try:
        result = QueueService.get_available_orders()

        if result["success"]:
            return Response(result, status=status.HTTP_200_OK)
        else:
            return Response(result, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        return Response(
            {"success": False, "error": f"Failed to get available orders: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="get",
    tags=["AI Processing Queue"],
    operation_description="""
    **Get AI Processing Queue Status**
    
    Returns the current status of the AI processing queue, including:
    - Total pending, processing, completed, and failed jobs
    - Currently processing job information with segment statistics
    - List of pending jobs with their positions and priorities
    
    **Segment Statistics (for currently processing job):**
    - total_segments: Total number of segments in the job
    - completed_segments: Number of segments that have been processed
    - pending_segments: Number of segments still pending processing
    - percentage: Completion percentage (0-100)
    - processing_rate: Current processing speed (segments per minute)
    - eta_minutes: Estimated minutes remaining until completion
    
    **Segment Statistics (for pending jobs):**
    - total_segments: Total number of segments in each pending job
    
    **Queue Information:**
    - Only one job processes at a time
    - Jobs are processed in priority order (1=High, 2=Normal, 3=Low)
    - Within the same priority, jobs are processed in FIFO order
    """,
    responses={
        200: openapi.Response(
            description="Queue status retrieved successfully",
            examples={
                "application/json": {
                    "success": True,
                    "queue_status": {
                        "total_pending": 3,
                        "total_processing": 1,
                        "total_completed": 5,
                        "total_failed": 1,
                        "current_processing": {
                            "job_id": 102,
                            "job_name": "Sample Translation Job",
                            "project_name": "Sample Project",
                            "started_at": "2024-01-15T10:30:00Z",
                            "position": 1,
                            "total_segments": 150,
                            "completed_segments": 75,
                            "pending_segments": 75,
                            "percentage": 50.0,
                            "processing_rate": 2.5,
                            "eta_minutes": 30.0,
                        },
                        "next_in_queue": 3,
                    },
                    "pending_jobs": [
                        {
                            "job_id": 103,
                            "job_name": "High Priority Job",
                            "project_name": "High Priority Project",
                            "priority": 1,
                            "position": 1,
                            "created_at": "2024-01-15T10:25:00Z",
                            "queue_entry_id": 15,
                            "total_segments": 200,
                        },
                        {
                            "job_id": 104,
                            "job_name": "Normal Priority Job",
                            "project_name": "Normal Priority Project",
                            "priority": 2,
                            "position": 2,
                            "created_at": "2024-01-15T10:26:00Z",
                            "queue_entry_id": 16,
                            "total_segments": 350,
                        },
                    ],
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Failed to get queue status: Database connection error",
                }
            },
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_queue_status(request):
    """
    Get the current status of the AI processing queue
    """
    try:
        result = QueueService.get_queue_status()

        if result["success"]:
            return Response(result, status=status.HTTP_200_OK)
        else:
            return Response(result, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        return Response(
            {"success": False, "error": f"Failed to get queue status: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="post",
    tags=["AI Processing Queue"],
    operation_description="""
    **Add Jobs to AI Processing Queue**
    
    Adds one or more jobs to the AI processing queue. You can:
    - Add a single job or multiple jobs at once
    - Optionally specify custom order for each job
    - Jobs without order are auto-assigned the next available number
    
    **Order System:**
    - Jobs are processed in order: 1 → 2 → 3 → ...
    - Specify `order` to set custom position
    - Omit `order` for automatic assignment
    
    **Request Format:**
    ```json
    [
      {"job_id": 123, "order": 1},  // Will be first
      {"job_id": 124, "order": 2},  // Will be second
      {"job_id": 125}                // Auto-assigned next order
    ]
    ```
    
    **Note:** If a job is already in the queue, it will be skipped and reported in the response.
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_ARRAY,
        description="List of jobs to add to queue",
        items=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["job_id"],
            properties={
                "job_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER, description="ID of the job", example=102
                ),
                "order": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Optional: Custom order/position (1, 2, 3...)",
                    example=1,
                ),
            },
        ),
    ),
    responses={
        200: openapi.Response(
            description="Jobs added to queue successfully",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Added 3 job(s) to queue",
                    "added_jobs": [
                        {
                            "job_id": 123,
                            "queue_entry_id": 15,
                            "status": "pending",
                            "order": 1,
                            "message": "Added successfully",
                        },
                        {
                            "job_id": 124,
                            "queue_entry_id": 16,
                            "status": "pending",
                            "order": 2,
                            "message": "Added successfully",
                        },
                    ],
                    "failed_jobs": [],
                    "total_added": 2,
                    "total_failed": 0,
                    "queue_status": {"total_pending": 2, "total_processing": 1},
                    "all_jobs_in_queue": [
                        {
                            "job_id": 101,
                            "job_name": "Current Job",
                            "order": 1,
                            "status": "processing",
                        },
                        {
                            "job_id": 123,
                            "job_name": "New Job 1",
                            "order": 2,
                            "status": "pending",
                        },
                    ],
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Invalid input",
            examples={
                "application/json": {"success": False, "error": "jobs list is required"}
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Failed to add jobs to queue: Database error",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_job_to_queue(request):

    try:
        jobs_data = request.data

        if not jobs_data:
            return Response(
                {
                    "success": False,
                    "error": 'Request body is required. Format: [{"job_id": 123, "order": 1}]',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(jobs_data, list):
            return Response(
                {
                    "success": False,
                    "error": 'Request body must be an array. Format: [{"job_id": 123}]',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Add jobs to queue
        result = QueueService.add_jobs_to_queue(jobs_data)

        # Get all jobs in queue after adding
        queue_status = QueueService.get_queue_status()

        # Combine the add result with full queue status
        response_data = {
            **result,
            "queue_status": queue_status.get("queue_status", {}),
            "all_jobs_in_queue": queue_status.get("pending_jobs", []),
        }

        # Add currently processing job if exists
        if queue_status.get("queue_status", {}).get("current_processing"):
            response_data["all_jobs_in_queue"].insert(
                0, queue_status["queue_status"]["current_processing"]
            )

        if result["success"]:
            return Response(response_data, status=status.HTTP_200_OK)
        else:
            # Partial success - some jobs added, some failed
            return Response(
                response_data,
                status=(
                    status.HTTP_207_MULTI_STATUS
                    if result["total_added"] > 0
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

    except Exception as e:
        return Response(
            {"success": False, "error": f"Failed to add jobs to queue: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="post",
    tags=["AI Processing Queue"],
    operation_description="""
    **Cancel Job from Queue**
    
    Cancels a job from the AI processing queue. If the job is currently processing,
    it will be stopped and the next job in the queue will start processing.
    
    **Note:** This operation cannot be undone.
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["job_id"],
        properties={
            "job_id": openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="ID of the job to cancel from queue",
                example=102,
            )
        },
    ),
    responses={
        200: openapi.Response(
            description="Job cancelled successfully",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Job 102 cancelled from queue",
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Job not found in queue",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Job 999 not found in queue",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Failed to cancel job: Database error",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel_job_from_queue(request):
    """
    Cancel a job from the AI processing queue
    """
    try:
        job_id = request.data.get("job_id")

        if not job_id:
            return Response(
                {"success": False, "error": "job_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = QueueService.cancel_job_from_queue(job_id)

        if result["success"]:
            from apps.jobs.services.job_processing_logger import JobProcessingLogger
            jpl = JobProcessingLogger(job_id=job_id, actor=request.user)
            jpl.log_job_cancelled()
            return Response(result, status=status.HTTP_200_OK)
        else:
            return Response(result, status=status.HTTP_400_BAD_REQUEST)

    except Exception as e:
        return Response(
            {"success": False, "error": f"Failed to cancel job: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="post",
    tags=["AI Processing Queue"],
    operation_description="""
    **Retry Failed Job**
    
    Retries a failed job by adding it back to the queue. The job will be processed
    again when it's its turn in the queue.
    
    **Retry Limits:**
    - Each job has a maximum retry limit (default: 3)
    - If the retry limit is exceeded, the job cannot be retried
    - The retry count is incremented each time a job is retried
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["job_id"],
        properties={
            "job_id": openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="ID of the failed job to retry",
                example=102,
            )
        },
    ),
    responses={
        200: openapi.Response(
            description="Job queued for retry successfully",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Job 102 queued for retry (attempt 2)",
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Job not found or retry limit exceeded",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Job 102 has exceeded maximum retry limit (3)",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Failed to retry job: Database error",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def retry_failed_job(request):
    """
    Retry a failed job
    """
    try:
        job_id = request.data.get("job_id")

        if not job_id:
            return Response(
                {"success": False, "error": "job_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = QueueService.retry_failed_job(job_id)

        if result["success"]:
            return Response(result, status=status.HTTP_200_OK)
        else:
            return Response(result, status=status.HTTP_400_BAD_REQUEST)

    except Exception as e:
        return Response(
            {"success": False, "error": f"Failed to retry job: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="post",
    tags=["AI Processing Queue"],
    operation_description="""
    **Start Pending Jobs**
    
    Manually starts all pending jobs in the queue if no job is currently processing.
    This is useful for:
    - Starting jobs after system restart
    - Resuming processing after a failure
    - Manually triggering the queue when jobs are stuck
    
    **Note:** Only starts jobs if no job is currently processing.
    """,
    responses={
        200: openapi.Response(
            description="Pending jobs started successfully",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Started 1 job(s) from queue",
                    "started_jobs": 1,
                    "results": [
                        {
                            "success": True,
                            "job_id": 102,
                            "task_id": "celery-task-12345",
                            "queue_entry_id": 15,
                        }
                    ],
                }
            },
        ),
        400: openapi.Response(
            description="Cannot start jobs - one already processing",
            examples={
                "application/json": {
                    "success": False,
                    "message": "A job is already processing",
                    "started_jobs": 0,
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Failed to start pending jobs: Database error",
                    "started_jobs": 0,
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_pending_jobs(request):
    """
    Start all pending jobs in the queue
    """
    try:
        result = QueueService.start_pending_jobs()

        if result["success"]:
            return Response(result, status=status.HTTP_200_OK)
        else:
            # If no jobs were started because one is already processing, return 400
            if "already processing" in result.get("message", ""):
                return Response(result, status=status.HTTP_400_BAD_REQUEST)
            else:
                return Response(result, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        return Response(
            {
                "success": False,
                "error": f"Failed to start pending jobs: {str(e)}",
                "started_jobs": 0,
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@swagger_auto_schema(
    method="post",
    tags=["AI Processing Queue"],
    operation_description="""
    **Change Job Order in Queue**
    
    Updates the order (position) of one or more pending jobs in the AI processing queue.
    This allows you to reorder jobs that are waiting to be processed.
    
    **Order System:**
    - Jobs are processed in order: 1 → 2 → 3 → ...
    - Set `order` to 1 to make a job process first
    - Set `order` to 2 to make it second, etc.
    - Queue positions are automatically recalculated
    
    **Request Format:**
    ```json
    [
      {"job_id": 123, "order": 1},  // Move to first
      {"job_id": 124, "order": 2}   // Move to second
    ]
    ```
    
    **Important Notes:**
    - Only pending jobs can have their order changed
    - Processing jobs cannot be reordered
    - Order must be a positive integer (1, 2, 3...)
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_ARRAY,
        description="List of jobs to reorder",
        items=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["job_id", "order"],
            properties={
                "job_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER, description="ID of the job", example=102
                ),
                "order": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="New order/position number (1, 2, 3...)",
                    example=1,
                ),
            },
        ),
    ),
    responses={
        200: openapi.Response(
            description="Order changed successfully",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Updated order for 2 job(s)",
                    "updated_jobs": [
                        {
                            "job_id": 123,
                            "old_order": 3,
                            "new_order": 1,
                            "message": "Order updated successfully",
                        },
                        {
                            "job_id": 124,
                            "old_order": 4,
                            "new_order": 2,
                            "message": "Order updated successfully",
                        },
                    ],
                    "failed_jobs": [],
                    "total_updated": 2,
                    "total_failed": 0,
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Invalid order or job not in pending queue",
            examples={
                "application/json": {
                    "success": False,
                    "message": "Updated order for 1 job(s)",
                    "updated_jobs": [
                        {
                            "job_id": 123,
                            "old_order": 3,
                            "new_order": 1,
                            "message": "Order updated successfully",
                        }
                    ],
                    "failed_jobs": [
                        {"job_id": 124, "error": "Job 124 is not in the pending queue"}
                    ],
                    "total_updated": 1,
                    "total_failed": 1,
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Failed to change order: Database error",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_job_priority(request):

    try:
        jobs_data = request.data

        if not jobs_data:
            return Response(
                {
                    "success": False,
                    "error": 'Request body is required. Format: [{"job_id": 123, "order": 1}]',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(jobs_data, list):
            return Response(
                {
                    "success": False,
                    "error": 'Request body must be an array. Format: [{"job_id": 123, "order": 1}]',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = QueuePriorityService.change_multiple_job_orders(jobs_data)

        if result["success"]:
            return Response(result, status=status.HTTP_200_OK)
        else:
            # Partial success - some jobs updated, some failed
            return Response(
                result,
                status=(
                    status.HTTP_207_MULTI_STATUS
                    if result["total_updated"] > 0
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

    except Exception as e:
        return Response(
            {"success": False, "error": f"Failed to change order: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# === From restart_ai_processing.py ===


class RestartAIProcessingAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, job_id):

        try:
            # Get the job
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Check if AI processing has failed (either ai_processing_status='failed' or status='ai_failed')
            ai_processing_failed = (
                job.ai_processing_status == "failed" or job.status == "ai_failed"
            )

            if not ai_processing_failed:
                return Response(
                    {
                        "error": f"AI processing has not failed. Current AI status: {job.ai_processing_status}, Main status: {job.status}"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Check if job is in AI processing stage
            if job.stages not in ["ai1_processing", "ai2_processing"]:
                return Response(
                    {
                        "error": f"Job is not in AI processing stage. Current stage: {job.stages}"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Reset AI processing status to pending and main status to running
            job.ai_processing_status = "pending"
            job.status = "running"  # Reset main status from 'ai_failed' to 'running'
            job.save()

            # Add job to AI processing queue instead of starting directly
            from apps.lqa.services.queue_service import QueueService

            queue_result = QueueService.add_job_to_queue(job.id, priority=2)

            if queue_result["success"]:
                logger.info(
                    f"AI processing restarted for job {job.id} and added to queue"
                )

                return Response(
                    {
                        "success": True,
                        "message": "AI processing restarted successfully and added to queue",
                        "job_id": job.id,
                        "queue_entry": queue_result.get("queue_entry", {}),
                        "ai_processing_status": job.ai_processing_status,
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                logger.error(
                    f"Failed to add restarted job {job.id} to queue: {queue_result.get('error', 'Unknown error')}"
                )

                return Response(
                    {
                        "success": False,
                        "error": f'Failed to add job to queue: {queue_result.get("error", "Unknown error")}',
                        "job_id": job.id,
                        "ai_processing_status": job.ai_processing_status,
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

        except Job.DoesNotExist:
            return Response(
                {"error": f"Job with ID {job_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Exception as e:
            logger.error(f"Error restarting AI processing for job {job_id}: {str(e)}")
            return Response(
                {"error": "Failed to restart AI processing"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# === From segment_action_toggle_api.py ===

"""
Segment Action Toggle API
Allows Project Managers to toggle segment action (accept/reject) at any stage
and recalculate quality scores for current and subsequent completed stages.
"""

# Stage order for determining subsequent stages
STAGE_ORDER = {
    "ai_processing": 0,
    "reviewer_1": 1,
    "translator": 2,
    "reviewer_2": 3,
    "arbitrator": 4,
}

# Map workflow stages to quality scoring stages
WORKFLOW_TO_QUALITY_STAGE = {
    "reviewer1": "reviewer_1",
    "reviewer_1": "reviewer_1",
    "translator": "translator",
    "reviewer2": "reviewer_2",
    "reviewer_2": "reviewer_2",
    "arbitrator": "arbitrator",
    "ai_processing": "ai_processing",
    "ai1_processing": "ai_processing",
    "ai2_processing": "ai_processing",
}

# Map stages to their model classes
STAGE_MODEL_MAP = {
    "reviewer_1": FirstReview,
    "translator": Translation,
    "reviewer_2": Reviewer2,
    "arbitrator": Arbitrator,
}


@swagger_auto_schema(
    method="post",
    tags=["Job Management"],
    operation_summary="Toggle Segment Action (PM Only)",
    operation_description="""
    **Toggle Segment Action - Project Manager Only**
    
    This API allows Project Managers to change a segment's action (accept ↔ reject) 
    at any stage of a job, even if the job is completed. When a segment action is changed:
    
    1. The segment's action is toggled (accept → reject, reject → accept)
    2. Quality scores are recalculated for the current stage
    3. Quality scores are recalculated for all subsequent stages that are completed
    
    **Important Notes:**
    - Only Project Managers can access this API
    - Works on any stage: reviewer_1, translator, reviewer_2, arbitrator
    - Only recalculates quality scores for completed stages
    - Does not affect pending or in-progress stages
    - Edit actions are not affected (only accept/reject can be toggled)
    
    **Stage Mapping:**
    - `reviewer1` or `reviewer_1` → FirstReview model
    - `translator` → Translation model
    - `reviewer2` or `reviewer_2` → Reviewer2 model
    - `arbitrator` → Arbitrator model
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["segment_order"],
        properties={
            "segment_order": openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="Order/ID of the segment to toggle",
                example=1,
            ),
        },
    ),
    responses={
        200: openapi.Response(
            description="Segment action toggled successfully",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Segment action toggled successfully",
                    "data": {
                        "job_id": 102,
                        "stage": "reviewer_1",
                        "segment_order": 1,
                        "previous_action": "accept",
                        "new_action": "reject",
                        "quality_scores_recalculated": {
                            "current_stage": "reviewer_1",
                            "subsequent_stages": ["translator", "reviewer_2", "arbitrator"],
                        },
                    },
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Invalid stage, segment not found, or action cannot be toggled",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Segment action 'edit' cannot be toggled. Only 'accept' and 'reject' can be toggled.",
                }
            },
        ),
        403: openapi.Response(description="Forbidden - Insufficient permissions"),
        404: openapi.Response(description="Job or segment not found"),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated, IsProjectManager])
def toggle_segment_action(request, job_id, stage):
    try:
        # Get job
        job = get_object_or_404(Job, id=job_id, is_deleted=False)
        
        # Get segment_order from request body
        segment_order = request.data.get("segment_order")
        if not segment_order:
            return ResponseBuilder.error(
                message="segment_order is required in request body",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()
        
        # Normalize stage name
        stage_lower = stage.lower()
        quality_stage = WORKFLOW_TO_QUALITY_STAGE.get(stage_lower)
        
        if not quality_stage:
            return ResponseBuilder.error(
                message=f"Invalid stage '{stage}'. Valid stages: reviewer_1, translator, reviewer_2, arbitrator",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()
        
        # Get model class for this stage
        model_class = STAGE_MODEL_MAP.get(quality_stage)
        if not model_class:
            return ResponseBuilder.error(
                message=f"Stage '{stage}' is not supported for action toggling",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()
        
        # Get segment record (all models use job and segment_order)
        try:
            segment = model_class.objects.get(
                job=job,
                segment_order=segment_order,
                is_deleted=False,
            )
        except model_class.DoesNotExist:
            return ResponseBuilder.error(
                message=f"Segment {segment_order} not found in stage '{stage}'",
                status_code=status.HTTP_404_NOT_FOUND,
            ).to_response()
        
        # Check if action can be toggled (only accept/reject, not edit/pending)
        current_action = segment.action
        if current_action not in ["accept", "reject"]:
            return ResponseBuilder.error(
                message=f"Segment action '{current_action}' cannot be toggled. Only 'accept' and 'reject' can be toggled.",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()
        
        # Toggle action
        new_action = "reject" if current_action == "accept" else "accept"
        
        # Perform toggle and recalculation in transaction
        with transaction.atomic():
            # Update segment action
            segment.action = new_action
            segment.save(update_fields=["action", "updated_at"])
            
            logger.info(
                f"PM {request.user.email} toggled segment {segment_order} action from '{current_action}' to '{new_action}' in stage '{quality_stage}' for job {job_id}"
            )
            
            # Recalculate quality scores
            recalculated_stages = []
            
            # Recalculate current stage
            current_stage_result = QualityScoringService.calculate_for_stage(job, quality_stage)
            if current_stage_result:
                recalculated_stages.append(quality_stage)
                logger.info(
                    f"Recalculated quality score for stage '{quality_stage}' (job {job_id})"
                )
            
            # Get subsequent stages that are completed and recalculate them
            current_stage_index = STAGE_ORDER.get(quality_stage, -1)
            if current_stage_index >= 0:
                for stage_name, stage_index in STAGE_ORDER.items():
                    if stage_index > current_stage_index:
                        # Check if this stage is completed
                        stage_status = job.get_stage_status(stage_name)
                        if stage_status == "completed":
                            stage_result = QualityScoringService.calculate_for_stage(job, stage_name)
                            if stage_result:
                                recalculated_stages.append(stage_name)
                                logger.info(
                                    f"Recalculated quality score for subsequent stage '{stage_name}' (job {job_id})"
                                )
            
            return ResponseBuilder.success(
                data={
                    "job_id": job_id,
                    "stage": quality_stage,
                    "segment_order": segment_order,
                    "previous_action": current_action,
                    "new_action": new_action,
                    "quality_scores_recalculated": {
                        "current_stage": quality_stage,
                        "subsequent_stages": [
                            s for s in recalculated_stages if s != quality_stage
                        ],
                        "all_recalculated_stages": recalculated_stages,
                    },
                },
                message=f"Segment action toggled from '{current_action}' to '{new_action}'. Quality scores recalculated for {len(recalculated_stages)} stage(s).",
            ).to_response()
    
    except Job.DoesNotExist:
        return ResponseBuilder.error(
            message=f"Job with ID {job_id} not found",
            status_code=status.HTTP_404_NOT_FOUND,
        ).to_response()
    
    except Exception as e:
        logger.error(
            f"Error toggling segment action for job {job_id}, stage {stage}, segment {segment_order}: {str(e)}",
            exc_info=True,
        )
        return ResponseBuilder.error(
            message=f"Failed to toggle segment action: {str(e)}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ).to_response()

STAGE_ORDER = {
    "ai1_processing": 0,
    "ai2_processing": 1,
    "reviewer": 2,  # This maps to reviewer1 in the workflow
    "translator": 3,
    "arbitrator": 4,
}

# Reverse mapping: workflow stage to STAGE_CHOICES stage
WORKFLOW_TO_STAGE_CHOICES = {
    "ai1_processing": "ai1_processing",
    "ai2_processing": "ai2_processing",
    "reviewer1": "reviewer",
    "translator": "translator",
    "reviewer2": "reviewer",  # Both reviewer1 and reviewer2 map to "reviewer"
    "arbitrator": "arbitrator",
}

# Stage to previous stage mapping
PREVIOUS_STAGE_MAP = {
    "ai2_processing": "ai1_processing",
    "reviewer": "ai2_processing",
    "translator": "reviewer",
    "arbitrator": "translator",
}

# Stage to model mapping (for deleting data)
STAGE_MODEL_MAP = {
    "reviewer": FirstReview,  # This will delete both reviewer1 and reviewer2 data
    "translator": Translation,
    "arbitrator": Arbitrator,
}

# Stage to workflow stage status field mapping
STAGE_STATUS_FIELD_MAP = {
    "ai1_processing": "ai_processing_status",
    "ai2_processing": "ai_processing_status",
    "reviewer": "reviewer_1_status",  # Reset reviewer1 status
    "translator": "translator_status",
    "arbitrator": "arbitrator_status",
}


@swagger_auto_schema(
    method="post",
    tags=["Job Management"],
    operation_summary="Undo Current Stage",
    operation_description="""
    **Undo Current Stage - Project Manager Only**
    
    This API allows Project Managers to undo the current stage of a job.
    When called, it will:
    1. Delete all data from the current stage
    2. Delete all data from all subsequent stages (if any)
    3. Reset the job to the previous stage
    4. Reset the current stage's accept/reject data
    
    **Available Stages:**
    - `ai1_processing` - AI1 Processing stage
    - `ai2_processing` - AI2 Processing stage  
    - `reviewer` - Reviewer stage (includes both Reviewer1 and Reviewer2)
    - `translator` - Translator stage
    - `arbitrator` - Arbitrator stage
    
    **Important Notes:**
    - Only Project Managers can access this API
    - Cannot undo from `ai1_processing` (it's the first stage)
    - This operation is **IRREVERSIBLE** - deleted data cannot be recovered
    - The job will be reset to the previous stage with status set appropriately
    
    **Example:**
    - If job is at `arbitrator` stage:
      - Deletes all arbitrator data
      - Resets job to `translator` stage
    - If job is at `reviewer` stage:
      - Deletes all reviewer1 and reviewer2 data
      - Resets job to `ai2_processing` stage
    """,
    responses={
        200: openapi.Response(
            description="Stage successfully undone",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Stage 'arbitrator' undone successfully. Job reset to 'translator' stage.",
                    "data": {
                        "job_id": 123,
                        "current_stage": "arbitrator",
                        "previous_stage": "translator",
                        "stages_deleted": ["arbitrator"],
                        "deleted_data": {
                            "arbitrator": {
                                "count": 15,
                                "message": "Deleted 15 arbitrator records",
                            }
                        },
                        "job_updated": {
                            "new_stage": "translator",
                            "new_status": "translator",
                        },
                    },
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Cannot undo from first stage or invalid stage",
            examples={
                "application/json": {
                    "success": False,
                    "message": "Cannot undo from 'ai1_processing' stage. This is the first stage.",
                }
            },
        ),
        403: openapi.Response(
            description="Forbidden - Only Project Managers can access this API",
            examples={
                "application/json": {
                    "success": False,
                    "message": "Only Project Managers can undo stages",
                }
            },
        ),
        404: openapi.Response(
            description="Job not found",
            examples={
                "application/json": {
                    "success": False,
                    "message": "Job with ID 123 not found",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated, IsProjectManager])
def undo_current_stage(request, job_id):

    try:
        # Get the job
        job = get_object_or_404(Job, id=job_id, is_deleted=False)

        # Get actual current stage using UndoService logic
        actual_current_stage = UndoService.get_actual_current_stage(job)
        
        # Map workflow stage to STAGE_CHOICES stage
        current_stage = WORKFLOW_TO_STAGE_CHOICES.get(actual_current_stage, actual_current_stage)
        
        # Check if we can undo (cannot undo from first stage)
        if current_stage == "ai1_processing":
            return ResponseBuilder.error(
                message="Cannot undo from 'ai1_processing' stage. This is the first stage.",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()

        # Get previous stage
        previous_stage = PREVIOUS_STAGE_MAP.get(current_stage)
        if not previous_stage:
            return ResponseBuilder.error(
                message=f"Cannot determine previous stage for '{current_stage}'",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()

        # Map previous stage back to workflow stage
        previous_workflow_stage = previous_stage
        if previous_stage == "reviewer":
            # If going back to reviewer, we need to determine if it's reviewer1 or reviewer2
            # Since we're undoing, we go back to reviewer1
            previous_workflow_stage = "reviewer1"
        elif previous_stage == "ai2_processing":
            previous_workflow_stage = "ai2_processing"
        elif previous_stage == "ai1_processing":
            previous_workflow_stage = "ai1_processing"

        # Perform undo operation in transaction
        with transaction.atomic():
            deleted_data = {}
            stages_deleted = []

            # Delete current stage data
            if current_stage in STAGE_MODEL_MAP:
                model_class = STAGE_MODEL_MAP[current_stage]
                existing_count = model_class.objects.filter(job=job).count()
                
                if existing_count > 0:
                    deleted_count, _ = model_class.objects.filter(job=job).delete()
                    deleted_data[current_stage] = {
                        "count": deleted_count,
                        "message": f"Deleted {deleted_count} {current_stage} records",
                    }
                    stages_deleted.append(current_stage)
                    logger.info(
                        f"Deleted {deleted_count} {current_stage} records for job {job.id}"
                    )

            # Delete all subsequent stage data
            current_index = STAGE_ORDER.get(current_stage, -1)
            if current_index >= 0:
                for stage_name, stage_index in STAGE_ORDER.items():
                    if stage_index > current_index and stage_name in STAGE_MODEL_MAP:
                        model_class = STAGE_MODEL_MAP[stage_name]
                        existing_count = model_class.objects.filter(job=job).count()
                        
                        if existing_count > 0:
                            deleted_count, _ = model_class.objects.filter(job=job).delete()
                            deleted_data[stage_name] = {
                                "count": deleted_count,
                                "message": f"Deleted {deleted_count} {stage_name} records",
                            }
                            stages_deleted.append(stage_name)
                            logger.info(
                                f"Deleted {deleted_count} {stage_name} records for job {job.id}"
                            )

            # Update job stage and status
            job.stages = previous_stage
            job.status = previous_workflow_stage

            # Reset stage statuses
            # Reset current stage status to pending (data deleted)
            if current_stage in STAGE_STATUS_FIELD_MAP:
                status_field = STAGE_STATUS_FIELD_MAP[current_stage]
                setattr(job, status_field, "pending")
                logger.info(
                    f"Reset {status_field} to 'pending' for job {job.id}"
                )

            # Reset subsequent stage statuses to pending
            current_index = STAGE_ORDER.get(current_stage, -1)
            if current_index >= 0:
                for stage_name, stage_index in STAGE_ORDER.items():
                    if stage_index > current_index and stage_name in STAGE_STATUS_FIELD_MAP:
                        status_field = STAGE_STATUS_FIELD_MAP[stage_name]
                        setattr(job, status_field, "pending")
                        logger.info(
                            f"Reset {status_field} to 'pending' for job {job.id}"
                        )

            # Set previous stage status to in-progress (so it can be worked on again)
            if previous_stage in STAGE_STATUS_FIELD_MAP:
                status_field = STAGE_STATUS_FIELD_MAP[previous_stage]
                # For AI processing, check if it's completed
                if previous_stage in ["ai1_processing", "ai2_processing"]:
                    if job.ai_processing_status == "completed":
                        # Keep it as completed, don't change
                        pass
                    else:
                        setattr(job, status_field, "in-progress")
                else:
                    setattr(job, status_field, "in-progress")
                logger.info(
                    f"Set {status_field} to 'in-progress' for job {job.id}"
                )

            # Save job
            job.save()

            logger.info(
                f"Successfully undone job {job.id} from stage '{current_stage}' to stage '{previous_stage}' by {request.user.email}"
            )

            # Calculate total records deleted
            total_records = sum(
                data.get("count", 0) for data in deleted_data.values()
            )

            return ResponseBuilder.success(
                data={
                    "job_id": job.id,
                    "current_stage": current_stage,
                    "previous_stage": previous_stage,
                    "stages_deleted": stages_deleted,
                    "deleted_data": deleted_data,
                    "total_records_deleted": total_records,
                    "job_updated": {
                        "new_stage": job.stages,
                        "new_status": job.status,
                    },
                    "undo_performed_by": request.user.id,
                },
                message=f"Stage '{current_stage}' undone successfully. Job reset to '{previous_stage}' stage.",
            ).to_response()

    except Job.DoesNotExist:
        return ResponseBuilder.error(
            message=f"Job with ID {job_id} not found",
            status_code=status.HTTP_404_NOT_FOUND,
        ).to_response()

    except Exception as e:
        logger.error(
            f"Error undoing stage for job {job_id} by {request.user.email}: {str(e)}"
        )
        return ResponseBuilder.error(
            message=f"Failed to undo stage: {str(e)}",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ).to_response()


@swagger_auto_schema(
    method="post",
    tags=["Job Management"],
    operation_description="""
    **Undo Job to Specific Stage**

    This API endpoint allows you to undo a job to a specific stage in the workflow.
    Simply select the target stage from the dropdown and confirm the deletion.

    **Available Stages for Undo (Dropdown Options):**
    - **First Reviewer** - Reviews and approves/rejects/edits AI processing results
    - **Translator** - Accepts or rejects first review results  
    - **Second Reviewer** - Reviews translator decisions and can edit
    - **Arbitrator** - Final decision maker for disputed segments

    **Important Notes:**
    - AI Processing stages (ai1_processing, ai2_processing) cannot be undone
    - This operation is **IRREVERSIBLE** - deleted data cannot be recovered
    - All data from stages after the target stage will be permanently deleted
    - Job will be reverted to the target stage with status reset to 'in-progress'

    **Workflow Example:**
    - If job is at 'arbitrator' stage and you undo to 'translator':
      - Deletes all 'arbitrator' and 'reviewer2' data
      - Reverts job to 'translator' stage
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["target_stage", "confirm_deletion"],
        properties={
            "target_stage": openapi.Schema(
                type=openapi.TYPE_STRING,
                enum=["reviewer1", "translator", "reviewer2", "arbitrator"],
                title="Target stage",
                description="Select the target stage to undo to",
                example="translator",
            ),
            "confirm_deletion": openapi.Schema(
                type=openapi.TYPE_BOOLEAN,
                title="Confirm deletion",
                description="Confirmation that you understand data will be permanently deleted",
                example=True,
            ),
        },
    ),
    responses={
        200: openapi.Response(
            description="Job successfully undone to target stage",
            examples={
                "application/json": {
                    "success": True,
                    "message": "Job 117 successfully undone to stage 'translator'",
                    "data": {
                        "job_id": 117,
                        "job_name": "Sample Job",
                        "original_stage": "arbitrator",
                        "target_stage": "translator",
                        "stages_undone": ["arbitrator", "reviewer2"],
                        "deleted_data": {
                            "arbitrator": {
                                "count": 15,
                                "message": "Deleted 15 arbitrator records",
                            },
                            "reviewer2": {
                                "count": 8,
                                "message": "Deleted 8 reviewer2 records",
                            },
                        },
                        "total_records_deleted": 23,
                        "undo_performed_by": 1,
                        "undo_performed_at": "2025-10-03T15:30:00Z",
                        "job_updated": {
                            "new_stage": "translator",
                            "new_status": "translator",
                        },
                    },
                }
            },
        ),
        400: openapi.Response(
            description="Bad request - Invalid target stage, undo not allowed, or missing confirmation",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Cannot undo to AI Processing stages. AI Processing is the starting point and cannot be reverted.",
                }
            },
        ),
        404: openapi.Response(
            description="Job not found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Job with ID 117 not found",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Internal server error: Failed to undo job",
                }
            },
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def undo_job_to_stage(request, job_id):
    """
    Simple API endpoint to undo a job to a specific stage.

    Just select the target stage from dropdown and confirm deletion.
    """
    try:
        # Validate job_id
        try:
            job_id = int(job_id)
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "Invalid job ID"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the job
        job = get_object_or_404(Job, id=job_id, is_deleted=False)

        # Validate request data using serializer
        serializer = UndoJobSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "error": "Invalid request data",
                    "details": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get validated data
        target_stage = serializer.validated_data["target_stage"]
        confirm_deletion = serializer.validated_data["confirm_deletion"]

        # Perform undo operation
        undo_result = UndoService.undo_job_to_stage(
            job, target_stage, user=request.user
        )

        if undo_result["success"]:
            # Calculate total records deleted
            total_records = 0
            for stage_data in undo_result["deleted_data"].values():
                total_records += stage_data.get("count", 0)

            undo_result["total_records_deleted"] = total_records

            # Add job update info
            job.refresh_from_db()
            undo_result["job_updated"] = {
                "new_stage": job.stages,
                "new_status": job.status,
            }

            return Response(
                {
                    "success": True,
                    "message": undo_result["message"],
                    "data": undo_result,
                },
                status=status.HTTP_200_OK,
            )
        else:
            return Response(
                {"success": False, "error": undo_result["error"]},
                status=status.HTTP_400_BAD_REQUEST,
            )

    except Job.DoesNotExist:
        return Response(
            {"success": False, "error": f"Job with ID {job_id} not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    except Exception as e:
        logger.error(f"Error undoing job {job_id}: {str(e)}")
        return Response(
            {"success": False, "error": f"Internal server error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


def _get_stage_display_name(stage):
    """Get human-readable display name for a stage"""
    display_names = {
        "reviewer1": "First Reviewer",
        "translator": "Translator",
        "reviewer2": "Second Reviewer",
        "arbitrator": "Arbitrator",
    }
    return display_names.get(stage, stage)


@swagger_auto_schema(
    method="post",
    tags=["Jobs"],
    operation_summary="Re-run term base matching for a job",
    operation_description=(
        "Clears existing TermBaseMatch rows for this job and re-runs the "
        "term-base matching task. Use after (re-)attaching a term base, "
        "fixing an empty/malformed glossary, or when a previous match run "
        "silently skipped. The task runs asynchronously; check "
        "/api/jobs/<id>/processing-logs/ or the file_parsing.log for "
        "outcome messages."
    ),
    responses={
        202: "Rematch queued",
        400: "Term base not attached or cannot run",
        404: "Job not found",
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def rerun_term_base_matching_api(request, job_id):
    try:
        job = Job.objects.get(id=job_id, is_deleted=False)
    except Job.DoesNotExist:
        return Response(
            {"success": False, "error": f"Job {job_id} not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if not job.term_base_id:
        return Response(
            {
                "success": False,
                "error": "Job has no term base attached. Attach a term base first.",
                "reason": "no_term_base",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    from apps.term_base.models import TermBaseConfig
    try:
        tb = TermBaseConfig.objects.get(id=job.term_base_id)
    except TermBaseConfig.DoesNotExist:
        return Response(
            {
                "success": False,
                "error": f"Term base {job.term_base_id} not found.",
                "reason": "term_base_not_found",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    df_len = len(tb.dataframe_backup) if tb.dataframe_backup else 0
    if df_len == 0:
        return Response(
            {
                "success": False,
                "error": (
                    f"Term base '{tb.name}' is empty (0 entries). The "
                    f"glossary upload never completed column selection. "
                    f"Re-upload the glossary and confirm source/target "
                    f"columns before retrying."
                ),
                "reason": "empty_dataframe_backup",
                "term_base_id": tb.id,
                "is_processed": tb.is_processed,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    from apps.jobs.tasks import run_term_base_matching
    task = run_term_base_matching.delay(job_id=job.id, rematch=True)
    logger.info(
        "TB rematch queued for job %s (tb_id=%s entries=%d task_id=%s)",
        job.id, tb.id, df_len, task.id,
    )

    return Response(
        {
            "success": True,
            "message": (
                f"Term-base rematch queued for job {job.id}. Existing "
                f"matches will be cleared and {df_len} TB entries will be "
                f"matched against segments. Monitor job processing logs "
                f"for outcome."
            ),
            "job_id": job.id,
            "term_base_id": tb.id,
            "term_base_entries": df_len,
            "task_id": task.id,
        },
        status=status.HTTP_202_ACCEPTED,
    )


class JobWizardBootstrapAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from apps.jobs.services.wizard_bootstrap_service import (
            JobWizardBootstrapService,
        )

        client_id = request.query_params.get("client_id")
        project_id = request.query_params.get("project_id")

        if not client_id or not project_id:
            return Response(
                {"error": "client_id and project_id are required query parameters"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            client_id_int = int(client_id)
            project_id_int = int(project_id)
        except (TypeError, ValueError):
            return Response(
                {"error": "client_id and project_id must be integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        section, offset, limit = JobWizardBootstrapService.parse_pagination(
            request.query_params
        )
        user_filter_params = JobWizardBootstrapService.remap_user_filter_params(
            request.query_params
        )

        # Optional language-pair scope for the translation_memory_default
        # section. Both must be present for the section to resolve the default
        # TM; if either is missing, the section returns null.
        def _maybe_int(value):
            try:
                return int(value) if value not in (None, "") else None
            except (TypeError, ValueError):
                return None

        source_language_id = _maybe_int(request.query_params.get("source_language_id"))
        target_language_id = _maybe_int(request.query_params.get("target_language_id"))

        service = JobWizardBootstrapService(
            client_id=client_id_int,
            project_id=project_id_int,
            section=section,
            offset=offset,
            limit=limit,
            user_filter_params=user_filter_params,
            source_language_id=source_language_id,
            target_language_id=target_language_id,
        )
        return Response(service.build(), status=status.HTTP_200_OK)

