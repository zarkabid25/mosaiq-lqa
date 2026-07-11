import logging
from pathlib import Path

from celery.result import AsyncResult
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_yasg import openapi
from drf_yasg.utils import no_body, swagger_auto_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.models import Client, ClientProfile
from apps.common.decorators.cache import cache_response
from apps.common.decorators.response import handle_exceptions, log_api_call
from apps.common.pagination.standard import StandardPagination
from apps.common.utils.response import ResponseBuilder
from apps.jobs.models import Job
from apps.languages.models import Language
from apps.projects.models import Project
from apps.style_guide.models import StyleGuideConfig, StyleGuideFile
from apps.style_guide.serializers import (
    StyleGuideConfigCreateUpdateSerializer,
    StyleGuideConfigDetailSerializer,
    StyleGuideConfigListSerializer,
    StyleGuideConfigSerializer,
)
from apps.style_guide.services.file_processor import FileProcessor
from apps.style_guide.services.multi_file_processor import MultiFileProcessor
from apps.style_guide.services.style_guide_manager import StyleGuideManager
from rest_framework import viewsets
from rest_framework.parsers import JSONParser

logger = logging.getLogger(__name__)


class StyleGuideAIProcessAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Process style guide with AI",
        operation_description="Process uploaded style guide content using AI to extract structured rules and guidelines. This will analyze the raw content and create structured StyleGuideEntry records.",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "style_guide_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="Style guide ID to process",
                    example=123,
                ),
                "force_reprocess": openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    description="Force reprocessing even if already processed",
                    example=False,
                ),
            },
            required=["style_guide_id"],
        ),
        responses={
            202: openapi.Response(
                description="AI processing initiated",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                        "style_guide_id": openapi.Schema(type=openapi.TYPE_INTEGER),
                        "task_id": openapi.Schema(type=openapi.TYPE_STRING),
                        "status": openapi.Schema(type=openapi.TYPE_STRING),
                    },
                ),
            ),
            400: openapi.Response(
                description="Bad Request - Invalid parameters or style guide not ready for processing"
            ),
            404: openapi.Response(description="Not Found - Style guide not found"),
            409: openapi.Response(
                description="Conflict - Style guide already processed (unless force_reprocess=true)"
            ),
            500: openapi.Response(description="Internal Server Error"),
        },
    )
    def post(self, request):
        try:
            style_guide_id = request.data.get("style_guide_id")
            force_reprocess = request.data.get("force_reprocess", False)

            if not style_guide_id:
                return Response(
                    {"error": "style_guide_id is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            style_guide = get_object_or_404(StyleGuideConfig, id=style_guide_id)
            if not style_guide.raw_content:
                return Response(
                    {
                        "error": "Style guide has no raw content to process. Please upload files first."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if style_guide.is_processed and not force_reprocess:
                return Response(
                    {
                        "error": "Style guide is already processed. Use force_reprocess=true to reprocess.",
                        "style_guide_id": style_guide.id,
                        "is_processed": style_guide.is_processed,
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            from apps.style_guide.tasks import process_style_guide_ai_task

            task = process_style_guide_ai_task.delay(style_guide_id)

            logger.info(
                f"AI processing initiated for style guide ID: {style_guide_id}, Task ID: {task.id}"
            )

            return Response(
                {
                    "success": True,
                    "message": "AI processing initiated successfully",
                    "style_guide_id": style_guide_id,
                    "task_id": task.id,
                    "status": "processing",
                    "force_reprocess": force_reprocess,
                },
                status=status.HTTP_202_ACCEPTED,
            )

        except Exception as e:
            logger.error(f"Error initiating AI processing: {str(e)}")
            return Response(
                {"error": f"Failed to initiate AI processing: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_summary="Get AI processing status",
        operation_description="Get the current status of AI processing for a style guide",
        manual_parameters=[
            openapi.Parameter(
                "style_guide_id",
                openapi.IN_PATH,
                description="Style guide ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        responses={
            200: openapi.Response(
                description="Processing status retrieved",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "style_guide_id": openapi.Schema(type=openapi.TYPE_INTEGER),
                        "is_processed": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "processing_error": openapi.Schema(type=openapi.TYPE_STRING),
                        "entries_count": openapi.Schema(type=openapi.TYPE_INTEGER),
                        "raw_content_length": openapi.Schema(type=openapi.TYPE_INTEGER),
                        "created_at": openapi.Schema(type=openapi.TYPE_STRING),
                        "updated_at": openapi.Schema(type=openapi.TYPE_STRING),
                    },
                ),
            ),
            404: openapi.Response(description="Style guide not found"),
        },
    )
    def get(self, request, style_guide_id):
        try:
            style_guide = get_object_or_404(StyleGuideConfig, id=style_guide_id)

            entries_count = style_guide.entries.filter(is_active=True).count()

            return Response(
                {
                    "success": True,
                    "style_guide_id": style_guide.id,
                    "name": style_guide.name,
                    "is_processed": style_guide.is_processed,
                    "processing_error": style_guide.processing_error,
                    "entries_count": entries_count,
                    "raw_content_length": (
                        len(style_guide.raw_content) if style_guide.raw_content else 0
                    ),
                    "created_at": style_guide.created_at.isoformat(),
                    "updated_at": style_guide.updated_at.isoformat(),
                }
            )

        except Exception as e:
            logger.error(f"Error getting AI processing status: {str(e)}")
            return Response(
                {"error": f"Failed to get processing status: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StyleGuideByClientAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Style Guides by Client ID",
        operation_description="Get all style guides for a specific client.",
        responses={
            200: openapi.Response(
                description="Style guides retrieved successfully (returns empty list if no style guides found)",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Style guides retrieved successfully",
                        "data": {
                            "client_id": 1,
                            "client_name": "Acme Corp",
                            "style_guides": [
                                {
                                    "id": 1,
                                    "name": "Brand Guidelines EN-FR",
                                    "source_language": {
                                        "id": 21,
                                        "code": "en-US",
                                        "name": "English (US)",
                                    },
                                    "target_language": {
                                        "id": 7,
                                        "code": "fr-FR",
                                        "name": "French (France)",
                                    },
                                    "is_processed": True,
                                    "is_saved": True,
                                    "is_multi_file": False,
                                    "total_entries": 25,
                                    "file_count": 1,
                                    "created_at": "2024-01-15T10:30:00Z",
                                    "updated_at": "2024-01-15T10:35:00Z",
                                }
                            ],
                            "count": 1,
                        },
                    },
                    "application/json (no results)": {
                        "success": True,
                        "message": "No style guides found for this client",
                        "data": {
                            "client_id": 1,
                            "client_name": "Acme Corp",
                            "style_guides": [],
                            "count": 0,
                        },
                    },
                },
            ),
            404: openapi.Response(description="Client not found"),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def get(self, request, client_id):
        try:
            try:
                client_id = int(client_id)
            except (ValueError, TypeError):
                return ResponseBuilder.error(
                    message=f"Invalid client ID: {client_id}",
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()

            style_guides = (
                StyleGuideConfig.objects.filter(
                    client__client_id=client_id, is_processed=True
                )
                .select_related("client", "client__client", "source_language", "target_language", "created_by")
                .prefetch_related("uploaded_files", "entries")
                .order_by("-created_at")
            )
            
            style_guides_list = list(style_guides)
            
            logger.info(
                f"Querying style guides for client_id={client_id}, found {len(style_guides_list)} style guides"
            )
            
            client_name = None
            if style_guides_list:
                first_sg = style_guides_list[0]
                if first_sg.client and first_sg.client.client:
                    client_name = first_sg.client.client.name
                elif first_sg.client:
                    client_name = str(first_sg.client)
            else:
                try:
                    client_profile = ClientProfile.objects.select_related("client").get(id=client_id)
                    if client_profile.client:
                        client_name = client_profile.client.name
                    else:
                        client_name = str(client_profile)
                except ClientProfile.DoesNotExist:
                    client_name = None
                    logger.info(f"Client {client_id} not found, returning empty list")

            style_guides_data = []
            for sg in style_guides_list:
                try:
                    entry_count = (
                        sg.entries.filter(is_active=True).count()
                        if hasattr(sg, "entries")
                        else 0
                    )

                    file_count = (
                        sg.uploaded_files.count()
                        if hasattr(sg, "uploaded_files")
                        else 0
                    )

                    file_names = []
                    if hasattr(sg, "uploaded_files"):
                        file_names = list(
                            sg.uploaded_files.values_list("file_name", flat=True)
                        )

                    style_guide_data = {
                        "id": sg.id,
                        "name": sg.name,
                        "source_language": (
                            {
                                "id": sg.source_language.id,
                                "code": sg.source_language.code,
                                "name": sg.source_language.name,
                            }
                            if sg.source_language
                            else None
                        ),
                        "target_language": (
                            {
                                "id": sg.target_language.id,
                                "code": sg.target_language.code,
                                "name": sg.target_language.name,
                            }
                            if sg.target_language
                            else None
                        ),
                        "is_processed": sg.is_processed,
                        "is_saved": sg.is_saved,
                        "is_multi_file": sg.is_multi_file,
                        "total_entries": entry_count,
                        "file_count": file_count,
                        "file_names": file_names,
                        "created_by": sg.created_by.email if sg.created_by else None,
                        "created_at": (
                            sg.created_at.isoformat() if sg.created_at else None
                        ),
                        "updated_at": (
                            sg.updated_at.isoformat() if sg.updated_at else None
                        ),
                    }

                    if sg.processing_error:
                        style_guide_data["processing_error"] = sg.processing_error

                    style_guides_data.append(style_guide_data)
                except Exception as sg_error:
                    logger.warning(
                        f"Error processing style guide {sg.id} for client {client_id}: {str(sg_error)}"
                    )
                    continue

            logger.info(
                f"Retrieved {len(style_guides_data)} style guides for client {client_id}"
            )
            
            return ResponseBuilder.success(
                data={
                    "client_id": client_id,
                    "client_name": client_name,
                    "style_guides": style_guides_data,
                    "count": len(style_guides_data),
                },
                message=(
                    "Style guides retrieved successfully"
                    if style_guides_data
                    else "No style guides found for this client"
                ),
                status_code=status.HTTP_200_OK,
            ).to_response()

        except Exception as e:
            logger.error(
                f"Error retrieving style guides for client {client_id}: {str(e)}",
                exc_info=True,
            )
            return ResponseBuilder.error(
                message="An error occurred while retrieving style guides. Please try again later.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()



class StyleGuideDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Style Guide by ID",
        operation_description="Retrieve detailed information about a specific style guide (without entries)",
        manual_parameters=[
            openapi.Parameter(
                "style_guide_id",
                openapi.IN_PATH,
                description="Style guide ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(description="Style guide retrieved successfully"),
            404: openapi.Response(description="Style guide not found"),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def get(self, request, style_guide_id):
        try:
            style_guide = get_object_or_404(
                StyleGuideConfig.objects.select_related(
                    "client", "source_language", "target_language", "created_by"
                ),
                id=style_guide_id,
            )

            client_data = None
            if style_guide.client:
                try:
                    client_data = {
                        "id": style_guide.client.id,
                        "name": style_guide.client.name,
                    }
                except AttributeError as e:
                    logger.warning(
                        f"Error accessing client data for style guide {style_guide_id}: {str(e)}"
                    )
                    client_data = None

            response_data = {
                "id": style_guide.id,
                "name": style_guide.name,
                "client": client_data,
                "source_language": (
                    {
                        "id": style_guide.source_language.id,
                        "name": style_guide.source_language.name,
                        "code": style_guide.source_language.code,
                    }
                    if style_guide.source_language
                    else None
                ),
                "target_language": (
                    {
                        "id": style_guide.target_language.id,
                        "name": style_guide.target_language.name,
                        "code": style_guide.target_language.code,
                    }
                    if style_guide.target_language
                    else None
                ),
                "created_at": (
                    style_guide.created_at.isoformat()
                    if style_guide.created_at
                    else None
                ),
                "updated_at": (
                    style_guide.updated_at.isoformat()
                    if style_guide.updated_at
                    else None
                ),
                "is_processed": style_guide.is_processed,
                "is_saved": style_guide.is_saved,
                "is_multi_file": style_guide.is_multi_file,
                "processing_error": style_guide.processing_error,
                "content_backup": style_guide.content_backup,
                "raw_content": style_guide.raw_content,
            }

            return ResponseBuilder.success(
                data=response_data,
                message=f"Style guide '{style_guide.name}' retrieved successfully",
            ).to_response()

        except StyleGuideConfig.DoesNotExist:
            return ResponseBuilder.error(
                message=f"Style guide with ID {style_guide_id} not found",
                status_code=status.HTTP_404_NOT_FOUND,
            ).to_response()
        except Exception as e:
            logger.error(f"Error retrieving style guide {style_guide_id}: {str(e)}")
            return ResponseBuilder.error(
                message=f"Failed to retrieve style guide: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Delete Style Guide",
        operation_description="Delete a style guide by ID",
        manual_parameters=[
            openapi.Parameter(
                "style_guide_id",
                openapi.IN_PATH,
                description="Style guide ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(description="Style guide deleted successfully"),
            404: openapi.Response(description="Style guide not found"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def delete(self, request, style_guide_id):
        try:
            style_guide = get_object_or_404(StyleGuideConfig, id=style_guide_id)
            name = style_guide.name
            style_guide.delete()

            return ResponseBuilder.success(
                message=f"Style guide '{name}' deleted successfully"
            ).to_response()

        except StyleGuideConfig.DoesNotExist:
            return ResponseBuilder.error(
                message=f"Style guide with ID {style_guide_id} not found",
                status_code=status.HTTP_404_NOT_FOUND,
            ).to_response()
        except Exception as e:
            logger.error(f"Error deleting style guide {style_guide_id}: {str(e)}")
            return ResponseBuilder.error(
                message=f"Failed to delete style guide: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()


class StyleGuideListingAPIView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = StyleGuideManager()

  
    @handle_exceptions("Failed to retrieve style guides")
    @log_api_call()
    @swagger_auto_schema(
        operation_description=(
            "List style guides. Filter by client_id and optionally by language pair "
            "(source_language_id + target_language_id). When both language params are "
            "provided, only style guides matching that exact pair are returned — mirrors "
            "the term-base list endpoint."
        ),
        manual_parameters=[
            openapi.Parameter(
                name="client_id",
                in_=openapi.IN_QUERY,
                description="Filter style guides by client id",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                name="source_language_id",
                in_=openapi.IN_QUERY,
                description="Filter style guides by source language id",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                name="target_language_id",
                in_=openapi.IN_QUERY,
                description="Filter style guides by target language id",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(description="Style guides retrieved successfully")
        },
    )
    def get(self, request, project_id=None):
        client_id = request.query_params.get("client_id")
        source_language_id = request.query_params.get("source_language_id")
        target_language_id = request.query_params.get("target_language_id")

        style_guides = StyleGuideConfig.objects.none()
        client = None

        if project_id:
            try:
                from apps.projects.models import Project

                project = Project.objects.select_related("client__client").get(pk=project_id)
                client_profile = project.client
                if client_profile and client_profile.client:
                    client = client_profile.client
            except Project.DoesNotExist:
                return ResponseBuilder.error(
                    message=f"Project with ID {project_id} not found",
                    status_code=status.HTTP_404_NOT_FOUND,
                ).to_response()

        if client:
            style_guides = StyleGuideConfig.objects.filter(
                client=client, is_processed=True
            )
        elif client_id:
            try:
                style_guides = StyleGuideConfig.objects.filter(
                    client_id=int(client_id), is_processed=True
                )
            except (TypeError, ValueError):
                style_guides = StyleGuideConfig.objects.none()
        else:
            style_guides = StyleGuideConfig.objects.none()

        # NOTE: language params (source_language_id / target_language_id) do
        # NOT filter the queryset. The FE wants the full client list so the
        # user can still see / pick non-matching style guides — language
        # match is enforced softly via the is_default override below, which
        # prevents the FE auto-default picker from selecting a default
        # authored for the wrong language pair.

        serializer = StyleGuideConfigSerializer(style_guides, many=True)
        data = list(serializer.data)

        # Defensive is_default override: when the caller passed a target/source
        # language param, force is_default=False on any item whose stored
        # language doesn't match. Keeps the FE auto-default picker from
        # selecting a default authored for a different language pair when
        # the response wasn't fully filtered (e.g. only one language param
        # was supplied, or filtering was relaxed upstream).
        #
        # StyleGuideConfigSerializer exposes source_language / target_language
        # as the language *code* string (e.g. "en"), not a dict — so we
        # resolve the requested IDs to codes once and compare strings.
        target_lang_code = None
        source_lang_code = None
        try:
            if target_language_id:
                target_lang_code = (
                    Language.objects.filter(id=int(target_language_id))
                    .values_list("code", flat=True)
                    .first()
                )
        except (TypeError, ValueError):
            target_lang_code = None
        try:
            if source_language_id:
                source_lang_code = (
                    Language.objects.filter(id=int(source_language_id))
                    .values_list("code", flat=True)
                    .first()
                )
        except (TypeError, ValueError):
            source_lang_code = None

        if target_lang_code or source_lang_code:
            for item in data:
                target_mismatch = (
                    target_lang_code is not None
                    and item.get("target_language") != target_lang_code
                )
                source_mismatch = (
                    source_lang_code is not None
                    and item.get("source_language") != source_lang_code
                )
                if target_mismatch or source_mismatch:
                    item["is_default"] = False

        response = ResponseBuilder.success(
            data=data,
            message="Style guides retrieved successfully",
        )
        return response.to_response()


class StyleGuideAPIView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = StyleGuideManager()
        self.multi_file_processor = MultiFileProcessor()

    @swagger_auto_schema(
        operation_summary="Upload style guide files",
        operation_description="Upload style guide files and extract text content only. No AI processing is performed. Use the AI processing API (/api/style-guide/ai-process/) to process the content with AI after upload.",
        consumes=["multipart/form-data"],
        manual_parameters=[
            openapi.Parameter(
                name="files",
                in_=openapi.IN_FORM,
                description="Upload multiple files (select multiple files)",
                type=openapi.TYPE_ARRAY,
                items=openapi.Items(type=openapi.TYPE_FILE),
                collection_format="multi",
                required=False,
            ),
            openapi.Parameter(
                name="file",
                in_=openapi.IN_FORM,
                description="Upload a single file",
                type=openapi.TYPE_FILE,
                required=False,
            ),
            openapi.Parameter(
                "client_id",
                openapi.IN_FORM,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "source_language_id",
                openapi.IN_FORM,
                description="Source language ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "target_language_id",
                openapi.IN_FORM,
                description="Target language ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "custom_name",
                openapi.IN_FORM,
                description="Optional custom name/version",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
    )
    def post(self, request):
        try:
            uploaded_files = request.FILES.getlist("files")
            single_file = request.FILES.get("file")

            if uploaded_files:
                return self._handle_multiple_files_upload(request, uploaded_files)
            elif single_file:
                return self._handle_single_file_upload(request, single_file)
            else:
                return Response(
                    {
                        "error": 'No files uploaded. Use "files" for multiple files or "file" for single file.'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            logger.error(f"Error initiating style guide upload: {str(e)}")
            return Response(
                {"error": f"Failed to initiate style guide upload: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _handle_single_file_upload(self, request, uploaded_file):
        try:
            required_fields = [
                "client_id",
                "source_language_id",
                "target_language_id",
            ]
            for field in required_fields:
                if field not in request.data:
                    return Response(
                        {"error": f"Missing required field: {field}"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            file_ext = uploaded_file.name.lower().split(".")[-1]
            if f".{file_ext}" not in self.manager.supported_extensions:
                return Response(
                    {
                        "error": f"Unsupported file type: .{file_ext}. Supported: {self.manager.supported_extensions}"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get parameters
            client_id = request.data.get("client_id")
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            custom_name = request.data.get("custom_name")

            try:
                client = Client.objects.get(id=client_id, is_deleted=False)
                source_language = Language.objects.get(id=source_language_id)
                target_language = Language.objects.get(id=target_language_id)
            except Client.DoesNotExist:
                return Response(
                    {"error": f"Client with id {client_id} not found"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            except Language.DoesNotExist as e:
                return Response(
                    {"error": f"Invalid language ID: {str(e)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if custom_name:
                style_guide_name = custom_name
            else:
                style_guide_name = self.manager._generate_version_name(
                    source_language, target_language, client.id
                )

            file_processor = FileProcessor()
            uploaded_file.seek(0)
            ext = Path(uploaded_file.name).suffix.lower()
            original_filename = uploaded_file.name

            # Handle DOC file conversion to PDF for better text extraction
            if ext == ".doc":
                pdf_bytes = file_processor._convert_office_upload_to_pdf_bytes(
                    uploaded_file
                )
                if pdf_bytes:
                    from django.core.files.uploadedfile import InMemoryUploadedFile
                    from io import BytesIO

                    pdf_file = BytesIO(pdf_bytes)
                    pdf_filename = Path(original_filename).stem + ".pdf"
                    uploaded_file = InMemoryUploadedFile(
                        pdf_file,
                        None,
                        pdf_filename,
                        "application/pdf",
                        len(pdf_bytes),
                        None,
                    )
                    logger.info(
                        f"Converted DOC file '{original_filename}' to PDF for text extraction"
                    )
                else:
                    uploaded_file.seek(0)
                    logger.warning(
                        f"Failed to convert DOC file '{original_filename}' to PDF, "
                        f"attempting direct text extraction"
                    )

            # Extract text from file
            extracted_text = file_processor.extract_text_from_uploaded_file(
                uploaded_file
            )

            if not extracted_text or not extracted_text.strip():
                return Response(
                    {"error": "Failed to extract text from file"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Create database record with extracted text only (no AI processing)
            with transaction.atomic():
                style_guide_config = StyleGuideConfig.objects.create(
                    created_by=request.user,
                    client=client,
                    name=style_guide_name,
                    source_language=source_language,
                    target_language=target_language,
                    raw_content=extracted_text,
                    content_backup="",
                    is_multi_file=False,
                    is_processed=False,
                )

                StyleGuideFile.objects.create(
                    style_guide=style_guide_config,
                    file_name=original_filename,
                    upload_order=1,
                )

            return Response(
                {
                    "success": True,
                    "message": "Style guide uploaded successfully. Use AI processing API to process with AI.",
                    "style_guide_id": style_guide_config.id,
                    "name": style_guide_name,
                    "file_count": 1,
                    "extracted_text": extracted_text,
                    "text_length": len(extracted_text),
                    "files": [{"name": original_filename}],
                    "status": "uploaded",
                    "is_multi_file": False,
                    "is_processed": False,
                    "ai_processing_available": True,
                    "ai_processing_endpoint": "/api/style-guide/ai-process/",
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            logger.error(f"Error uploading single file style guide: {str(e)}")
            return Response(
                {"error": f"Failed to upload style guide: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _handle_multiple_files_upload(self, request, uploaded_files):
        try:
            required_fields = ["client_id", "source_language_id", "target_language_id"]
            for field in required_fields:
                if field not in request.data:
                    return Response(
                        {
                            "error": f"Missing required field: {field}. For multiple files, use client_id, source_language_id, target_language_id"
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Get parameters
            client_id = request.data.get("client_id")
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            custom_name = request.data.get("custom_name")

            # Process multiple files and extract text
            result = self.multi_file_processor.process_multiple_files(
                files=uploaded_files,
                client_id=int(client_id),
                source_language_id=int(source_language_id),
                target_language_id=int(target_language_id),
                custom_name=custom_name,
                created_by_user=request.user,
            )

            if result["success"]:
                # Return immediate response with extracted text (no AI processing)
                return Response(
                    {
                        "success": True,
                        "message": "Style guide uploaded successfully. Use AI processing API to process with AI.",
                        "style_guide_id": result["style_guide_id"],
                        "name": result["name"],
                        "file_count": result["file_count"],
                        "extracted_text": result[
                            "extracted_text"
                        ],  # Return the extracted text
                        "text_length": result["text_length"],
                        "files": result["files"],
                        "status": "uploaded",
                        "is_multi_file": True,
                        "ai_processing_available": True,
                        "ai_processing_endpoint": f"/style-guide/ai-process/",
                    },
                    status=status.HTTP_201_CREATED,
                )
            else:
                return Response(
                    {"error": result["error"]}, status=status.HTTP_400_BAD_REQUEST
                )

        except Exception as e:
            logger.error(
                f"Error initiating multiple files style guide upload: {str(e)}"
            )
            return Response(
                {
                    "error": f"Failed to initiate multiple files style guide upload: {str(e)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class JobStyleGuideAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = StyleGuideManager()
        self.multi_file_processor = MultiFileProcessor()

    def post(self, request, job_id):
        try:
            job = get_object_or_404(Job, id=job_id)

            # Validate style guide ID if provided
            style_guide_id = request.data.get("style_guide_id")
            if style_guide_id:
                try:
                    from apps.style_guide.models import StyleGuideConfig

                    style_guide = StyleGuideConfig.objects.get(id=style_guide_id)
                except StyleGuideConfig.DoesNotExist:
                    return Response(
                        {"error": f"Style guide with ID {style_guide_id} not found"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Create or update job style guide configuration
            from apps.style_guide.models import JobStyleGuide

            job_style_guide, created = JobStyleGuide.objects.get_or_create(
                job=job,
                defaults={
                    "style_guide_id": style_guide_id,
                    "source_language": job.source_language,
                    "target_language": job.target_language,
                    "is_active": request.data.get("is_active", True),
                },
            )

            if not created:
                job_style_guide.style_guide_id = style_guide_id
                job_style_guide.is_active = request.data.get("is_active", True)
                job_style_guide.save()

            return Response(
                {
                    "success": True,
                    "message": "Style guide configuration updated successfully",
                    "job_id": job_id,
                    "style_guide_id": style_guide_id,
                    "created": created,
                },
                status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
            )

        except Exception as e:
            logger.error(f"Error configuring job style guide: {str(e)}")
            return Response(
                {"error": f"Failed to configure job style guide: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StyleGuideTaskStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, style_guide_id):
        try:
            style_guide = get_object_or_404(StyleGuideConfig, id=style_guide_id)
            if style_guide.created_by and style_guide.created_by != request.user:
                return Response(
                    {"error": "You do not have permission to view this style guide"},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Get basic info
            response_data = {
                "style_guide_id": style_guide.id,
                "name": style_guide.name,
                "is_processed": style_guide.is_processed,
                "created_at": style_guide.created_at,
                "updated_at": style_guide.updated_at,
                "is_multi_file": style_guide.is_multi_file,
            }

            # Option to include processed content (truncated)
            include_content = (
                request.query_params.get("include_content", "false").lower() == "true"
            )
            max_chars = int(request.query_params.get("max_chars", "5000"))

            # Check processing status
            if style_guide.is_processed:
                # Task completed successfully
                response_data.update(
                    {
                        "status": "completed",
                        "message": "Style guide processing completed successfully",
                        "content_length": (
                            len(style_guide.content_backup)
                            if style_guide.content_backup
                            else 0
                        ),
                        "has_content": bool(style_guide.content_backup),
                    }
                )

                if include_content and style_guide.content_backup:
                    content = style_guide.content_backup
                    if len(content) > max_chars:
                        content = content[:max_chars]
                        response_data["content_truncated"] = True
                    else:
                        response_data["content_truncated"] = False
                    response_data["content"] = content

                try:
                    entry_count = style_guide.entries.filter(is_active=True).count()
                    response_data["entry_count"] = entry_count
                except:
                    response_data["entry_count"] = 0

            else:
                if style_guide.processing_error:
                    response_data.update(
                        {
                            "status": "failed",
                            "message": "Style guide processing failed",
                            "error": style_guide.processing_error,
                        }
                    )
                else:
                    response_data.update(
                        {
                            "status": "processing",
                            "message": "Style guide is being processed",
                        }
                    )

            return Response(response_data)

        except Exception as e:
            logger.error(f"Error checking style guide task status: {str(e)}")
            return Response(
                {"error": f"Failed to check task status: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StyleGuideTaskStatusByTaskIDAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, task_id):
        try:
            # Try to get task result from Celery
            try:
                task_result = AsyncResult(task_id)

                response_data = {
                    "task_id": task_id,
                    "task_status": task_result.status,
                    "task_ready": task_result.ready(),
                    "task_successful": (
                        task_result.successful() if task_result.ready() else None
                    ),
                }

                # Get task info based on status
                if task_result.ready():
                    if task_result.successful():
                        result = task_result.result
                        if isinstance(result, dict) and result.get("success"):
                            response_data.update(
                                {
                                    "status": "completed",
                                    "message": "Style guide processing completed successfully",
                                    "style_guide_id": result.get("style_guide_id"),
                                    "content_length": result.get("content_length", 0),
                                }
                            )
                        else:
                            response_data.update(
                                {
                                    "status": "failed",
                                    "message": "Style guide processing failed",
                                    "error": str(result) if result else "Unknown error",
                                }
                            )
                    else:
                        response_data.update(
                            {
                                "status": "failed",
                                "message": "Style guide processing failed",
                                "error": (
                                    str(task_result.result)
                                    if task_result.result
                                    else "Task failed"
                                ),
                            }
                        )
                else:
                    response_data.update(
                        {
                            "status": "processing",
                            "message": "Style guide is being processed",
                        }
                    )

            except ImportError:
                # Celery not available, fallback to database check
                response_data = {
                    "task_id": task_id,
                    "status": "unknown",
                    "message": "Unable to check task status (Celery not available)",
                }

            return Response(response_data)

        except Exception as e:
            logger.error(f"Error checking task status by task ID: {str(e)}")
            return Response(
                {"error": f"Failed to check task status: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StyleGuideTextAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Style Guide Text Content",
        operation_description="Retrieve the text content (content_backup) of a specific style guide by ID",
        manual_parameters=[
            openapi.Parameter(
                "style_guide_id",
                openapi.IN_PATH,
                description="Style guide ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Style guide text content retrieved successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "id": openapi.Schema(
                            type=openapi.TYPE_INTEGER, description="Style guide ID"
                        ),
                        "name": openapi.Schema(
                            type=openapi.TYPE_STRING, description="Style guide name"
                        ),
                        "content_backup": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            description="Style guide text content",
                        ),
                        "is_processed": openapi.Schema(
                            type=openapi.TYPE_BOOLEAN,
                            description="Whether the style guide is processed",
                        ),
                    },
                ),
            ),
            404: openapi.Response(description="Style guide not found"),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def get(self, request, style_guide_id):
        try:
            style_guide = get_object_or_404(StyleGuideConfig, id=style_guide_id)
            response_data = {
                "id": style_guide.id,
                "name": style_guide.name,
                "content_backup": style_guide.content_backup,
                "is_processed": style_guide.is_processed,
                "is_saved": style_guide.is_saved,
                "created_at": (
                    style_guide.created_at.isoformat()
                    if style_guide.created_at
                    else None
                ),
                "updated_at": (
                    style_guide.updated_at.isoformat()
                    if style_guide.updated_at
                    else None
                ),
            }

            return ResponseBuilder.success(
                data=response_data,
                message=f"Style guide text content for '{style_guide.name}' retrieved successfully",
            ).to_response()

        except StyleGuideConfig.DoesNotExist:
            return ResponseBuilder.error(
                message=f"Style guide with ID {style_guide_id} not found",
                status_code=status.HTTP_404_NOT_FOUND,
            ).to_response()
        except Exception as e:
            logger.error(
                f"Error retrieving style guide text content {style_guide_id}: {str(e)}"
            )
            return ResponseBuilder.error(
                message=f"Failed to retrieve style guide text content: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()


class StyleGuideTextCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Create style guide from text content",
        operation_description="Creates a new style guide entry directly from provided text content without requiring file upload.",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Name for the style guide configuration",
                    example="Company Brand Guidelines",
                ),
                "content": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="The text content for the style guide",
                    example="Our company uses formal tone in all communications...",
                ),
                "source_language_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="ID of the source language",
                    example=1,
                ),
                "target_language_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="ID of the target language",
                    example=2,
                ),
                "client_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="ID of the client for this style guide",
                    example=1,
                ),
            },
            required=[
                "name",
                "content",
                "source_language_id",
                "target_language_id",
                "client_id",
            ],
        ),
        responses={
            201: openapi.Response(
                description="Style guide created successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                        "style_guide": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            description="Style guide configuration object",
                            properties={
                                "id": openapi.Schema(type=openapi.TYPE_INTEGER),
                                "name": openapi.Schema(type=openapi.TYPE_STRING),
                                "source_language": openapi.Schema(
                                    type=openapi.TYPE_STRING
                                ),
                                "target_language": openapi.Schema(
                                    type=openapi.TYPE_STRING
                                ),
                                "created_at": openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    format=openapi.FORMAT_DATETIME,
                                ),
                                "created_by": openapi.Schema(type=openapi.TYPE_STRING),
                                "entry_count": openapi.Schema(
                                    type=openapi.TYPE_INTEGER
                                ),
                            },
                        ),
                    },
                ),
            ),
            400: "Bad Request - Invalid input data",
            404: "Not Found - Language not found",
            500: "Internal Server Error",
        },
    )
    def post(self, request):
        try:
            name = request.data.get("name")
            content = request.data.get("content")
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            client_id = request.data.get("client_id")

            if not name:
                return Response(
                    {"success": False, "error": "name is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not content:
                return Response(
                    {"success": False, "error": "content is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not source_language_id:
                return Response(
                    {"success": False, "error": "source_language_id is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not target_language_id:
                return Response(
                    {"success": False, "error": "target_language_id is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not client_id:
                return Response(
                    {"success": False, "error": "client_id is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Validate languages and client exist
            try:
                source_language = Language.objects.get(id=source_language_id)
                target_language = Language.objects.get(id=target_language_id)
                from apps.clients.models import ClientProfile

                client = ClientProfile.objects.get(id=client_id)
            except Language.DoesNotExist:
                return Response(
                    {"success": False, "error": "Invalid language ID provided"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            except Exception:
                return Response(
                    {"success": False, "error": "Invalid client ID provided"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Create style guide configuration
            with transaction.atomic():
                style_guide_config = StyleGuideConfig.objects.create(
                    name=name,
                    content_backup=content,
                    source_language=source_language,
                    target_language=target_language,
                    client=client,
                    is_processed=False,
                    created_by=request.user,
                )

                logger.info(
                    f"Created style guide from text content: ID {style_guide_config.id}, Name: {name}"
                )

                # Serialize the response
                serializer = StyleGuideConfigSerializer(style_guide_config)

                return Response(
                    {
                        "success": True,
                        "message": "Style guide created successfully from text content",
                        "style_guide": serializer.data,
                    },
                    status=status.HTTP_201_CREATED,
                )

        except Exception as e:
            logger.error(f"Error creating style guide from text content: {str(e)}")
            return Response(
                {"success": False, "error": f"Failed to create style guide: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StyleGuideUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def _update_style_guide(self, request, style_guide_id):
        try:
            style_guide = get_object_or_404(StyleGuideConfig, id=style_guide_id)
            
            logger.info(
                f"Updating style guide ID {style_guide_id} (existing record: {style_guide.id}, name: {style_guide.name})"
            )
            if style_guide.created_by and style_guide.created_by != request.user:
                return ResponseBuilder.error(
                    message="You do not have permission to update this style guide",
                    status_code=status.HTTP_403_FORBIDDEN,
                ).to_response()

            updated_fields = []
            if "name" in request.data:
                new_name = request.data.get("name", "").strip()
                if new_name:
                    style_guide.name = new_name
                    updated_fields.append("name")
                else:
                    return ResponseBuilder.error(
                        message="Name cannot be empty if provided",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    ).to_response()

            # Update content_backup if provided
            if "content_backup" in request.data:
                style_guide.content_backup = request.data.get("content_backup", "")
                updated_fields.append("content_backup")

            # Update is_saved if provided
            if "is_saved" in request.data:
                style_guide.is_saved = bool(request.data.get("is_saved"))
                updated_fields.append("is_saved")

            # Save the style guide if any fields were updated
            if updated_fields:
                # Ensure we're updating the existing record, not creating a new one
                style_guide.save(update_fields=updated_fields)
                
                logger.info(
                    f"Style guide ID {style_guide.id} updated successfully. Updated fields: {updated_fields}"
                )

                # Prepare response data
                response_data = {
                    "id": style_guide.id,
                    "name": style_guide.name,
                    "is_saved": style_guide.is_saved,
                    "updated_at": (
                        style_guide.updated_at.isoformat()
                        if style_guide.updated_at
                        else None
                    ),
                    "updated_fields": updated_fields,
                }

                # Include content_backup in response if it was updated (but truncate for large content)
                if "content_backup" in updated_fields:
                    content_preview = (
                        style_guide.content_backup[:200] + "..."
                        if len(style_guide.content_backup or "") > 200
                        else style_guide.content_backup
                    )
                    response_data["content_backup_preview"] = content_preview

                return ResponseBuilder.success(
                    data=response_data,
                    message=f'Style guide updated successfully. Updated fields: {", ".join(updated_fields)}',
                ).to_response()
            else:
                return ResponseBuilder.error(
                    message="No valid fields provided for update",
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()

        except StyleGuideConfig.DoesNotExist:
            return ResponseBuilder.error(
                message=f"Style guide with ID {style_guide_id} not found",
                status_code=status.HTTP_404_NOT_FOUND,
            ).to_response()
        except Exception as e:
            logger.error(f"Error updating style guide {style_guide_id}: {str(e)}")
            return ResponseBuilder.error(
                message=f"Failed to update style guide: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Update style guide settings",
        operation_description="Update style guide name, content_backup, and is_saved flag. All fields are optional - only provided fields will be updated.",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="New name for the style guide (optional)",
                ),
                "content_backup": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="New content backup for the style guide (optional)",
                ),
                "is_saved": openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    description="Business logic flag to mark style guide as saved/active (optional)",
                ),
            },
        ),
        responses={
            200: openapi.Response(description="Style guide updated successfully"),
            400: openapi.Response(description="Bad request - invalid data"),
            403: openapi.Response(
                description="Forbidden - no permission to update this style guide"
            ),
            404: openapi.Response(description="Style guide not found"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def put(self, request, style_guide_id):
        return self._update_style_guide(request, style_guide_id)

    @swagger_auto_schema(
        operation_summary="Partially update style guide settings",
        operation_description="Partially update style guide name, content_backup, and is_saved flag. All fields are optional - only provided fields will be updated.",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="New name for the style guide (optional)",
                ),
                "content_backup": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="New content backup for the style guide (optional)",
                ),
                "is_saved": openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    description="Business logic flag to mark style guide as saved/active (optional)",
                ),
            },
        ),
        responses={
            200: openapi.Response(description="Style guide updated successfully"),
            400: openapi.Response(description="Bad request - invalid data"),
            403: openapi.Response(
                description="Forbidden - no permission to update this style guide"
            ),
            404: openapi.Response(description="Style guide not found"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def patch(self, request, style_guide_id):
        return self._update_style_guide(request, style_guide_id)


class StyleGuideUploadAPIView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.multi_file_processor = MultiFileProcessor()
        self.file_processor = FileProcessor()
        self.manager = StyleGuideManager()

    @swagger_auto_schema(
        operation_summary="Upload Style Guide Files",
        operation_description="Upload one or multiple style guide files for a specific client.",
        manual_parameters=[
            openapi.Parameter(
                "files",
                openapi.IN_FORM,
                description="Multiple files to upload (select multiple)",
                type=openapi.TYPE_ARRAY,
                items=openapi.Items(type=openapi.TYPE_FILE),
                collection_format="multi",
                required=False,
            ),
            openapi.Parameter(
                "file",
                openapi.IN_FORM,
                description="Single file to upload",
                type=openapi.TYPE_FILE,
                required=False,
            ),
            openapi.Parameter(
                "source_language_id",
                openapi.IN_FORM,
                description="Source language ID (optional - can be set later via update)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "target_language_id",
                openapi.IN_FORM,
                description="Target language ID (optional - can be set later via update)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "name",
                openapi.IN_FORM,
                description="Optional custom name (can be set later via update)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
        responses={
            201: openapi.Response(
                description="Files uploaded and text extracted successfully",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "Style guide files uploaded successfully",
                        "data": {
                            "style_guide_id": 1,
                            "name": "Brand Guidelines EN-FR",
                            "file_count": 2,
                            "extracted_text": "Combined text from files...",
                            "text_length": 5000,
                            "files": [
                                {"name": "file1.pdf"},
                                {"name": "file2.docx"}
                            ],
                            "is_multi_file": True,
                            "status": "uploaded",
                            "is_processed": False,
                            "ai_processing_endpoint": "/api/style-guide/ai-process/"
                        }
                    }
                }
            ),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Client or language not found"),
        },
    )
    def post(self, request, client_id):
        try:
            # Verify client exists
            client = get_object_or_404(Client, id=client_id, is_deleted=False)
            
            # Check for files
            uploaded_files = request.FILES.getlist("files")
            single_file = request.FILES.get("file")
            
            if uploaded_files:
                return self._handle_multiple_files_upload(
                    request, client, uploaded_files
                )
            elif single_file:
                # Single file upload
                return self._handle_single_file_upload(
                    request, client, single_file
                )
            else:
                return ResponseBuilder.validation_error(
                    message="No files uploaded",
                    error_details={
                        "files": ["Either 'files' (multiple) or 'file' (single) must be provided"]
                    }
                ).to_response()
                
        except Exception as e:
            logger.error(
                f"Error uploading style guide files for client {client_id}: {str(e)}",
                exc_info=True
            )
            return ResponseBuilder.error(
                message="Failed to upload style guide files",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    def _handle_single_file_upload(self, request, client, uploaded_file):
        try:
            # Get optional fields
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            custom_name = request.data.get("name")
            
            # Validate languages if provided
            source_language = None
            target_language = None
            if source_language_id or target_language_id:
                if not source_language_id or not target_language_id:
                    return ResponseBuilder.validation_error(
                        message="Both source_language_id and target_language_id must be provided together",
                        error_details={
                            "languages": ["Both source and target language IDs are required if one is provided"]
                        }
                    ).to_response()
                
                try:
                    source_language = Language.objects.get(id=source_language_id)
                    target_language = Language.objects.get(id=target_language_id)
                except Language.DoesNotExist as e:
                    return ResponseBuilder.validation_error(
                        message="Invalid language ID",
                        error_details={"language": [f"Language not found: {str(e)}"]}
                    ).to_response()
            
            file_ext = Path(uploaded_file.name).suffix.lower()
            if file_ext not in self.file_processor.supported_extensions:
                return ResponseBuilder.validation_error(
                    message="Unsupported file type",
                    error_details={
                        "file": [
                            f"Unsupported file type: {file_ext}. "
                            f"Supported: {self.file_processor.supported_extensions}"
                        ]
                    }
                ).to_response()
            
            # Handle DOC file conversion to PDF
            original_filename = uploaded_file.name
            converted_to_pdf = False
            
            if file_ext == ".doc":
                # Convert DOC to PDF
                pdf_bytes = self.file_processor._convert_office_upload_to_pdf_bytes(uploaded_file)
                if pdf_bytes:
                    # Replace the uploaded file with PDF bytes
                    from django.core.files.uploadedfile import InMemoryUploadedFile
                    from io import BytesIO
                    
                    # Create a new file-like object with PDF content
                    pdf_file = BytesIO(pdf_bytes)
                    pdf_filename = Path(original_filename).stem + ".pdf"
                    
                    # Create a new InMemoryUploadedFile with PDF content
                    uploaded_file = InMemoryUploadedFile(
                        pdf_file,
                        None,
                        pdf_filename,
                        'application/pdf',
                        len(pdf_bytes),
                        None
                    )
                    file_ext = ".pdf"
                    converted_to_pdf = True
                    logger.info(f"Converted DOC file '{original_filename}' to PDF '{pdf_filename}'")
                else:
                    # Reset file pointer for fallback extraction
                    uploaded_file.seek(0)
                    logger.warning(
                        f"Failed to convert DOC file '{original_filename}' to PDF. "
                        f"This may be due to: 1) LibreOffice not running properly, "
                        f"2) DOC file is corrupted, or 3) DOC format not supported. "
                        f"Attempting direct extraction as fallback."
                    )
            
            # Extract text from file (now PDF if conversion was successful)
            try:
                extracted_text = self.file_processor.extract_text_from_uploaded_file(
                    uploaded_file
                )
            except Exception as extract_error:
                logger.error(
                    f"Error extracting text from file {original_filename}: {str(extract_error)}",
                    exc_info=True
                )
                # If conversion succeeded but extraction failed, provide helpful error
                if converted_to_pdf:
                    error_msg = f"Failed to extract text from converted PDF. Original file: {original_filename}"
                    error_msg += ". The DOC to PDF conversion succeeded but text extraction failed."
                else:
                    error_msg = f"Failed to extract text from file: {str(extract_error)}"
                
                return ResponseBuilder.error(
                    message=error_msg,
                    error_details={
                        "file": original_filename,
                        "file_type": file_ext,
                        "converted_to_pdf": converted_to_pdf,
                        "error": str(extract_error)
                    },
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()
            
            if not extracted_text or not extracted_text.strip():
                error_msg = "Failed to extract text from file"
                if file_ext == ".doc":
                    error_msg = (
                        f"Failed to extract text from DOC file '{original_filename}'. "
                        f"DOC to PDF conversion failed and direct DOC extraction is not supported. "
                        f"Please convert the DOC file to PDF or DOCX format before uploading, "
                        f"or ensure LibreOffice is properly installed and accessible."
                    )
                
                return ResponseBuilder.error(
                    message=error_msg,
                    error_details={
                        "file": original_filename,
                        "file_type": file_ext,
                        "converted_to_pdf": converted_to_pdf,
                        "suggestion": "Convert DOC file to PDF or DOCX format before uploading" if file_ext == ".doc" else None
                    },
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()
            
            # Use custom name if provided, otherwise auto-generate
            if custom_name:
                style_guide_name = custom_name
            elif source_language and target_language:
                style_guide_name = self.manager._generate_version_name(
                    source_language, target_language, client.id
                )
            else:
                style_guide_name = f"Style Guide - {uploaded_file.name} (Pending)"
            
            # Create style guide record
            from django.db import transaction
            
            with transaction.atomic():
                style_guide_config = StyleGuideConfig.objects.create(
                    created_by=request.user,
                    client=client,
                    name=style_guide_name,
                    source_language=source_language,
                    target_language=target_language,
                    raw_content=extracted_text,
                    content_backup="",
                    is_multi_file=False,
                    is_processed=False,
                )
                
                # Create file tracking record (use original filename if converted, or current filename)
                file_name_to_store = original_filename if converted_to_pdf else uploaded_file.name
                StyleGuideFile.objects.create(
                    style_guide=style_guide_config,
                    file_name=file_name_to_store,
                    upload_order=1,
                )
            
            # Prepare file info
            file_info = {
                "name": uploaded_file.name,
                "original_name": original_filename if converted_to_pdf else None,
                "converted_to_pdf": converted_to_pdf
            }
            
            return ResponseBuilder.created(
                data={
                    "style_guide_id": style_guide_config.id,
                    "name": style_guide_name,
                    "file_count": 1,
                    "extracted_text": extracted_text,
                    "text_length": len(extracted_text),
                    "files": [file_info],
                    "is_multi_file": False,
                    "status": "uploaded",
                    "is_processed": False,
                    "source_language_id": source_language_id,
                    "target_language_id": target_language_id,
                    "needs_update": not (source_language_id and target_language_id),
                    "update_endpoint": f"/api/style-guide/client/{client.id}/style-guides/{style_guide_config.id}/",
                },
                message="Style guide file uploaded successfully. Update with languages and name using PATCH endpoint.",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error handling single file upload: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message="Failed to process file upload",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    def _handle_multiple_files_upload(self, request, client, uploaded_files):
        try:
            # Get optional fields
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            custom_name = request.data.get("name")
            
            # Validate languages if provided
            if source_language_id or target_language_id:
                if not source_language_id or not target_language_id:
                    return ResponseBuilder.validation_error(
                        message="Both source_language_id and target_language_id must be provided together",
                        error_details={
                            "languages": ["Both source and target language IDs are required if one is provided"]
                        }
                    ).to_response()
                
                try:
                    Language.objects.get(id=source_language_id)
                    Language.objects.get(id=target_language_id)
                except Language.DoesNotExist as e:
                    return ResponseBuilder.validation_error(
                        message="Invalid language ID",
                        error_details={"language": [f"Language not found: {str(e)}"]}
                    ).to_response()
            
            # Validate files using multi_file_processor
            validation = self.multi_file_processor.validate_files(uploaded_files)
            if not validation["valid"]:
                return ResponseBuilder.validation_error(
                    message="File validation failed",
                    error_details={"files": [validation["error"]]}
                ).to_response()
            
            # Process multiple files (pass None if languages not provided)
            result = self.multi_file_processor.process_multiple_files(
                files=uploaded_files,
                client_id=client.id,
                source_language_id=int(source_language_id) if source_language_id else None,
                target_language_id=int(target_language_id) if target_language_id else None,
                custom_name=custom_name,
                created_by_user=request.user,
            )
            
            if not result["success"]:
                return ResponseBuilder.error(
                    message=result.get("error", "Failed to process files"),
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()
            
            return ResponseBuilder.created(
                data={
                    "style_guide_id": result["style_guide_id"],
                    "name": result["name"],
                    "file_count": result["file_count"],
                    "extracted_text": result["extracted_text"],
                    "text_length": result["text_length"],
                    "files": result["files"],
                    "is_multi_file": True,
                    "status": "uploaded",
                    "is_processed": False,
                    "source_language_id": source_language_id,
                    "target_language_id": target_language_id,
                    "needs_update": not (source_language_id and target_language_id),
                    "update_endpoint": f"/api/style-guide/client/{client.id}/style-guides/{result['style_guide_id']}/",
                },
                message="Style guide files uploaded successfully. Update with languages and name using PATCH endpoint.",
            ).to_response()
            
        except Exception as e:
            logger.error(
                f"Error handling multiple files upload: {str(e)}", exc_info=True
            )
            return ResponseBuilder.error(
                message="Failed to process files upload",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()



class StyleGuideViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.file_processor = FileProcessor()
        self.multi_file_processor = MultiFileProcessor()
        self.manager = StyleGuideManager()

    def get_queryset(self):
        client_id = self.kwargs.get("client_id")
        queryset = StyleGuideConfig.objects.filter(client_id=client_id).select_related(
            "client",
            "source_language",
            "target_language",
            "created_by",
        ).prefetch_related("entries")

        search = self.request.query_params.get("search", None)
        if search:
            queryset = queryset.filter(name__icontains=search)

        return queryset.order_by("-created_at")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return StyleGuideConfigDetailSerializer
        elif self.action in ["create", "update", "partial_update"]:
            return StyleGuideConfigCreateUpdateSerializer
        return StyleGuideConfigListSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if getattr(self, "swagger_fake_view", False):
            return context
        client_id = self.kwargs.get("client_id")
        client = get_object_or_404(Client, id=client_id, is_deleted=False)
        context["client"] = client
        return context

    @swagger_auto_schema(
        operation_summary="List Style Guides for a Client",
        operation_description="Get a paginated list of all style guides for a specific client.",
        manual_parameters=[
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Search style guides by name",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Results per page (max: 100)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(description="Style guides retrieved successfully"),
            404: openapi.Response(description="Client not found"),
        },
    )
    def list(self, request, client_id=None):
        try:
            # Verify client exists
            client = get_object_or_404(Client, id=client_id, is_deleted=False)
            
            queryset = self.filter_queryset(self.get_queryset())
            page = self.paginate_queryset(queryset)
            
            if page is not None:
                serializer = self.get_serializer(page, many=True)
                return self.get_paginated_response(serializer.data)
            
            serializer = self.get_serializer(queryset, many=True)
            return ResponseBuilder.success(
                data=serializer.data,
                message="Style guides retrieved successfully",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error listing style guides for client {client_id}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message="Failed to retrieve style guides",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Retrieve Style Guide Details",
        operation_description="Get detailed information about a specific style guide",
        responses={
            200: openapi.Response(description="Style guide retrieved successfully"),
            404: openapi.Response(description="Style guide not found"),
        },
    )
    def retrieve(self, request, client_id=None, pk=None):
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            style_guide = get_object_or_404(self.get_queryset(), pk=pk)
            serializer = self.get_serializer(style_guide)
            
            return ResponseBuilder.success(
                data=serializer.data,
                message="Style guide retrieved successfully",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error retrieving style guide {pk}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message="Failed to retrieve style guide",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Create Style Guide",
        operation_description="Create a new style guide for a client.",
        request_body=StyleGuideConfigCreateUpdateSerializer,
        responses={
            201: openapi.Response(description="Style guide created successfully"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Client not found"),
        },
    )
    def create(self, request, client_id=None):
        try:
            # Verify client exists
            client = get_object_or_404(Client, id=client_id, is_deleted=False)
            
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            style_guide = serializer.save()
            
            # Return created style guide with detail serializer
            detail_serializer = StyleGuideConfigDetailSerializer(style_guide)
            
            return ResponseBuilder.created(
                data=detail_serializer.data,
                message="Style guide created successfully",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error creating style guide: {str(e)}", exc_info=True)
            if hasattr(e, "detail"):
                return ResponseBuilder.validation_error(
                    message="Validation failed",
                    error_details=e.detail,
                ).to_response()
            return ResponseBuilder.error(
                message="Failed to create style guide",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Update Style Guide",
        operation_description="Update an existing style guide (full update)",
        request_body=StyleGuideConfigCreateUpdateSerializer,
        responses={
            200: openapi.Response(description="Style guide updated successfully"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Style guide not found"),
        },
    )
    def update(self, request, client_id=None, pk=None):
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            style_guide = get_object_or_404(self.get_queryset(), pk=pk)
            serializer = self.get_serializer(style_guide, data=request.data)
            serializer.is_valid(raise_exception=True)
            updated_style_guide = serializer.save()
            
            # Return updated style guide with detail serializer
            detail_serializer = StyleGuideConfigDetailSerializer(updated_style_guide)
            response_data = detail_serializer.data
            response_data["style_guide_id"] = updated_style_guide.id
            response_data["file_id"] = updated_style_guide.id  # Add file_id (style guide ID)
            
            return ResponseBuilder.success(
                data=response_data,
                message="Style guide updated successfully",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error updating style guide {pk}: {str(e)}", exc_info=True)
            if hasattr(e, "detail"):
                return ResponseBuilder.validation_error(
                    message="Validation failed",
                    error_details=e.detail,
                ).to_response()
            return ResponseBuilder.error(
                message="Failed to update style guide",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Partially Update Style Guide",
        operation_description="Partially update an existing style guide. Supports JSON updates and file uploads.",
        request_body=no_body,
        consumes=["multipart/form-data"],
        manual_parameters=[
            openapi.Parameter(
                "files",
                openapi.IN_FORM,
                description="Multiple files to replace existing files (optional - only if updating files)",
                type=openapi.TYPE_ARRAY,
                items=openapi.Items(type=openapi.TYPE_FILE),
                collection_format="multi",
                required=False,
            ),
            openapi.Parameter(
                "file",
                openapi.IN_FORM,
                description="Single file to replace existing file (optional - only if updating file)",
                type=openapi.TYPE_FILE,
                required=False,
            ),
            openapi.Parameter(
                "name",
                openapi.IN_FORM,
                description="Style guide name (optional)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "source_language_id",
                openapi.IN_FORM,
                description="Source language ID (optional)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "target_language_id",
                openapi.IN_FORM,
                description="Target language ID (optional)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Style guide updated successfully",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "Style guide updated successfully",
                        "data": {
                            "id": 1,
                            "style_guide_id": 1,
                            "file_id": 1,
                            "name": "Updated Style Guide",
                            "file_count": 2,
                            "text_length": 5000,
                            "is_processed": False,
                            "files_replaced": True
                        }
                    }
                }
            ),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Style guide not found"),
        },
    )
    def partial_update(self, request, client_id=None, pk=None):
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            style_guide = get_object_or_404(self.get_queryset(), pk=pk)
            
            # Check if files are being uploaded
            uploaded_files = request.FILES.getlist("files")
            single_file = request.FILES.get("file")
            
            if uploaded_files or single_file:
                # Handle file upload + field updates
                if uploaded_files:
                    return self._handle_multiple_files_update(request, style_guide, uploaded_files, client_id)
                else:
                    return self._handle_single_file_update(request, style_guide, single_file, client_id)
            else:
                # Handle regular JSON/form field updates only
                serializer = self.get_serializer(style_guide, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                updated_style_guide = serializer.save()
                
                # Return updated style guide with detail serializer
                detail_serializer = StyleGuideConfigDetailSerializer(updated_style_guide)
                response_data = detail_serializer.data
                response_data["style_guide_id"] = updated_style_guide.id
                response_data["file_id"] = updated_style_guide.id  # Add file_id (style guide ID)
                
                return ResponseBuilder.success(
                    data=response_data,
                    message="Style guide updated successfully",
                ).to_response()
            
        except Exception as e:
            logger.error(f"Error partially updating style guide {pk}: {str(e)}", exc_info=True)
            if hasattr(e, "detail"):
                return ResponseBuilder.validation_error(
                    message="Validation failed",
                    error_details=e.detail,
                ).to_response()
            return ResponseBuilder.error(
                message="Failed to update style guide",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()
    
    def _handle_single_file_update(self, request, style_guide, uploaded_file, client_id):
        try:
            file_ext = Path(uploaded_file.name).suffix.lower()
            if file_ext not in self.file_processor.supported_extensions:
                return ResponseBuilder.validation_error(
                    message="Unsupported file type",
                    error_details={
                        "file": [
                            f"Unsupported file type: {file_ext}. "
                            f"Supported: {self.file_processor.supported_extensions}"
                        ]
                    }
                ).to_response()
            
            # Get optional fields from request
            name = request.data.get("name")
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            
            # Validate languages if provided
            source_language = None
            target_language = None
            if source_language_id or target_language_id:
                if not source_language_id or not target_language_id:
                    return ResponseBuilder.validation_error(
                        message="Both source_language_id and target_language_id must be provided together",
                        error_details={
                            "languages": ["Both source and target language IDs are required if one is provided"]
                        }
                    ).to_response()
                
                try:
                    source_language = Language.objects.get(id=source_language_id)
                    target_language = Language.objects.get(id=target_language_id)
                except Language.DoesNotExist as e:
                    return ResponseBuilder.validation_error(
                        message="Invalid language ID",
                        error_details={"language": [f"Language not found: {str(e)}"]}
                    ).to_response()
            
            # Extract text from new file
            extracted_text = self.file_processor.extract_text_from_uploaded_file(uploaded_file)
            
            if not extracted_text:
                return ResponseBuilder.error(
                    message="Failed to extract text from file",
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()
            
            # Update style guide with new file and other fields
            with transaction.atomic():
                # Delete old file records
                StyleGuideFile.objects.filter(style_guide=style_guide).delete()
                
                # Create new file record
                StyleGuideFile.objects.create(
                    style_guide=style_guide,
                    file_name=uploaded_file.name,
                    upload_order=1,
                )
                
                # Update content and processing status
                style_guide.raw_content = extracted_text
                style_guide.content_backup = None
                style_guide.is_processed = False
                style_guide.processing_error = None
                style_guide.is_multi_file = False
                
                # Update other fields if provided
                if name:
                    style_guide.name = name
                if source_language:
                    style_guide.source_language = source_language
                if target_language:
                    style_guide.target_language = target_language
                
                style_guide.save()
            
            # Return updated style guide
            detail_serializer = StyleGuideConfigDetailSerializer(style_guide)
            response_data = detail_serializer.data
            response_data["style_guide_id"] = style_guide.id
            response_data["file_id"] = style_guide.id  # Add file_id (style guide ID)
            response_data["file_count"] = 1
            response_data["text_length"] = len(extracted_text)
            response_data["files"] = [{"name": uploaded_file.name}]
            response_data["files_replaced"] = True
            
            return ResponseBuilder.success(
                data=response_data,
                message="Style guide file replaced and updated successfully. Text extracted. Reset is_processed to False.",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error handling single file update for style guide {style_guide.id}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message=f"Failed to update style guide file: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()
    
    def _handle_multiple_files_update(self, request, style_guide, uploaded_files, client_id):
        try:
            # Get optional fields from request
            name = request.data.get("name")
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            
            # Validate languages if provided
            if source_language_id or target_language_id:
                if not source_language_id or not target_language_id:
                    return ResponseBuilder.validation_error(
                        message="Both source_language_id and target_language_id must be provided together",
                        error_details={
                            "languages": ["Both source and target language IDs are required if one is provided"]
                        }
                    ).to_response()
                
                try:
                    Language.objects.get(id=source_language_id)
                    Language.objects.get(id=target_language_id)
                except Language.DoesNotExist as e:
                    return ResponseBuilder.validation_error(
                        message="Invalid language ID",
                        error_details={"language": [f"Language not found: {str(e)}"]}
                    ).to_response()
            
            # Validate files
            validation = self.multi_file_processor.validate_files(uploaded_files)
            if not validation["valid"]:
                return ResponseBuilder.validation_error(
                    message="File validation failed",
                    error_details={"files": [validation["error"]]}
                ).to_response()
            
            # Process multiple files
            result = self.multi_file_processor.process_multiple_files(
                files=uploaded_files,
                client_id=client_id,
                source_language_id=int(source_language_id) if source_language_id else None,
                target_language_id=int(target_language_id) if target_language_id else None,
                custom_name=name,
                created_by_user=request.user,
            )
            
            if not result["success"]:
                return ResponseBuilder.error(
                    message=result.get("error", "Failed to process files"),
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()
            
            # Update existing style guide with new content
            with transaction.atomic():
                # Delete old file records
                StyleGuideFile.objects.filter(style_guide=style_guide).delete()
                
                # Create new file records
                for idx, file_info in enumerate(result["files"], start=1):
                    StyleGuideFile.objects.create(
                        style_guide=style_guide,
                        file_name=file_info["name"],
                        upload_order=idx,
                    )
                
                # Update content and processing status
                style_guide.raw_content = result["extracted_text"]
                style_guide.content_backup = None
                style_guide.is_processed = False
                style_guide.processing_error = None
                style_guide.is_multi_file = True
                
                # Update other fields if provided
                if name:
                    style_guide.name = name
                if source_language_id:
                    style_guide.source_language_id = source_language_id
                if target_language_id:
                    style_guide.target_language_id = target_language_id
                
                style_guide.save()
            
            # Return updated style guide
            detail_serializer = StyleGuideConfigDetailSerializer(style_guide)
            response_data = detail_serializer.data
            response_data["style_guide_id"] = style_guide.id
            response_data["file_id"] = style_guide.id  # Add file_id (style guide ID)
            response_data["file_count"] = result["file_count"]
            response_data["text_length"] = result["text_length"]
            response_data["files"] = result["files"]
            response_data["files_replaced"] = True
            
            return ResponseBuilder.success(
                data=response_data,
                message="Style guide files replaced and updated successfully. Text extracted. Reset is_processed to False.",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error handling multiple files update for style guide {style_guide.id}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message=f"Failed to update style guide files: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Delete Style Guide",
        operation_description="Delete a style guide",
        responses={
            204: openapi.Response(description="Style guide deleted successfully"),
            404: openapi.Response(description="Style guide not found"),
        },
    )
    def destroy(self, request, client_id=None, pk=None):
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            style_guide = get_object_or_404(self.get_queryset(), pk=pk)
            style_guide.delete()
            
            return ResponseBuilder.success(
                data=None,
                message="Style guide deleted successfully",
                status_code=status.HTTP_200_OK,
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error deleting style guide {pk}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message="Failed to delete style guide",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()


class StyleGuideSetDefaultAPIView(APIView):
    """Toggle default status for a style guide within its client scope."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Toggle style guide as default for client",
        operation_description=(
            "Toggles the default status of a style guide. "
            "If already default, it is unset. If not default, any existing default "
            "for the same client is unset and this one becomes the default."
        ),
        responses={
            200: openapi.Response(description="Default status toggled"),
            404: openapi.Response(description="Not Found"),
        },
        tags=["style-guide"],
    )
    def patch(self, request, style_guide_id, client_id=None):
        style_guide = get_object_or_404(StyleGuideConfig, id=style_guide_id)

        if client_id is not None and style_guide.client_id != client_id:
            return ResponseBuilder.error(
                message="Style guide does not belong to the specified client.",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()

        with transaction.atomic():
            if style_guide.is_default:
                style_guide.is_default = False
                style_guide.save(update_fields=["is_default", "updated_at"])
            else:
                StyleGuideConfig.objects.filter(
                    client=style_guide.client, is_default=True
                ).update(is_default=False)
                style_guide.refresh_from_db()
                style_guide.is_default = True
                style_guide.save(update_fields=["is_default", "updated_at"])

        return ResponseBuilder.success(
            data=StyleGuideConfigListSerializer(style_guide).data,
            message="Style guide default status toggled successfully",
        ).to_response()

