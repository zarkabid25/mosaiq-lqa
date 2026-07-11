
import logging
import mimetypes
import os
import tempfile
from pathlib import Path

import pandas as pd
from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.ai_providers.serializers import ModelPricingSerializer
from apps.ai_providers.services.pricing_service import PricingService
from apps.clients.models import ClientProfile
from apps.jobs.models import Job
from apps.jobs.views import get_job_status_data
from apps.languages.models import Language
from apps.lqa.models import (
    AIProcessingResult,
    Arbitrator,
    FailedAIProcessing,
    FileUpload,
    FirstReview,
    LQAConfiguration,
    LQAFileProcessing,
    LQALog,
    LQASegment,
    LQASession,
    Reviewer2,
    Translation,
)
from apps.lqa.permissions import JobRolePermission, LQAAuthenticatedPermission
from apps.lqa.serializers import (
    AIProcessingResultSerializer,
    ArbitratorCreateBySegmentSerializer,
    ArbitratorListSerializer,
    CostEstimationRequestSerializer,
    CostEstimationResponseSerializer,
    FailedAIProcessingSerializer,
    FileUploadResponseSerializer,
    FileUploadSerializer,
    FileUploadUpdateSerializer,
    FirstReviewCreateSerializer,
    FirstReviewListSerializer,
    LQAConfigurationSerializer,
    LQALogSerializer,
    LQASegmentSerializer,
    LQASessionCreateSerializer,
    LQASessionDetailSerializer,
    LQASessionProgressSerializer,
    LQASessionSerializer,
    LQATranslationFileUploadRequestSerializer,
    LQATranslationFileUploadResponseSerializer,
    Reviewer2CreateBySegmentSerializer,
    Reviewer2ListSerializer,
    SegmentsIndexSerializer,
    TranslationCreateBySegmentSerializer,
    TranslationListSerializer,
    compute_segment_error_counts,
    review_error_action_to_disabled_flag,
)
from apps.lqa.services.ai_processing_service import AIProcessingService
from apps.lqa.services.cost_estimation_service import CostEstimationService
from apps.lqa.services.file_parser_service import FileParserService
from apps.lqa.services.file_processing_service import FileProcessingService
from apps.lqa.services.large_file_upload_service import TranslationFileUploadService
from apps.lqa.services.scorecard_service import ScorecardService
from apps.lqa.services.session_service import LQASessionService
from apps.projects.models import Project

logger = logging.getLogger(__name__)


def _compute_segment_navigation(all_segment_orders, completed_segment_orders, current_segment_order):
    """Compute navigation metadata for a segment within a stage.

    Args:
        all_segment_orders: sorted list of all segment_order values for this stage
        completed_segment_orders: set of segment_order values that are completed
        current_segment_order: the segment_order being viewed
    Returns:
        dict with previous_segment_order, next_segment_order, current_index,
        total_segments, completed_segments_count, can_submit_job
    """
    total = len(all_segment_orders)
    completed = len(completed_segment_orders)

    if not all_segment_orders:
        return {
            "previous_segment_order": None,
            "next_segment_order": None,
            "current_index": None,
            "total_segments": 0,
            "completed_segments_count": 0,
            "can_submit_job": False,
        }

    try:
        idx = all_segment_orders.index(current_segment_order)
    except ValueError:
        idx = None

    return {
        "previous_segment_order": all_segment_orders[idx - 1] if idx and idx > 0 else None,
        "next_segment_order": all_segment_orders[idx + 1] if idx is not None and idx < total - 1 else None,
        "current_index": idx + 1 if idx is not None else None,  # 1-based
        "total_segments": total,
        "completed_segments_count": completed,
        "can_submit_job": completed == total and total > 0,
    }


def _get_first_review_segment_orders(job):
    """Get sorted segment_orders and completed set for the First Review stage."""
    # Segments with errors from AI results
    ai_error_orders = set(
        AIProcessingResult.objects.filter(job=job).filter(
            Q(error_1_category__isnull=False) & ~Q(error_1_category='')
            | Q(error_2_category__isnull=False) & ~Q(error_2_category='')
            | Q(error_3_category__isnull=False) & ~Q(error_3_category='')
        ).values_list('segment_order', flat=True)
    )
    # Also include FirstReview records that have errors (reviewer-added)
    fr_error_orders = set(
        FirstReview.objects.filter(job=job, is_deleted=False).filter(
            Q(error_1_category__isnull=False) & ~Q(error_1_category='')
            | Q(error_2_category__isnull=False) & ~Q(error_2_category='')
            | Q(error_3_category__isnull=False) & ~Q(error_3_category='')
        ).values_list('segment_order', flat=True)
    )
    all_orders = sorted(ai_error_orders | fr_error_orders)
    completed = set(
        FirstReview.objects.filter(
            job=job, is_deleted=False, segment_status='completed'
        ).values_list('segment_order', flat=True)
    ) & set(all_orders)
    return all_orders, completed


def _get_translation_segment_orders(job):
    """Get sorted segment_orders and completed set for the Translation stage."""
    all_orders = sorted(
        FirstReview.objects.filter(job=job, is_deleted=False).filter(
            Q(action__in=['accept', 'edit'])
            | Q(action_1__in=['accept', 'edit'])
            | Q(action_2__in=['accept', 'edit'])
            | Q(action_3__in=['accept', 'edit'])
        ).values_list('segment_order', flat=True)
    )
    completed = set(
        Translation.objects.filter(
            job=job, is_deleted=False, segment_status='completed'
        ).values_list('segment_order', flat=True)
    ) & set(all_orders)
    return all_orders, completed


def _translator_locked_all_errors(translation):
    """Return True iff R2 has nothing actionable to decide on this segment.

    A populated error slot is *not actionable for R2* when any of these
    upstream resolutions hold:

    * ``first_review.action_N == 'accept'`` — R1 said no-error; the slot
      is resolved upstream and never reaches R2's pane as actionable.
    * ``first_review.action_N == 'reject'`` — R1 locked the slot as a
      confirmed/discarded error; the FE locks it all the way through
      to R2 and counts it as ``locked``.
    * ``first_review.action_N`` left to translator (``'edit'`` /
      ``'pending'``) AND ``translation.action_N == 'accept'`` —
      translator agreed (removed the error). The slot has nothing for
      R2 to validate either.

    Slots whose ``get_final_error_N_category`` is null (AI never flagged
    them) are skipped entirely — there is no error there.

    A segment is "locked" iff every populated slot is in one of those
    resolved states AND at least one is R1-rejected (``locked_any``).
    Such segments are filtered from R2's queue. As soon as ANY slot is
    translator-disagreed (or pending) on top of an R1 non-rejection,
    R2 must see the segment — it carries fresh translator decisions
    that need R2's review.
    """
    if translation is None:
        return False
    first_review = getattr(translation, "first_review", None)
    if first_review is None:
        return False

    # The translator FE only POSTs ``{action, comment}`` at segment level —
    # it does NOT send per-error fields. So a slot the translator removed
    # in the UI lands in the DB with ``Translation.action_N='pending'``,
    # even though the translator's intent was "no error here". When the
    # segment has at least one FR-locked slot, the segment-level reject is
    # already fully explained by that lock — pending per-error slots are
    # then presumed translator-removed and contribute nothing actionable.
    fr_locked_any = any(
        getattr(first_review, f"action_{n}", None) == "reject"
        for n in (1, 2, 3)
    )

    locked_any = False
    for n in (1, 2, 3):
        getter = getattr(translation, f"get_final_error_{n}_category", None)
        category = getter() if callable(getter) else None
        if not category:
            continue
        fr_action = getattr(first_review, f"action_{n}", None)
        t_action = getattr(translation, f"action_{n}", None)

        # Slot is "locked" iff R1 rejected it. Translator's reject on a
        # locked slot is just inherited (the FE blocks any other choice),
        # so it doesn't count as a fresh disagreement.
        if fr_action == "reject":
            locked_any = True
            continue

        # R1 did NOT lock this slot. Translator's explicit decisions take
        # priority and may override R1's accept (resurrecting the error).
        if t_action == "reject":
            # Fresh translator disagreement on a non-R1-locked slot → R2
            # has actionable work.
            return False
        if t_action == "accept":
            # Translator removed → not actionable for R2.
            continue

        # No explicit translator per-error decision. Defer to R1.
        if fr_action == "accept":
            continue  # R1 said no-error.
        # R1 didn't decide either. Disambiguate using the FE's known
        # behaviour: when the segment carries an FR lock elsewhere, the
        # segment-level reject is explained by that lock and a pending
        # per-error here means translator-removed.
        if fr_locked_any:
            continue
        return False
    return locked_any


def _maybe_auto_resolve_reviewer2(reviewer2_review, translation):
    """Reconcile a placeholder Reviewer2 row with the current auto-resolve
    rules every time it is fetched.

    Skipped entirely once a real R2 user has touched the row
    (``reviewer2_id`` is set) — never overwrite their work.

    For untouched placeholder rows:

    * If every populated error slot was rejected by R1 → mirror each
      R1-rejected slot as ``accept`` on R2 (the FE locks all errors,
      so R2 has nothing to click on; auto-resolve avoids the segment
      sitting in 'remaining' forever).
    * Otherwise → reset any stale ``accept`` left over from a previous
      auto-resolve under older rules, so a slot the translator merely
      disagreed on (without R1 having rejected it) lands at R2 with
      ``action_N='pending'`` instead of an inherited ``accept``.

    Returns True if a save was issued.
    """
    if reviewer2_review.reviewer2_id is not None:
        return False
    first_review = getattr(translation, "first_review", None)
    if first_review is None:
        return False

    if _translator_locked_all_errors(translation):
        changed = False
        for n in (1, 2, 3):
            target = (
                "accept"
                if getattr(first_review, f"action_{n}", None) == "reject"
                else "pending"
            )
            if getattr(reviewer2_review, f"action_{n}", "pending") != target:
                setattr(reviewer2_review, f"action_{n}", target)
                changed = True
        if changed:
            reviewer2_review.save()
        return changed

    # Mixed segment — must NOT auto-resolve. Reset any stale state.
    needs_reset = reviewer2_review.action != "pending" or any(
        getattr(reviewer2_review, f"action_{n}", "pending") != "pending"
        for n in (1, 2, 3)
    )
    if not needs_reset:
        return False
    for n in (1, 2, 3):
        setattr(reviewer2_review, f"action_{n}", "pending")
    reviewer2_review.action = "pending"
    reviewer2_review.save()
    return True


def _locked_everywhere_segment_orders(job):
    """Return the set of segment_orders for which every populated error slot
    was R1-rejected (translator-locked all the way). These segments have
    nothing actionable for R2 and are filtered out of R2's queue/navigation."""
    locked = set()
    translations = Translation.objects.filter(
        job=job, is_deleted=False
    ).select_related('first_review')
    for t in translations:
        if _translator_locked_all_errors(t):
            locked.add(t.segment_order)
    return locked


def _get_reviewer2_segment_orders(job):
    """Get sorted segment_orders and completed set for the Reviewer2 stage.

    Mirrors the list endpoint's hybrid behaviour: if at least one
    actionable segment exists, locked-everywhere segments are filtered
    out of navigation. If every segment is locked, return them all so
    the FE can render the auto-resolved state and the user can submit.
    """
    from_translation = set(
        Translation.objects.filter(
            job=job, action='reject', is_deleted=False
        ).values_list('segment_order', flat=True)
    )
    from_reviewer2 = set(
        Reviewer2.objects.filter(
            job=job, is_deleted=False
        ).values_list('segment_order', flat=True)
    )
    locked_orders = _locked_everywhere_segment_orders(job)
    union = from_translation | from_reviewer2
    actionable = union - locked_orders
    all_orders = sorted(actionable) if actionable else sorted(union)
    completed = set(
        Reviewer2.objects.filter(
            job=job, is_deleted=False, segment_status='completed'
        ).values_list('segment_order', flat=True)
    ) & set(all_orders)
    return all_orders, completed


def _reviewer2_has_fresh_reject(reviewer2_review):
    """Return True iff the R2 record explicitly rejected a per-error slot
    that R1 had **not** already locked.

    R2-rejects on R1-locked slots are pure inheritances (the FE locks the
    slot through to R2; the per-error 'reject' is just propagated R1
    state). Those carry no new R2 decision and do not warrant arbitration.

    A reject on a slot R1 left actionable is R2's own deliberate
    disagreement with the translator and IS a fresh dispute the
    arbitrator should resolve.
    """
    translation = getattr(reviewer2_review, 'translation', None)
    if translation is None:
        return False
    first_review = getattr(translation, 'first_review', None)
    if first_review is None:
        return False
    for n in (1, 2, 3):
        r2_action = getattr(reviewer2_review, f'action_{n}', None)
        if r2_action != 'reject':
            continue
        fr_action = getattr(first_review, f'action_{n}', None)
        if fr_action != 'reject':
            return True
    return False


def _reviewer2_eligible_for_arbitrator(reviewer2_review):
    """Return True iff this R2 record should escalate to the arbitrator.

    Eligibility:
    * ``action == 'edit'`` — R2 modified the error → arbitrator validates.
    * ``action == 'reject'`` with at least one *fresh* per-error reject
      (R1 had not already locked that slot) — R2 deliberately disagreed
      with the translator on a slot R2 had real authority over →
      arbitrator resolves the translator-vs-R2 dispute.

    Pure-inherited R2-rejects (every reject is on an R1-locked slot)
    and R2-accepts (Adopt Translator) terminate at R2.
    """
    if reviewer2_review.action == 'edit':
        return True
    if reviewer2_review.action != 'reject':
        return False
    return _reviewer2_has_fresh_reject(reviewer2_review)


def _get_arbitrator_segment_orders(job):
    """Get sorted segment_orders and completed set for the Arbitrator stage."""
    # R2-edited and R2-fresh-rejected segments escalate to the arbitrator.
    # Pure-inherited R2-rejects (every reject is just R1's lock propagated
    # through) and R2-accepts terminate at R2 — no new dispute.
    eligible_qs = Reviewer2.objects.filter(
        job=job, action__in=['edit', 'reject'], is_deleted=False
    ).select_related('translation', 'translation__first_review')
    from_reviewer2 = set(
        r.segment_order for r in eligible_qs
        if _reviewer2_eligible_for_arbitrator(r)
    )
    from_arbitrator = set(
        Arbitrator.objects.filter(
            job=job, is_deleted=False
        ).values_list('segment_order', flat=True)
    )
    all_orders = sorted(from_reviewer2 | from_arbitrator)
    completed = set(
        Arbitrator.objects.filter(
            job=job, is_deleted=False, segment_status='completed'
        ).values_list('segment_order', flat=True)
    ) & set(all_orders)
    return all_orders, completed


class LQAConfigurationViewSet(viewsets.ModelViewSet):
    """ViewSet for LQA Configuration CRUD operations"""

    queryset = LQAConfiguration.objects.all()
    serializer_class = LQAConfigurationSerializer
    permission_classes = [LQAAuthenticatedPermission]

    def get_queryset(self):
        """Filter configurations by user"""
        if not self.request.user.is_authenticated:
            return LQAConfiguration.objects.none()
        return LQAConfiguration.objects.filter(created_by=self.request.user)

    def perform_create(self, serializer):
        """Set the created_by field to current user"""
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["get"])
    def sessions(self, request, pk=None):
        """Get all sessions for this configuration"""
        configuration = self.get_object()
        sessions = LQASession.objects.filter(configuration=configuration)
        serializer = LQASessionSerializer(sessions, many=True)
        return Response(serializer.data)


class LQASessionViewSet(viewsets.ModelViewSet):
    """ViewSet for LQA Session CRUD operations"""

    queryset = LQASession.objects.all()
    serializer_class = LQASessionSerializer
    permission_classes = [LQAAuthenticatedPermission]

    def get_swagger_tags(self):
        return ["LQA Sessions"]

    def get_queryset(self):
        """Filter sessions by user"""
        if not self.request.user.is_authenticated:
            return LQASession.objects.none()
        return LQASession.objects.filter(created_by=self.request.user).select_related(
            "configuration", "project", "job", "input_file"
        )

    def get_serializer_class(self):
        """Use different serializers for different actions"""
        if self.action == "retrieve":
            return LQASessionDetailSerializer
        elif self.action == "create":
            return LQASessionCreateSerializer
        elif self.action in ["progress", "start", "cancel"]:
            return LQASessionProgressSerializer
        return LQASessionSerializer

    def perform_create(self, serializer):
        """Create session using service"""
        session = LQASessionService.create_session(
            name=serializer.validated_data["name"],
            configuration_id=serializer.validated_data["configuration_id"],
            project_id=serializer.validated_data["project_id"],
            input_file_id=serializer.validated_data["input_file_id"],
            created_by=self.request.user,
            job_id=serializer.validated_data.get("job_id"),
            description=serializer.validated_data.get("description", ""),
        )
        serializer.instance = session

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        """Start LQA processing for this session"""
        session = self.get_object()

        if session.status != "pending":
            return Response(
                {"error": "Session can only be started if it is pending"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        success = LQASessionService.start_processing(session.id)

        if success:
            # TODO: Start async processing task here
            serializer = self.get_serializer(session)
            return Response(serializer.data)
        else:
            return Response(
                {"error": "Failed to start processing"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel LQA processing for this session"""
        session = self.get_object()

        if session.status not in ["pending", "processing"]:
            return Response(
                {
                    "error": "Session can only be cancelled if it is pending or processing"
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        success = LQASessionService.cancel_processing(session.id)

        if success:
            serializer = self.get_serializer(session)
            return Response(serializer.data)
        else:
            return Response(
                {"error": "Failed to cancel processing"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class LQATranslationFileUploadAPIView(APIView):
    """API view for LQA translation file uploads"""

    permission_classes = [LQAAuthenticatedPermission]
    parser_classes = [MultiPartParser, FormParser]

    @swagger_auto_schema(
        request_body=LQATranslationFileUploadRequestSerializer,
        responses={
            202: LQATranslationFileUploadResponseSerializer,
            400: "Bad Request",
            404: "Not Found",
            500: "Internal Server Error",
        },
    )
    def post(self, request):
        """Handle translation file upload with immediate response and background processing"""
        try:
            # Validate request data using serializer
            serializer = LQATranslationFileUploadRequestSerializer(
                data=request.data, files=request.FILES
            )
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            # Extract validated data
            uploaded_file = serializer.validated_data["file"]
            client_name = serializer.validated_data["client_name"]
            source_language_code = serializer.validated_data["source_language_code"]
            target_language_code = serializer.validated_data["target_language_code"]
            project_name = serializer.validated_data.get("project_name")
            job_name = serializer.validated_data.get("job_name")

            # Extract file information
            original_filename = uploaded_file.name
            file_size = uploaded_file.size

            file_ext = Path(original_filename).suffix.lower()
            allowed_extensions = {
                ".mqxliff": "mqxliff",
                ".mxliff": "mqxliff",
                ".sdlxliff": "sdlxliff",
                ".xliff": "xliff",  # Standard XLIFF format
                ".xtmxliff": "xtmxliff",
                ".xlsx": "xlsx",
                ".csv": "csv",
                ".tsv": "csv",
            }
            file_type = allowed_extensions[file_ext]

            # Try to find client by name or domain
            client = (
                ClientProfile.objects.filter(
                    client__name__icontains=client_name
                ).first()
                or ClientProfile.objects.filter(
                    client__domain__icontains=client_name
                ).first()
            )

            if not client:
                return Response(
                    {"error": f'Client with name/domain "{client_name}" not found'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get languages (already validated in serializer)
            source_language = Language.objects.get(code=source_language_code)
            target_language = Language.objects.get(code=target_language_code)

            # Validate config if provided
            project = None
            if project_name:
                try:
                    project = Project.objects.get(project_name=project_name)
                except Project.DoesNotExist:
                    return Response(
                        {"error": f'Project with name "{project_name}" not found'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Validate job if provided
            job = None
            if job_name:
                try:
                    job = Job.objects.get(name=job_name, user=request.user)
                except Job.DoesNotExist:
                    return Response(
                        {"error": f'Job with name "{job_name}" not found'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Create upload record
            upload = TranslationFileUploadService.create_upload_record(
                original_filename=original_filename,
                file_type=file_type,
                user=request.user,
                project_id=project.id if project else None,
                job_id=job.id if job else None,
            )

            # Save file and extract metadata
            success = TranslationFileUploadService.save_uploaded_file(
                upload.id, uploaded_file, original_filename
            )

            if success:
                # Start background processing
                TranslationFileUploadService.start_background_processing(upload.id)

                # Return immediate response with original filename and upload progress
                return Response(
                    {
                        "success": True,
                        "message": "Translation file uploaded successfully. Processing started in background.",
                        "upload_id": upload.id,
                        "original_filename": original_filename,
                        "file_type": file_type,
                        "upload_progress": 100,
                        "upload_status": "uploaded",
                        "processing_status": "processing",
                        "task_id": upload.processing_task_id,
                        "status": "processing",
                    },
                    status=status.HTTP_202_ACCEPTED,
                )
            else:
                return Response(
                    {"error": "Failed to save uploaded file"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

        except Exception as e:
            logger.error(f"Error in translation file upload: {e}")
            return Response(
                {"error": f"Upload failed: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class LQASegmentViewSet(viewsets.ModelViewSet):
    """ViewSet for LQA Segment CRUD operations"""

    queryset = LQASegment.objects.all()
    serializer_class = LQASegmentSerializer
    permission_classes = [LQAAuthenticatedPermission]

    def get_swagger_tags(self):
        return ["LQA Segments"]

    def get_queryset(self):
        """Filter segments by user's sessions"""
        if not self.request.user.is_authenticated:
            return LQASegment.objects.none()
        return LQASegment.objects.filter(
            session__created_by=self.request.user
        ).select_related("session")


class LQALogViewSet(viewsets.ModelViewSet):
    """ViewSet for LQA Log CRUD operations"""

    queryset = LQALog.objects.all()
    serializer_class = LQALogSerializer
    permission_classes = [LQAAuthenticatedPermission]

    def get_swagger_tags(self):
        return ["LQA Logs"]

    def get_queryset(self):
        """Filter logs by user's sessions"""
        if not self.request.user.is_authenticated:
            return LQALog.objects.none()
        return LQALog.objects.filter(
            session__created_by=self.request.user
        ).select_related("session")


class LQASessionByProjectView(generics.ListAPIView):
    """List LQA sessions for a specific config"""

    serializer_class = LQASessionSerializer
    permission_classes = [LQAAuthenticatedPermission]

    def get_swagger_tags(self):
        return ["LQA Sessions"]

    def get_queryset(self):
        """Filter sessions by config and user"""
        if getattr(self, "swagger_fake_view", False):
            return LQASession.objects.none()
        project_id = self.kwargs["project_id"]
        return LQASession.objects.filter(
            project_id=project_id, created_by=self.request.user
        ).select_related("configuration", "config", "job", "input_file")


class LQASessionByJobView(generics.ListAPIView):
    """List LQA sessions for a specific job"""

    serializer_class = LQASessionSerializer
    permission_classes = [LQAAuthenticatedPermission]

    def get_swagger_tags(self):
        return ["LQA Sessions"]

    def get_queryset(self):
        """Filter sessions by job and user"""
        if getattr(self, "swagger_fake_view", False):
            return LQASession.objects.none()
        job_id = self.kwargs["job_id"]
        return LQASession.objects.filter(
            job_id=job_id, created_by=self.request.user
        ).select_related("configuration", "config", "job", "input_file")


class FileUploadAPIView(APIView):
    """API view for simplified file upload with immediate header extraction"""

    permission_classes = [LQAAuthenticatedPermission]
    parser_classes = [MultiPartParser, FormParser]

    def get_swagger_tags(self):
        return ["File Management"]

    @swagger_auto_schema(
        request_body=FileUploadSerializer,
        responses={
            201: FileUploadResponseSerializer,
            400: "Bad Request",
            500: "Internal Server Error",
        },
    )
    def post(self, request):
        """Handle file upload and extract headers immediately"""
        try:
            # Validate request data
            serializer = FileUploadSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            # Get uploaded file
            uploaded_file = serializer.validated_data["file"]
            original_name = uploaded_file.name

            # Ensure unique file_name by adding suffix if a file with the same name exists
            suffix = 1

            # If there is a dot, split into name and extension; otherwise treat whole as name
            if "." in original_name:
                path_obj = Path(original_name)
                name_without_ext = path_obj.stem
                ext = path_obj.suffix  # includes the dot, e.g. ".xlsx"
            else:
                name_without_ext = original_name
                ext = ""

            new_name = original_name
            while FileUpload.objects.filter(file_name=new_name).exists():
                new_name = f"{name_without_ext}_{suffix}{ext}"
                suffix += 1

            # Save the file in chunks for large file optimization
            storage_dir = os.path.join(default_storage.location, "file_uploads")
            os.makedirs(storage_dir, exist_ok=True)
            storage_relative_path = os.path.join("file_uploads", new_name)
            full_path = os.path.join(default_storage.location, storage_relative_path)

            chunk_size = 2 * 1024 * 1024  # 2MB chunks
            with open(full_path, "wb") as dest:
                for chunk in uploaded_file.chunks(chunk_size):
                    dest.write(chunk)

            # Create the DB record pointing to the already-saved file
            file_upload = FileUpload(
                file_name=new_name,
                created_by=request.user,
                include_hidden_rows=False,
                include_repetition=False,
            )
            file_upload.file_source.name = storage_relative_path
            file_upload.save()

            # Extract headers from the saved file
            file_path = default_storage.path(file_upload.file_source.name)
            headers_data = FileProcessingService.extract_headers_only(
                file_path, file_upload.file_name
            )

            # Update the record with extracted headers
            file_upload.headers = headers_data
            file_upload.save()

            # Return response with headers
            response_serializer = FileUploadResponseSerializer(file_upload)
            return Response(
                {
                    **response_serializer.data,
                    "message": "File uploaded and processed successfully.",
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            logger.error(f"Error in file upload: {e}")
            return Response(
                {"error": f"Upload failed: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class FileUploadUpdateAPIView(APIView):
    """API view for fetching and updating file upload metadata"""

    permission_classes = [LQAAuthenticatedPermission]

    def get_swagger_tags(self):
        return ["File Management"]

    @swagger_auto_schema(
        responses={
            200: FileUploadResponseSerializer,
            404: "Not Found",
        },
    )
    def get(self, request, file_id):
        """Fetch FileUpload metadata by id.

        Used by the S3 ingest flow on the frontend: after an S3 import
        finishes parsing, the FE refetches the row so it can build a
        FileTab with the same shape as drag-and-drop uploads. Filter
        mirrors the PUT below — the importing user is the only one who
        can read their own row.
        """
        try:
            file_upload = FileUpload.objects.get(
                id=file_id, created_by=request.user
            )
        except FileUpload.DoesNotExist:
            return Response(
                {"error": "File upload not found"}, status=status.HTTP_404_NOT_FOUND
            )
        return Response(
            FileUploadResponseSerializer(file_upload).data,
            status=status.HTTP_200_OK,
        )

    @swagger_auto_schema(
        request_body=FileUploadUpdateSerializer,
        responses={
            200: FileUploadResponseSerializer,
            400: "Bad Request",
            404: "Not Found",
        },
    )
    def put(self, request, file_id):
        """Update file upload metadata"""
        try:
            # Get file upload record
            try:
                file_upload = FileUpload.objects.get(
                    id=file_id, created_by=request.user
                )
            except FileUpload.DoesNotExist:
                return Response(
                    {"error": "File upload not found"}, status=status.HTTP_404_NOT_FOUND
                )

            # Validate update data
            serializer = FileUploadUpdateSerializer(
                file_upload, data=request.data, partial=True
            )
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            # Update the record
            serializer.save()

            # Return updated response
            response_serializer = FileUploadResponseSerializer(file_upload)
            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error updating file upload {file_id}: {e}")
            return Response(
                {"error": f"Update failed: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class JobProcessingStatisticsAPIView(APIView):
    """
    API view for job processing statistics across all LQA stages

    Provides summary statistics for different data sources:
    - ai_processing: LQA status distribution and error analysis
    - first_reviewer: Action distribution (accept/reject/edit/pending)
    - translator: Action distribution (accept/reject/pending)
    - reviewer2: Action distribution (accept/reject/edit/pending)
    - arbitrator: Action distribution (accept/reject/edit/pending)
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = None  # Allow all roles to view AI statistics

    @swagger_auto_schema(
        tags=["LQA - File Details"],
        operation_description="""
        **Get AI Processing Statistics**
       
        Retrieve comprehensive statistics about AI processing results for a specific job including:
        - LQA status distribution (Edited, Accepted, Rejected, etc.)
        - Total flagged errors count
        - Error breakdown by category and severity
        - Processing status summary
        - Overall job statistics
       
        **Response includes:**
        - Total segments processed
        - LQA status counts and percentages
        - Error category analysis
        - Error severity distribution
        - Processing completion rates
       
        **Use Cases:**
        - Job quality overview
        - AI accuracy assessment
        - Error pattern analysis
        - Progress tracking
        - Quality reporting
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to get AI processing statistics for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "source",
                openapi.IN_QUERY,
                description="Data source for statistics (default: ai_processing)",
                type=openapi.TYPE_STRING,
                required=False,
                enum=[
                    "ai_processing",
                    "first_reviewer",
                    "translator",
                    "reviewer2",
                    "arbitrator",
                ],
                example="ai_processing",
            ),
        ],
        responses={},
    )
    def get(self, request, job_id):
        """Get processing statistics for a job from specified data source"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Get data source parameter
            source = request.query_params.get("source", "ai_processing")

            # Validate source parameter
            valid_sources = [
                "ai_processing",
                "first_reviewer",
                "translator",
                "reviewer2",
                "arbitrator",
            ]
            if source not in valid_sources:
                return Response(
                    {
                        "error": f'Invalid source parameter. Must be one of: {", ".join(valid_sources)}'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get statistics based on source
            if source == "ai_processing":
                return self._get_ai_processing_statistics(job)
            elif source == "first_reviewer":
                return self._get_first_reviewer_statistics(job)
            elif source == "translator":
                return self._get_translator_statistics(job)
            elif source == "reviewer2":
                return self._get_reviewer2_statistics(job)
            elif source == "arbitrator":
                return self._get_arbitrator_statistics(job)

            return Response(
                {"error": "Unknown source"}, status=status.HTTP_400_BAD_REQUEST
            )

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _get_ai_processing_statistics(self, job):
        """Get statistics from AI processing results"""

        ai_results = AIProcessingResult.objects.filter(job=job, is_deleted=False)

        total_segments = ai_results.count()

        if total_segments == 0:
            return Response(
                {
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "source": "ai_processing",
                    "total_segments": 0,
                    "message": "No AI processing results found for this job",
                },
                status=status.HTTP_200_OK,
            )

        # Build AI processing statistics
        error_statistics = self._get_error_statistics(ai_results, total_segments)

        response_data = {
            "job_id": job.id,
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "source": "ai_processing",
            "flagged_errors": total_segments,
            "lqa_status_distribution": self._get_lqa_status_distribution(
                ai_results, total_segments
            ),
            "error_statistics": error_statistics,
        }

        return Response(response_data, status=status.HTTP_200_OK)

    def _get_first_reviewer_statistics(self, job):
        """Get statistics from first reviewer results"""

        # Get all first review records for this job
        first_reviews = FirstReview.objects.filter(job=job, is_deleted=False)

        total_segments = first_reviews.count()

        if total_segments == 0:
            return Response(
                {
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "source": "first_reviewer",
                    "flagged_errors": 0,
                    "message": "No first reviewer results found for this job",
                },
                status=status.HTTP_200_OK,
            )

        # Count actions taken by first reviewer
        action_counts = first_reviews.values("action").annotate(count=Count("id"))

        # Build action distribution
        action_distribution = {}
        for item in action_counts:
            action = item["action"]
            count = item["count"]
            if action:
                action_distribution[action] = count

        # Ensure all actions are represented (even if 0)
        for action in ["accept", "reject", "edit", "pending"]:
            if action not in action_distribution:
                action_distribution[action] = 0

        response_data = {
            "job_id": job.id,
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "source": "first_reviewer",
            "flagged_errors": total_segments,
            "action_distribution": action_distribution,
        }

        return Response(response_data, status=status.HTTP_200_OK)

    def _get_translator_statistics(self, job):
        """Get statistics from translator results"""

        # Get all translation records for this job
        translations = Translation.objects.filter(job=job, is_deleted=False)

        total_segments = translations.count()

        if total_segments == 0:
            return Response(
                {
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "source": "translator",
                    "flagged_errors": 0,
                    "message": "No translator results found for this job",
                },
                status=status.HTTP_200_OK,
            )

        # Count actions taken by translator (accept/reject only)
        action_counts = translations.values("action").annotate(count=Count("id"))

        # Build action distribution
        action_distribution = {}
        for item in action_counts:
            action = item["action"]
            count = item["count"]
            if action:
                action_distribution[action] = count

        # Ensure all translator actions are represented (even if 0)
        for action in ["accept", "reject", "pending"]:
            if action not in action_distribution:
                action_distribution[action] = 0

        response_data = {
            "job_id": job.id,
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "source": "translator",
            "flagged_errors": total_segments,
            "action_distribution": action_distribution,
        }

        return Response(response_data, status=status.HTTP_200_OK)

    def _get_reviewer2_statistics(self, job):
        """Get statistics from reviewer2 results"""
        # Get all reviewer2 records for this job
        reviewer2_records = Reviewer2.objects.filter(job=job, is_deleted=False)

        total_segments = reviewer2_records.count()

        if total_segments == 0:
            return Response(
                {
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "source": "reviewer2",
                    "flagged_errors": 0,
                    "message": "No reviewer2 results found for this job",
                },
                status=status.HTTP_200_OK,
            )

        # Count actions taken by reviewer2
        action_counts = reviewer2_records.values("action").annotate(count=Count("id"))

        # Build action distribution
        action_distribution = {}
        for item in action_counts:
            action = item["action"]
            count = item["count"]
            if action:
                action_distribution[action] = count

        # Ensure all reviewer2 actions are represented (even if 0)
        for action in ["accept", "reject", "edit", "pending"]:
            if action not in action_distribution:
                action_distribution[action] = 0

        response_data = {
            "job_id": job.id,
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "source": "reviewer2",
            "flagged_errors": total_segments,
            "action_distribution": action_distribution,
        }

        return Response(response_data, status=status.HTTP_200_OK)

    def _get_arbitrator_statistics(self, job):
        """Get statistics from arbitrator results"""
        # Get all arbitrator records for this job
        arbitrator_records = Arbitrator.objects.filter(job=job, is_deleted=False)

        total_segments = arbitrator_records.count()

        if total_segments == 0:
            return Response(
                {
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "source": "arbitrator",
                    "flagged_errors": 0,
                    "message": "No arbitrator results found for this job",
                },
                status=status.HTTP_200_OK,
            )

        # Count actions taken by arbitrator
        action_counts = arbitrator_records.values("action").annotate(count=Count("id"))

        # Build action distribution
        action_distribution = {}
        for item in action_counts:
            action = item["action"]
            count = item["count"]
            if action:
                action_distribution[action] = count

        # Ensure all arbitrator actions are represented (even if 0)
        for action in ["accept", "reject", "edit", "pending"]:
            if action not in action_distribution:
                action_distribution[action] = 0

        response_data = {
            "job_id": job.id,
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "source": "arbitrator",
            "flagged_errors": total_segments,
            "action_distribution": action_distribution,
        }

        return Response(response_data, status=status.HTTP_200_OK)

    def _get_processing_summary(self, ai_results, total_segments):
        """Get processing status summary"""
        status_counts = ai_results.values("processing_status").annotate(
            count=Count("id")
        )

        summary = {
            "completed": 0,
            "pending": 0,
            "processing": 0,
            "failed": 0,
            "completion_percentage": 0.0,
        }

        for item in status_counts:
            status_name = item["processing_status"]
            count = item["count"]
            if status_name in summary:
                summary[status_name] = count

        if total_segments > 0:
            summary["completion_percentage"] = round(
                (summary["completed"] / total_segments) * 100, 1
            )

        return summary

    def _get_lqa_status_distribution(self, ai_results, total_segments):
        """Get LQA status distribution with counts only"""
        lqa_status_counts = ai_results.values("lqa_status").annotate(count=Count("id"))

        distribution = {}

        for item in lqa_status_counts:
            lqa_status = item["lqa_status"]
            count = item["count"]

            if lqa_status:  # Only include non-null statuses
                distribution[lqa_status.lower()] = count

        return distribution

    def _get_error_statistics(self, ai_results, total_segments):
        """Get comprehensive error statistics"""
        # Count segments with at least one error
        segments_with_errors = ai_results.filter(
            Q(error_1_category__isnull=False)
            | Q(error_2_category__isnull=False)
            | Q(error_3_category__isnull=False)
        ).count()

        # Count total flagged errors
        total_flagged_errors = 0
        error_categories = {}
        error_severities = {}

        for result in ai_results:
            # Count errors per segment
            segment_errors = 0

            # Error 1
            if result.error_1_category:
                segment_errors += 1
                category = result.error_1_category
                severity = result.error_1_severity

                error_categories[category] = error_categories.get(category, 0) + 1
                if severity:
                    error_severities[severity] = error_severities.get(severity, 0) + 1

            # Error 2
            if result.error_2_category:
                segment_errors += 1
                category = result.error_2_category
                severity = result.error_2_severity

                error_categories[category] = error_categories.get(category, 0) + 1
                if severity:
                    error_severities[severity] = error_severities.get(severity, 0) + 1

            # Error 3
            if result.error_3_category:
                segment_errors += 1
                category = result.error_3_category
                severity = result.error_3_severity

                error_categories[category] = error_categories.get(category, 0) + 1
                if severity:
                    error_severities[severity] = error_severities.get(severity, 0) + 1

            total_flagged_errors += segment_errors

        error_rate_percentage = (
            round((segments_with_errors / total_segments) * 100, 1)
            if total_segments > 0
            else 0.0
        )

        return {
            "total_flagged_errors": total_flagged_errors,
            "segments_with_errors": segments_with_errors,
            "error_rate_percentage": error_rate_percentage,
            "error_breakdown_by_category": error_categories,
            "error_breakdown_by_severity": error_severities,
        }

    def _get_quality_metrics(self, ai_results, total_segments):
        """Get quality metrics and insights"""
        # Count segments by LQA status
        edited_count = ai_results.filter(lqa_status__iexact="edited").count()
        accepted_count = ai_results.filter(lqa_status__iexact="accepted").count()

        # Calculate average errors per segment
        total_errors = 0
        for result in ai_results:
            if result.error_1_category:
                total_errors += 1
            if result.error_2_category:
                total_errors += 1
            if result.error_3_category:
                total_errors += 1

        average_errors_per_segment = (
            round(total_errors / total_segments, 2) if total_segments > 0 else 0.0
        )

        return {
            "segments_requiring_editing": edited_count,
            "segments_accepted_as_is": accepted_count,
            "average_errors_per_segment": average_errors_per_segment,
        }


class AIProcessingResultsPagination(PageNumberPagination):
    """
    Custom pagination for AI Processing Results
    Optimized for performance with reasonable page sizes

    **Configuration:**
    - Default page size: 20 results
    - Maximum page size: 50 results
    - Query parameter: 'page_size'
    - Page parameter: 'page'

    **Usage:**
    - GET /api/lqa/ai-results/102/ (default: page 1, 10 results)
    - GET /api/lqa/ai-results/102/?page=2&page_size=5 (page 2, 5 results)
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50  # Reduced from 100 to prevent large queries


class AIProcessingResultsAPIView(APIView):
    """
    API to get all AI processing results for a specific job
    Requires authentication
    """

    permission_classes = [IsAuthenticated]
    pagination_class = AIProcessingResultsPagination

    @swagger_auto_schema(
        tags=["AI Processing Results"],
        operation_description="""
        Retrieve paginated AI processing results for a specific job.
       
        This endpoint returns AI processing results with track changes HTML,
        including original text, edited text, error categories, and rationales.
       
        **Features:**
        - Paginated results for better performance
        - Track changes HTML for frontend display
        - No authentication required
        - Ordered by segment order
       
        **Pagination Parameters:**
        - `page`: Page number (default: 1)
        - `page_size`: Results per page (default: 20, max: 50)
       
        **Example Usage:**
        - GET /api/lqa/ai-results/102/ (first page, 20 results)
        - GET /api/lqa/ai-results/102/?page=2&page_size=5 (second page, 5 results)
        - GET /api/lqa/ai-results/102/?page_size=20 (first page, 20 results)
       
        **Response includes:**
        - `count`: Total number of results
        - `next`: URL for next page (null if no next page)
        - `previous`: URL for previous page (null if no previous page)
        - `results`: Array of AI processing results
        - `job_info`: Basic job information
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to get AI results for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination. Use this to navigate through pages of results. Default: 1",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of results per page. Controls how many AI processing results are returned in each request. Default: 20, Maximum: 50",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=20,
            ),
        ],
    )
    def get(self, request, job_id):
        """
        Get paginated AI processing results for a job

        Args:
            job_id (int): ID of the job

        Returns:
            Response: Paginated AI processing results with total count
        """
        try:
            # Check if job exists
            try:
                job = Job.objects.get(id=job_id)
            except Job.DoesNotExist:
                logger.warning(f"Job with ID {job_id} not found")
                return Response(
                    {"error": f"Job with ID {job_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get all AI processing results for the job, ordered by segment_order
            queryset = AIProcessingResult.objects.filter(job=job).order_by(
                "segment_order"
            )

            # Get total count before pagination
            total_count = queryset.count()

            # Apply pagination
            paginator = self.pagination_class()
            paginated_results = paginator.paginate_queryset(queryset, request)

            # Serialize the results
            serializer = AIProcessingResultSerializer(paginated_results, many=True)

            # Prepare response with pagination info
            response_data = {
                "count": total_count,
                "next": paginator.get_next_link(),
                "previous": paginator.get_previous_link(),
                "results": serializer.data,
                "job_info": {
                    "id": job.id,
                    "name": job.name,
                    "status": job.status,
                    "stages": job.stages,
                },
            }

            logger.info(
                f"Retrieved {len(serializer.data)} AI processing results for job {job_id} (total: {total_count})"
            )

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(
                f"Error retrieving AI processing results for job {job_id}: {str(e)}"
            )
            return Response(
                {"error": "Internal server error"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class AITaskMonitoringAPIView(APIView):
    """
    API view for monitoring AI processing background tasks
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_description="Get AI processing task status and progress for a specific job",
        operation_summary="Get AI task status",
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="Job ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Task status retrieved successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "job_id": openapi.Schema(type=openapi.TYPE_INTEGER),
                        "task_id": openapi.Schema(type=openapi.TYPE_STRING),
                        "task_status": openapi.Schema(type=openapi.TYPE_STRING),
                        "job_status": openapi.Schema(type=openapi.TYPE_STRING),
                        "job_stage": openapi.Schema(type=openapi.TYPE_STRING),
                        "progress": openapi.Schema(type=openapi.TYPE_OBJECT),
                        "ai_processing_status": openapi.Schema(
                            type=openapi.TYPE_OBJECT
                        ),
                        "error_message": openapi.Schema(type=openapi.TYPE_STRING),
                    },
                ),
            ),
            404: openapi.Response(description="Job not found"),
            500: openapi.Response(description="Internal Server Error"),
        },
    )
    def get(self, request, job_id):
        """
        Get AI processing task status for a specific job

        Parameters:
        - job_id: Job ID to check task status for
        """
        try:
            # Get job
            job = get_object_or_404(Job, id=job_id)

            # Check if job has AI processing task
            if not job.ai_processing_task_id:
                return Response(
                    {
                        "success": True,
                        "job_id": job_id,
                        "task_id": None,
                        "task_status": "NO_TASK",
                        "job_status": job.status,
                        "job_stage": job.stages,
                        "message": "No AI processing task found for this job",
                    }
                )

            # Get task status from Celery
            from celery.result import AsyncResult

            task_result = AsyncResult(job.ai_processing_task_id)

            # Get AI processing status
            ai_status = AIProcessingService.get_processing_status(job_id)

            # Build response
            response_data = {
                "success": True,
                "job_id": job_id,
                "task_id": job.ai_processing_task_id,
                "task_status": task_result.status,
                "job_status": job.status,
                "job_stage": job.stages,
                "ai_processing_status": (
                    ai_status.get("data", {}) if ai_status.get("success") else {}
                ),
            }

            # Add task-specific information
            if task_result.status == "PENDING":
                response_data["message"] = "Task is waiting for execution"
            elif task_result.status == "STARTED":
                response_data["message"] = "Task is currently running"
            elif task_result.status == "SUCCESS":
                response_data["message"] = "Task completed successfully"
                response_data["result"] = task_result.result
            elif task_result.status == "FAILURE":
                response_data["message"] = "Task failed"
                response_data["error_message"] = str(task_result.info)
            elif task_result.status == "RETRY":
                response_data["message"] = "Task is being retried"
            else:
                response_data["message"] = f"Task status: {task_result.status}"

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error getting AI task status for job {job_id}: {str(e)}")
            return Response(
                {"success": False, "error": f"Failed to get task status: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_description="Cancel AI processing task for a specific job",
        operation_summary="Cancel AI task",
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="Job ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Task cancelled successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "job_id": openapi.Schema(type=openapi.TYPE_INTEGER),
                        "task_id": openapi.Schema(type=openapi.TYPE_STRING),
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                    },
                ),
            ),
            404: openapi.Response(description="Job not found"),
            500: openapi.Response(description="Internal Server Error"),
        },
    )
    def delete(self, request, job_id):
        """
        Cancel AI processing task for a specific job

        Parameters:
        - job_id: Job ID to cancel task for
        """
        try:
            # Get job
            job = get_object_or_404(Job, id=job_id)

            # Check if job has AI processing task
            if not job.ai_processing_task_id:
                return Response(
                    {
                        "success": False,
                        "error": "No AI processing task found for this job",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Cancel task from Celery
            from celery.result import AsyncResult

            task_result = AsyncResult(job.ai_processing_task_id)

            if task_result.status in ["PENDING", "STARTED", "RETRY"]:
                # Signal the async pipeline to stop gracefully via Redis
                from django.core.cache import cache
                cache.set(f"lqa:job:{job_id}:stop", "1", timeout=3600)
                cache.set(f"lqa:job:{job_id}:cancel", "1", timeout=3600)

                # Revoke the task (no terminate — thread pool doesn't support kill_job)
                task_result.revoke()

                # Update job status
                job.status = "cancelled"
                job.ai_processing_task_id = None
                job.save()

                return Response(
                    {
                        "success": True,
                        "job_id": job_id,
                        "task_id": job.ai_processing_task_id,
                        "message": "AI processing task cancelled successfully",
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                return Response(
                    {
                        "success": False,
                        "error": f"Cannot cancel task in status: {task_result.status}",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            logger.error(f"Error cancelling AI task for job {job_id}: {str(e)}")
            return Response(
                {"success": False, "error": f"Failed to cancel task: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class AITaskListAPIView(APIView):
    """
    API view for listing all AI processing tasks
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_description="Get list of all AI processing tasks with their status",
        operation_summary="List AI tasks",
        manual_parameters=[
            openapi.Parameter(
                "status",
                openapi.IN_QUERY,
                description="Filter by task status (PENDING, STARTED, SUCCESS, FAILURE, etc.)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "limit",
                openapi.IN_QUERY,
                description="Number of tasks to return (default: 50)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Tasks retrieved successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "tasks": openapi.Schema(
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(type=openapi.TYPE_OBJECT),
                        ),
                        "total_count": openapi.Schema(type=openapi.TYPE_INTEGER),
                    },
                ),
            ),
            500: openapi.Response(description="Internal Server Error"),
        },
    )
    def get(self, request):
        """
        Get list of all AI processing tasks
        """
        try:
            # Get query parameters
            status_filter = request.query_params.get("status")
            limit = int(request.query_params.get("limit", 50))

            # Get jobs with AI processing tasks
            jobs_with_tasks = Job.objects.filter(
                ai_processing_task_id__isnull=False
            ).order_by("-updated_at")

            # Apply status filter if provided
            if status_filter:
                jobs_with_tasks = jobs_with_tasks.filter(status=status_filter)

            # Limit results
            jobs_with_tasks = jobs_with_tasks[:limit]

            # Get task details for each job
            tasks_data = []
            from celery.result import AsyncResult

            for job in jobs_with_tasks:
                task_result = AsyncResult(job.ai_processing_task_id)

                task_info = {
                    "job_id": job.id,
                    "job_name": job.name,
                    "task_id": job.ai_processing_task_id,
                    "task_status": task_result.status,
                    "job_status": job.status,
                    "job_stage": job.stages,
                    "created_at": job.created_at.isoformat(),
                    "updated_at": job.updated_at.isoformat(),
                }

                # Add task result if available
                if task_result.status == "SUCCESS":
                    task_info["result"] = task_result.result
                elif task_result.status == "FAILURE":
                    task_info["error"] = str(task_result.info)

                tasks_data.append(task_info)

            return Response(
                {"success": True, "tasks": tasks_data, "total_count": len(tasks_data)},
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            logger.error(f"Error getting AI task list: {str(e)}")
            return Response(
                {"success": False, "error": f"Failed to get task list: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
class ArbitratorAPIView(APIView):
    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "arbitrator"

    @swagger_auto_schema(
        operation_summary="Get Arbitrator Decisions for a Job",
        operation_description="""
        **Get Arbitrator Decisions for a Job**
       
        Retrieve all arbitrator decisions for a specific job with pagination.
       
        **Data Flow:**
        - Only segments that were edited or rejected by Reviewer2 are available for arbitrator
        - Arbitrator can accept the reviewer2 decision or override it with their own decision
        - Arbitrator sees both translator and reviewer2 results for full context
       
        **Pagination:**
        - Results are paginated (20 items per page by default)
        - Use `page` parameter to navigate through results
       
        **Response includes:**
        - Arbitrator decision details
        - Reviewer2 context (source, target, rationale, comments)
        - Translation context (comments)
        - Final consolidated data (target text, error categories)
        """,
        manual_parameters=[
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination",
                type=openapi.TYPE_INTEGER,
                default=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of items per page",
                type=openapi.TYPE_INTEGER,
                default=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Arbitrator decisions retrieved successfully",
                schema=ArbitratorListSerializer(many=True),
            ),
            404: openapi.Response(
                description="Job not found",
                examples={
                    "application/json": {"success": False, "error": "Job not found"}
                },
            ),
        },
        tags=["Arbitrator"],
    )
    def get(self, request, job_id):
        """Get all arbitrator decisions for a job"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # R2-edited segments and R2-fresh-rejected segments escalate to
        # the arbitrator. Pure-inherited R2-rejects (every reject is just
        # R1's lock propagated through) and R2-accepts terminate at R2.
        eligible_reviewer2_reviews = [
            r for r in Reviewer2.objects.filter(
                job=job,
                action__in=["edit", "reject"],
                is_deleted=False,
            ).select_related(
                "translation",
                "translation__first_review",
                "translation__first_review__ai_processing_result",
            )
            if _reviewer2_eligible_for_arbitrator(r)
        ]

        # Get existing arbitrator decisions for these segments
        # IMPORTANT: Prefetch all relationships needed by the serializer
        existing_arbitrator_decisions = Arbitrator.objects.filter(
            job=job, reviewer2_review__in=eligible_reviewer2_reviews, is_deleted=False
        ).select_related(
            "reviewer2_review",
            "reviewer2_review__translation",
            "reviewer2_review__translation__first_review",
            "reviewer2_review__translation__first_review__ai_processing_result",
        )

        # Build list of all segments the arbitrator should see
        all_segments = []

        # Add existing arbitrator decisions
        for decision in existing_arbitrator_decisions:
            # Refresh reviewer2_review to ensure we have latest comments
            if decision.reviewer2_review:
                decision.reviewer2_review.refresh_from_db()
            all_segments.append(decision)

        # Add segments that don't have arbitrator decisions yet
        existing_reviewer2_ids = set(
            existing_arbitrator_decisions.values_list("reviewer2_review_id", flat=True)
        )
        for reviewer2_review in eligible_reviewer2_reviews:
            if reviewer2_review.id not in existing_reviewer2_ids:
                # Refresh reviewer2_review from database to ensure we have latest comments
                reviewer2_review.refresh_from_db()
                # Create unsaved Arbitrator object for segments not yet processed
                arbitrator_decision = Arbitrator(
                    job=job,
                    segment_order=reviewer2_review.segment_order,
                    reviewer2_review=reviewer2_review,
                    arbitrator=None,
                    action="pending",  # Not processed yet
                    is_deleted=False,
                )
                all_segments.append(arbitrator_decision)

        # Sort by segment_order
        all_segments.sort(key=lambda x: x.segment_order)

        # Apply pagination
        paginator = PageNumberPagination()
        paginator.page_size = request.GET.get("page_size", 20)
        paginated_queryset = paginator.paginate_queryset(all_segments, request)

        # Serialize the data
        serializer = ArbitratorListSerializer(paginated_queryset, many=True)

        # Get job metadata
        source_lang = (
            getattr(job.source_language, "code", None)
            if hasattr(job, "source_language") and job.source_language
            else None
        )
        target_lang = (
            getattr(job.target_language, "code", None)
            if hasattr(job, "target_language") and job.target_language
            else None
        )

        # Get paginated response and add job metadata
        response = paginator.get_paginated_response(serializer.data)
        response.data['job_name'] = getattr(job, "name", f"Job {job.id}")
        response.data['source_language'] = source_lang
        response.data['target_language'] = target_lang
        response.data['languages'] = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
        response.data['counts'] = compute_segment_error_counts(
            ArbitratorListSerializer(), all_segments
        )

        return response

    @swagger_auto_schema(
        operation_summary="Create or Update Arbitrator Decision",
        operation_description="""
        **Create or Update Arbitrator Decision**
       
        Create a new arbitrator decision or update an existing one for a segment. This endpoint allows arbitrator
        to submit their decisions (accept/reject/edit) for a specific segment. The API can be called multiple times
        for the same segment - subsequent calls will update the existing decision.
       
        **Required Fields:**
        - segment_id: ID of the segment being arbitrated
        - action: Action taken (accept, reject, edit)
       
        **Auto-Assigned:**
        - arbitrator: Automatically assigned from request context
        - reviewer2_review: Auto-populated from segment_id (finds corresponding reviewer2 review)
        - segment_order: Auto-populated from reviewer2 review
       
        **Conditional Fields:**
        - arbitrator_edited_target: Required when action is 'edit'
        - arbitrator_rationale: Optional rationale for decision (recommended for reject/edit actions)
        - comments: Arbitrator comments (final decision notes) - **IMPORTANT: This field allows arbitrator to add detailed comments to the response**
        - arbitrator_error_*: Optional arbitrator error corrections (only if edit)
       
        **Data Flow:**
        - Only segments that were edited or rejected by Reviewer2 are available for arbitrator
        - **Arbitrator sees BOTH Translator and Reviewer2 results:**
          - **Translator's comments** (translation_comments)
          - **Reviewer2's final target text, rationale, and comments** (reviewer2_* fields)
        - Arbitrator can either accept reviewer2's decision or override with their own
       
        **Note:** Simplified payload - only segment_id and action are required, all other data is auto-populated!
        """,
        request_body=ArbitratorCreateBySegmentSerializer,
        responses={
            200: openapi.Response(
                description="Arbitrator decision updated successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Arbitrator decision updated successfully",
                        "data": {
                            "id": 1,
                            "job": 102,
                            "segment_order": 1,
                            "action": "accept_reviewer2",
                            "override_action": None,
                            "arbitrator_edited_target": None,
                            "arbitrator_rationale": None,
                            "comments": "Reviewer2 decision is correct",
                            "arbitrated_at": "2024-01-15T10:30:00Z",
                        },
                    }
                },
            ),
            201: openapi.Response(
                description="Arbitrator decision created successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Arbitrator decision created successfully",
                        "data": {
                            "id": 1,
                            "job": 102,
                            "segment_order": 1,
                            "action": "override",
                            "override_action": "accept",
                            "arbitrator_edited_target": None,
                            "arbitrator_rationale": "Override decision",
                            "comments": "Final decision notes",
                            "arbitrated_at": "2024-01-15T10:30:00Z",
                        },
                    }
                },
            ),
            400: openapi.Response(
                description="Bad Request - Validation Error",
                examples={
                    "application/json": {
                        "success": False,
                        "error": {
                            "non_field_errors": [
                                "Segment 5 is not eligible for arbitrator. Reviewer2 action: accept"
                            ]
                        },
                    }
                },
            ),
            404: openapi.Response(
                description="Job or Reviewer2 review not found",
                examples={
                    "application/json": {
                        "success": False,
                        "error": "No reviewer2 review found for segment 5",
                    }
                },
            ),
        },
        tags=["Arbitrator"],
    )
    def post(self, request, job_id):
        """Create or update an arbitrator decision"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Create serializer with context
        serializer = ArbitratorCreateBySegmentSerializer(
            data=request.data, context={"job": job, "request": request}
        )

        if serializer.is_valid():
            # Save the serializer to create/update the record
            arbitrator_decision = serializer.save()

            # Check if this was a new creation or update
            if arbitrator_decision.pk:
                return Response(
                    {
                        "success": True,
                        "message": "Arbitrator decision created successfully",
                        "data": serializer.data,
                    },
                    status=status.HTTP_201_CREATED,
                )
            else:
                return Response(
                    {
                        "success": True,
                        "message": "Arbitrator decision updated successfully",
                        "data": serializer.data,
                    },
                    status=status.HTTP_200_OK,
                )
        else:
            return Response(
                {"success": False, "error": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )


class SubmitArbitratorAPIView(APIView):
    """
    API View for submitting Arbitrator decisions
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "arbitrator"

    @swagger_auto_schema(
        operation_summary="Submit Arbitrator Decisions",
        operation_description="""
        **Submit Arbitrator Decisions**
       
        Submit all arbitrator decisions for a job and mark job as completed.
       
        Also supports PM retroactive changes - if the job has already completed,
        this will recalculate scores for the Arbitrator stage.
       
        **Job Status Updates:**
        - job.stages = 'completed'
        - job.status = 'completed'
        - All stages are now complete
       
        **Response includes:**
        - Number of decisions submitted
        - Job completion confirmation
        - Final status information
        """,
        responses={
            200: openapi.Response(
                description="Arbitrator decisions submitted successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Arbitrator decisions submitted successfully and job completed",
                        "data": {
                            "decisions_submitted": 3,
                            "job_status": "completed",
                            "final_stage": "completed",
                        },
                    }
                },
            ),
            404: openapi.Response(
                description="Job not found",
                examples={
                    "application/json": {"success": False, "error": "Job not found"}
                },
            ),
        },
        tags=["Arbitrator"],
    )
    def post(self, request, job_id):
        """Submit all arbitrator decisions for a job"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Check if reviewer2 is completed
        status_data = get_job_status_data(job)

        if status_data["all_stages"]["reviewer_2"]["status"] != "completed":
            return Response(
                {
                    "success": False,
                    "error": "Arbitrator can only be submitted when reviewer2 is completed",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if this is a retroactive change (job has already completed)
        is_retroactive = status_data["current_stage"] != "Arbitrator"
       
        if is_retroactive:
            # PM retroactive change - just recalculate scores
            from apps.lqa.services.pm_retroactive_service import ScoreRecalculationService
           
            recalculated_scores = ScoreRecalculationService.recalculate_from_arbitrator(job)
           
            return Response(
                {
                    "success": True,
                    "message": "Arbitrator changes applied and scores recalculated",
                    "is_retroactive": True,
                    "recalculated_scores": recalculated_scores,
                    "data": {
                        "job_id": job.id,
                        "status": job.status,
                        "stages": job.stages,
                        "arbitrator_status": job.arbitrator_status,
                    },
                },
                status=status.HTTP_200_OK,
            )

        # Normal flow - job is at Arbitrator stage
        # Use StageCompletionService to handle completion
        from apps.lqa.services.stage_completion_service import StageCompletionService

        StageCompletionService.complete_arbitrator_stage(job)

        # Refresh to get updated status
        job.refresh_from_db()

        return Response(
            {
                "success": True,
                "message": "Arbitrator decisions submitted successfully and job completed",
                "data": {
                    "job_id": job.id,
                    "status": job.status,
                    "stages": job.stages,
                    "arbitrator_status": job.arbitrator_status,
                },
            },
            status=status.HTTP_200_OK,
        )


class ArbitratorSegmentsAPIView(APIView):
    """
    API View for getting segments available for Arbitrator
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Segments Available for Arbitrator",
        operation_description="""
        **Get Segments Available for Arbitrator**
       
        Retrieve all segments that are eligible for arbitrator decision (edited by Reviewer2).

        **Data Flow:**
        - Only segments that were edited by Reviewer2 are available for arbitrator
        - Shows both translator and reviewer2 context for full decision-making information
        - Includes pagination for large result sets

        **Query Parameters:**
        - action: Filter by reviewer2 action (default: shows 'edit')
        - page: Page number for pagination
        - page_size: Number of items per page
       
        **Response includes:**
        - Reviewer2 review details (source, target, rationale, comments)
        - Translation context (comments)
        - Arbitrator decision status (if exists)
        - Final consolidated data
       
        Returns paginated list of eligible segments with **BOTH Translator and Reviewer2 context** for full decision-making information.
        """,
        manual_parameters=[
            openapi.Parameter(
                "action",
                openapi.IN_QUERY,
                description="Filter by reviewer2 action",
                type=openapi.TYPE_STRING,
                enum=["edit", "reject"],
                default="both",
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination",
                type=openapi.TYPE_INTEGER,
                default=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of items per page",
                type=openapi.TYPE_INTEGER,
                default=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Segments retrieved successfully",
                schema=ArbitratorListSerializer(many=True),
            ),
            404: openapi.Response(
                description="Job not found",
                examples={
                    "application/json": {"success": False, "error": "Job not found"}
                },
            ),
        },
        tags=["Arbitrator"],
    )
    def get(self, request, job_id):
        """Get segments available for arbitrator"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # R2-edited and R2-fresh-rejected segments need arbitration.
        eligible_reviewer2_reviews = [
            r for r in Reviewer2.objects.filter(
                job=job,
                action__in=["edit", "reject"],
                is_deleted=False,
            ).select_related('translation', 'translation__first_review')
            if _reviewer2_eligible_for_arbitrator(r)
        ]

        # Get existing arbitrator decisions for these segments
        existing_arbitrator_decisions = Arbitrator.objects.filter(
            job=job, reviewer2_review__in=eligible_reviewer2_reviews, is_deleted=False
        )

        # Build list of all segments the arbitrator should see
        all_segments = []

        # Add existing arbitrator decisions
        for decision in existing_arbitrator_decisions:
            # Refresh reviewer2_review to ensure we have latest comments
            if decision.reviewer2_review:
                decision.reviewer2_review.refresh_from_db()
            all_segments.append(decision)

        # Add segments that don't have arbitrator decisions yet
        existing_reviewer2_ids = set(
            existing_arbitrator_decisions.values_list("reviewer2_review_id", flat=True)
        )
        for reviewer2_review in eligible_reviewer2_reviews:
            if reviewer2_review.id not in existing_reviewer2_ids:
                # Create unsaved Arbitrator object for segments not yet processed
                arbitrator_decision = Arbitrator(
                    job=job,
                    segment_order=reviewer2_review.segment_order,
                    reviewer2_review=reviewer2_review,
                    arbitrator=None,
                    action="pending",  # Not processed yet
                    is_deleted=False,
                )
                all_segments.append(arbitrator_decision)

        # Sort by segment_order
        all_segments.sort(key=lambda x: x.segment_order)

        # Apply pagination
        paginator = PageNumberPagination()
        paginator.page_size = request.GET.get("page_size", 20)
        paginated_queryset = paginator.paginate_queryset(all_segments, request)

        # Serialize the data
        serializer = ArbitratorListSerializer(paginated_queryset, many=True)

        return paginator.get_paginated_response(serializer.data)


class ArbitratorBySegmentAPIView(APIView):
    """
    API View for Arbitrator operations by segment
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "arbitrator"

    @swagger_auto_schema(
        operation_summary="Get Arbitrator Decision for a Specific Segment",
        operation_description="""
        **Get Arbitrator Decision for a Specific Segment (Simplified Format)**
       
        Retrieve the arbitrator decision for a specific segment in a job.
       
        **Data Flow:**
        - Only segments that were rejected by Reviewer2 are available for arbitrator
        - Shows full context including reviewer2 and translation details
       
        **Simplified Response Format:**
        - Clean, consolidated fields without redundancy
        - `final_target_text`: Latest change (Arbitrator → Reviewer2 → First Review → AI)
        - `rationale`: Latest rationale (Arbitrator → Reviewer2 → First Review → AI)
        - `comment`: Arbitrator's comment
        - `reviewer2_comment`: Reviewer2's comment
        - `translation_comment`: Translation's comment
        - `error_*`: Simplified error fields without prefixes
        """,
        responses={
            200: openapi.Response(
                description="Arbitrator decision retrieved successfully",
                examples={
                    "application/json": {
                        "id": 5,
                        "job": 102,
                        "segment_order": 1,
                        "arbitrator": 1,
                        "arbitrator_name": "admin admin",
                        "action": "reject",
                        "action_display": "Reject",
                        "source_text": "Agilent InfinityLab LC Solutions provide the broadest range of liquid chromatography options for any application and budget.",
                        "target_text": "Les solutions série LC Agilent InfinityLab offrent la plus large gamme d'options de chromatographie en phase liquide pour toutes les applications et tous les budgets.",
                        "final_target_text": "Les solutions série LC Agilent InfinityLab offrent la plus large gamme d'options de chromatographie en phase liquide pour toutes les applications et tous les budgets.",
                        "rationale": "string",
                        "comment": "string",
                        "reviewer2_comment": None,
                        "translation_comment": "string",
                        "error_1_category": "testing category for errors",
                        "error_1_severity": "testing",
                        "error_2_category": "string",
                        "error_2_severity": "string",
                        "error_3_category": "string",
                        "error_3_severity": "string",
                        "arbitrated_at": "2025-09-08T08:18:22.235544",
                        "updated_at": "2025-09-11T06:28:05.275726",
                    }
                },
            ),
            404: openapi.Response(
                description="Job or Arbitrator decision not found",
                examples={
                    "application/json": {
                        "success": False,
                        "error": "Arbitrator decision not found for segment 5",
                    }
                },
            ),
        },
        tags=["Arbitrator"],
    )
    def get(self, request, job_id, segment_order):
        """Get arbitrator decision for a specific segment"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Try to get existing arbitrator decision
        try:
            arbitrator_decision = Arbitrator.objects.select_related(
                "reviewer2_review",
                "reviewer2_review__translation",
                "reviewer2_review__translation__first_review",
                "reviewer2_review__translation__first_review__ai_processing_result",
            ).get(
                job=job, segment_order=segment_order, is_deleted=False
            )
            # Refresh reviewer2_review to ensure we have latest comments
            if arbitrator_decision.reviewer2_review:
                arbitrator_decision.reviewer2_review.refresh_from_db()
        except Arbitrator.DoesNotExist:
            # Check if there's a Reviewer2 review that's eligible for
            # arbitrator (edit, or reject with a fresh per-error reject).
            try:
                reviewer2_review = Reviewer2.objects.select_related(
                    "translation",
                    "translation__first_review",
                    "translation__first_review__ai_processing_result",
                ).get(
                    job=job,
                    segment_order=segment_order,
                    action__in=["edit", "reject"],
                    is_deleted=False,
                )
                if not _reviewer2_eligible_for_arbitrator(reviewer2_review):
                    raise Reviewer2.DoesNotExist
                # Refresh from database to ensure we have latest comments
                reviewer2_review.refresh_from_db()
                # Create virtual Arbitrator object for segments not yet processed
                arbitrator_decision = Arbitrator(
                    job=job,
                    segment_order=segment_order,
                    reviewer2_review=reviewer2_review,
                    arbitrator=None,
                    action="pending",
                    is_deleted=False,
                )
            except Reviewer2.DoesNotExist:
                return Response(
                    {
                        "success": False,
                        "error": f"Segment {segment_order} is not eligible for arbitrator. Reviewer2 must have action 'edit' or a fresh per-error reject.",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

        serializer = ArbitratorListSerializer(arbitrator_decision)
        data = serializer.data

        # Add navigation metadata
        all_orders, completed = _get_arbitrator_segment_orders(job)
        data.update(_compute_segment_navigation(all_orders, completed, segment_order))
        return Response(data, status=status.HTTP_200_OK)


class MyAssignedJobsAPIView(APIView):
    """
    Return jobs assigned to the current user, including both completed and pending assignments.
    Shows all jobs where the user is assigned, regardless of stage readiness.
    """

    permission_classes = [LQAAuthenticatedPermission]

    @swagger_auto_schema(
        operation_summary="List my assigned jobs (all statuses)",
        operation_description="""
        Returns all jobs where the current user is assigned as reviewer/translator/arbitrator.
        Includes both completed and pending assignments.
       
        For each job:
        - project name and job details
        - job stage, languages, and segment counts
        - per-role assignments and status
        """,
        tags=["LQA - Assignments"],
        responses={
            200: openapi.Response(description="Assigned jobs retrieved successfully")
        },
    )
    def get(self, request):
        try:
            user = request.user

            # Determine if user is PM/Admin/Staff
            is_pm_admin = (
                getattr(user, "is_superuser", False)
                or getattr(user, "is_staff", False)
                or (
                    getattr(user, "is_admin", lambda: False)()
                    if callable(getattr(user, "is_admin", None))
                    else getattr(user, "is_admin", False)
                )
                or (
                    getattr(user, "is_project_manager", lambda: False)()
                    if callable(getattr(user, "is_project_manager", None))
                    else getattr(user, "is_project_manager", False)
                )
            )

            if is_pm_admin:
                # PM/Admin/Staff see all jobs
                assigned_jobs = Job.objects.filter(is_deleted=False)
            else:
                # Normal users see only assigned jobs that are past ai1_processing stage
                # AND where they have accepted the notification (stage status is NOT "getting_ready")
                # "getting_ready" means notification was sent but user hasn't accepted yet
                reviewer_jobs = Job.objects.filter(
                    is_deleted=False, reviewer=user
                ).exclude(
                    reviewer_1_status="getting_ready"
                )
                translator_jobs = Job.objects.filter(
                    is_deleted=False, translator=user
                ).exclude(
                    translator_status="getting_ready"
                )
                arbitrator_jobs = Job.objects.filter(
                    is_deleted=False, arbitrator=user
                ).exclude(
                    arbitrator_status="getting_ready"
                )
                assigned_jobs = (
                    reviewer_jobs | translator_jobs | arbitrator_jobs
                ).exclude(
                    stages="ai1_processing"
                )  # Hide jobs still in AI processing

            results = []
            for job in assigned_jobs.distinct().order_by("id"):
                # Build single active assignment for the current user
                assignment = None
                user_job_stage = None

                # Determine the single most relevant stage for this user
                # Priority order: first_reviewer > translator > reviewer2 > arbitrator

                if job.reviewer_id == user.id:
                    # For reviewer, show only the next active stage in workflow

                    # Only show reviewer stages if AI processing is completed
                    if job.ai_processing_status == "completed":

                        # Check First Review status
                        first_reviewer_status = (
                            getattr(job, "first_reviewer_status", None)
                            if hasattr(job, "first_reviewer_status")
                            else getattr(job, "reviewer_1_status", None)
                        )

                        # Priority 1: Show First Review if it's not completed (highest priority)
                        if first_reviewer_status != "completed":
                            ai_segments_total = AIProcessingResult.objects.filter(
                                job=job, processing_status="completed"
                            ).count()
                            first_reviews = FirstReview.objects.filter(job=job)
                            fr_completed = first_reviews.exclude(
                                action="pending"
                            ).count()
                            fr_pending = ai_segments_total - fr_completed

                            assignment = {
                                "role": "first_reviewer",
                                "stage_status": first_reviewer_status or "pending",
                                "total_segments": ai_segments_total,
                                "completed": fr_completed,
                                "pending": fr_pending,
                            }
                            user_job_stage = "First Reviewer"

                        # Priority 2: Show Reviewer2 only if first review AND translator are both completed, but reviewer2 is not completed
                        elif first_reviewer_status == "completed":
                            translator_status = getattr(job, "translator_status", None)
                            reviewer2_status = getattr(job, "reviewer_2_status", None)

                            # Reviewer2 can only start after translator is completed
                            if (
                                translator_status == "completed"
                                and reviewer2_status != "completed"
                            ):
                                # Exclude locked-everywhere segments — these
                                # are auto-resolved upstream and don't appear
                                # in R2's queue (mirrors the list endpoint).
                                locked_orders = _locked_everywhere_segment_orders(job)
                                rejected_by_translator = Translation.objects.filter(
                                    job=job, action="reject"
                                ).exclude(segment_order__in=locked_orders).count()
                                reviewer2s = Reviewer2.objects.filter(
                                    job=job
                                ).exclude(segment_order__in=locked_orders)
                                r2_completed = reviewer2s.exclude(
                                    action="pending"
                                ).count()
                                r2_pending = rejected_by_translator - r2_completed

                                assignment = {
                                    "role": "reviewer2",
                                    "stage_status": reviewer2_status or "pending",
                                    "total_segments": rejected_by_translator,
                                    "completed": r2_completed,
                                    "pending": max(0, r2_pending),
                                }
                                user_job_stage = "Reviewer2"

                # Check translator stage only if no assignment yet and user is translator
                if job.translator_id == user.id and assignment is None:
                    # For translator - only show if first review is completed and translator is not completed
                    if job.ai_processing_status == "completed":
                        first_reviewer_status = (
                            getattr(job, "first_reviewer_status", None)
                            if hasattr(job, "first_reviewer_status")
                            else getattr(job, "reviewer_1_status", None)
                        )
                        translator_status = getattr(job, "translator_status", None)

                        # Translator can only start after first review is completed
                        if (
                            first_reviewer_status == "completed"
                            and translator_status != "completed"
                        ):
                            # Count segments where reviewer1 accepted/edited at least one
                            # per-error action — same logic as the translator list view.
                            accepted_by_first_reviewer = FirstReview.objects.filter(
                                job=job, is_deleted=False
                            ).filter(
                                Q(action__in=["accept", "edit"])
                                | Q(action_1__in=["accept", "edit"])
                                | Q(action_2__in=["accept", "edit"])
                                | Q(action_3__in=["accept", "edit"])
                            ).count()
                            translations = Translation.objects.filter(job=job)
                            tr_completed = translations.exclude(
                                action="pending"
                            ).count()
                            tr_pending = accepted_by_first_reviewer - tr_completed

                            assignment = {
                                "role": "translator",
                                "stage_status": translator_status or "pending",
                                "total_segments": accepted_by_first_reviewer,
                                "completed": tr_completed,
                                "pending": max(0, tr_pending),
                            }
                            user_job_stage = "Translator"

                # Check arbitrator stage only if no assignment yet and user is arbitrator
                if job.arbitrator_id == user.id and assignment is None:
                    # For arbitrator - only show if translator and reviewer2 are both completed
                    if job.ai_processing_status == "completed":
                        translator_status = getattr(job, "translator_status", None)
                        reviewer2_status = getattr(job, "reviewer_2_status", None)
                        arbitrator_status = getattr(job, "arbitrator_status", None)

                        # Arbitrator can only start after both translator and reviewer2 are completed
                        if (
                            translator_status == "completed"
                            and reviewer2_status == "completed"
                            and arbitrator_status != "completed"
                        ):
                            rejected_by_reviewer2 = sum(
                                1 for r in Reviewer2.objects.filter(
                                    job=job, action__in=["edit", "reject"]
                                ).select_related('translation', 'translation__first_review')
                                if _reviewer2_eligible_for_arbitrator(r)
                            )
                            arbitrators = Arbitrator.objects.filter(job=job)
                            arb_completed = arbitrators.exclude(
                                action="pending"
                            ).count()
                            arb_pending = rejected_by_reviewer2 - arb_completed

                            assignment = {
                                "role": "arbitrator",
                                "stage_status": arbitrator_status or "pending",
                                "total_segments": rejected_by_reviewer2,
                                "completed": arb_completed,
                                "pending": max(0, arb_pending),
                            }
                            user_job_stage = "Arbitrator"

                # Include jobs based on user type - only if there's an active assignment or user is PM/Admin
                if assignment or is_pm_admin:
                    # Prepare assignments array (single assignment or empty for PM/Admin)
                    assignments = [assignment] if assignment else []

                    # Compute status output
                    if assignment:
                        status_value = assignment["stage_status"]
                    else:
                        # For PM/Admin with no direct assignment, show overall job status
                        status_value = getattr(job, "stages", None)

                    # For PM/Admin without direct assignment, show overall job stage
                    if not user_job_stage and is_pm_admin:
                        stage_display = {
                            "ai1_processing": "AI Processing",
                            "reviewer_1": "First Review",
                            "translator": "Translator",
                            "reviewer2": "Reviewer2",
                            "arbitrator": "Arbitrator",
                            "completed": "Completed",
                        }.get(job.stages, job.stages)
                        user_job_stage = stage_display

                    results.append(
                        {
                            "job_id": job.id,
                            "project_name": (
                                getattr(job.project, "project_name", None)
                                if hasattr(job, "project") and job.project
                                else None
                            ),
                            "job_name": getattr(job, "name", f"Job {job.id}"),
                            "job_stage": user_job_stage,
                            "source_language": (
                                getattr(job.source_language, "code", None)
                                if hasattr(job, "source_language")
                                and job.source_language
                                else None
                            ),
                            "target_language": (
                                getattr(job.target_language, "code", None)
                                if hasattr(job, "target_language")
                                and job.target_language
                                else None
                            ),
                            "assigned_to_me": bool(assignment),
                            "assignments": assignments,
                            "status": status_value,
                        }
                    )

            return Response(results, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CompletedJobsPagination(PageNumberPagination):
    """Pagination for completed jobs list"""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50


class MyCompletedJobsAPIView(APIView):
    """
    API view for viewing completed jobs for the current user

    Shows all jobs where the user has completed their assigned work,
    with details about what work was completed and when.
    """

    permission_classes = [LQAAuthenticatedPermission]
    pagination_class = CompletedJobsPagination

    @swagger_auto_schema(
        operation_summary="List my completed jobs",
        operation_description="""
        Returns all jobs where the current user has completed their assigned work.
        Shows the user's completed assignments with work details and completion dates.
       
        **Response includes:**
        - Job and project information
        - Completed role and stage details
        - Work statistics (segments processed)
        - Completion timestamps
        - Pagination support
       
        **Use Cases:**
        - View work history
        - Track completed assignments
        - Generate work reports
        - Performance tracking
        """,
        tags=["LQA - Assignments"],
        manual_parameters=[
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
                description="Number of results per page (max 50)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=10,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Completed jobs retrieved successfully",
                examples={
                    "application/json": {
                        "count": 25,
                        "next": "http://localhost:8000/api/lqa/my-completed-jobs/?page=2",
                        "previous": None,
                        "results": [
                            {
                                "job_id": 102,
                                "project_name": "EN to FR Translation",
                                "job_name": "Agilent",
                                "source_language": "en-US",
                                "target_language": "fr",
                                "completed_role": "first_reviewer",
                                "stage_status": "completed",
                                "work_completed": {
                                    "total_segments": 90,
                                    "segments_processed": 90,
                                    "completion_rate": 100.0,
                                },
                                "completion_details": {
                                    "actions_taken": {
                                        "accept": 52,
                                        "edit": 38,
                                        "reject": 0,
                                    },
                                    "completed_at": "2025-09-04T06:23:16.184024Z",
                                },
                            }
                        ],
                    }
                },
            )
        },
    )
    def get(self, request):
        """Get completed jobs for the current user with pagination"""
        try:
            user = request.user

            # Find all jobs where user has completed their assigned work
            completed_jobs_data = []

            # Check jobs where user was reviewer and completed first review
            first_reviewer_jobs = Job.objects.filter(
                reviewer=user, reviewer_1_status="completed", is_deleted=False
            ).select_related("project", "source_language", "target_language")

            for job in first_reviewer_jobs:
                completed_jobs_data.append(
                    self._build_completed_job_data(job, user, "first_reviewer")
                )

            # Check jobs where user was translator and completed translation
            translator_jobs = Job.objects.filter(
                translator=user, translator_status="completed", is_deleted=False
            ).select_related("project", "source_language", "target_language")

            for job in translator_jobs:
                completed_jobs_data.append(
                    self._build_completed_job_data(job, user, "translator")
                )

            # Check jobs where user was reviewer2 and completed review2
            reviewer2_jobs = Job.objects.filter(
                reviewer=user,  # Same user as first reviewer
                reviewer_2_status="completed",
                is_deleted=False,
            ).select_related("project", "source_language", "target_language")

            for job in reviewer2_jobs:
                completed_jobs_data.append(
                    self._build_completed_job_data(job, user, "reviewer2")
                )

            # Check jobs where user was arbitrator and completed arbitration
            arbitrator_jobs = Job.objects.filter(
                arbitrator=user, arbitrator_status="completed", is_deleted=False
            ).select_related("project", "source_language", "target_language")

            for job in arbitrator_jobs:
                completed_jobs_data.append(
                    self._build_completed_job_data(job, user, "arbitrator")
                )

            # Remove duplicates and combine roles for same job
            unique_jobs = {}
            for job_data in completed_jobs_data:
                job_id = job_data["job_id"]
                if job_id not in unique_jobs:
                    unique_jobs[job_id] = job_data
                else:
                    # If same job appears multiple times, show the most recent completed role
                    existing = unique_jobs[job_id]
                    current_completed_at = job_data.get("completion_details", {}).get(
                        "completed_at", ""
                    )
                    existing_completed_at = existing.get("completion_details", {}).get(
                        "completed_at", ""
                    )

                    # Keep the most recently completed role
                    if current_completed_at and (
                        not existing_completed_at
                        or current_completed_at > existing_completed_at
                    ):
                        unique_jobs[job_id] = job_data

            # Convert to list and sort by job ID (simple sorting)
            completed_jobs_list = list(unique_jobs.values())
            completed_jobs_list.sort(key=lambda x: x.get("job_id", 0), reverse=True)

            # Apply pagination
            paginator = self.pagination_class()
            paginated_jobs = paginator.paginate_queryset(completed_jobs_list, request)

            return paginator.get_paginated_response(paginated_jobs)

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _build_completed_job_data(self, job, user, role):
        """Build completed job data for a specific role"""

        # Map completed role to its stage label
        def _stage_from_role(r):
            mapping = {
                "first_reviewer": "Reviewer 1",
                "translator": "Translator",
                "reviewer2": "Reviewer 2",
                "arbitrator": "Arbitrator",
            }
            return mapping.get(r)

        # Get basic job info
        job_data = {
            "job_id": job.id,
            "project_name": (
                getattr(job.project, "project_name", None)
                if hasattr(job, "project") and job.project
                else None
            ),
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "source_language": (
                getattr(job.source_language, "code", None)
                if hasattr(job, "source_language") and job.source_language
                else None
            ),
            "target_language": (
                getattr(job.target_language, "code", None)
                if hasattr(job, "target_language") and job.target_language
                else None
            ),
            # Stage should reflect the user's completed assignment, not the job's current stage
            "stage": _stage_from_role(role),
            "completed_role": role,
            "stage_status": "completed",
        }

        # Get role-specific completion details
        if role == "first_reviewer":
            job_data.update(self._get_first_reviewer_completion_details(job))
        elif role == "translator":
            job_data.update(self._get_translator_completion_details(job))
        elif role == "reviewer2":
            job_data.update(self._get_reviewer2_completion_details(job))
        elif role == "arbitrator":
            job_data.update(self._get_arbitrator_completion_details(job))

        return job_data

    def _get_first_reviewer_completion_details(self, job):
        """Get completion details for first reviewer role"""
        ai_segments = AIProcessingResult.objects.filter(
            job=job, processing_status="completed"
        ).count()
        first_reviews = FirstReview.objects.filter(job=job)

        actions = first_reviews.values("action").annotate(count=Count("action"))
        action_counts = {item["action"]: item["count"] for item in actions}

        # Get latest completion timestamp
        latest_review = first_reviews.order_by("-reviewed_at").first()
        completed_at = (
            latest_review.reviewed_at.isoformat()
            if latest_review and latest_review.reviewed_at
            else None
        )

        return {
            "work_completed": {
                "total_segments": ai_segments,
                "segments_processed": first_reviews.exclude(action="pending").count(),
                "completion_rate": (
                    round(
                        (
                            first_reviews.exclude(action="pending").count()
                            / ai_segments
                            * 100
                        ),
                        1,
                    )
                    if ai_segments > 0
                    else 0.0
                ),
            },
            "completion_details": {
                "actions_taken": {
                    "accept": action_counts.get("accept", 0),
                    "edit": action_counts.get("edit", 0),
                    "reject": action_counts.get("reject", 0),
                },
                "completed_at": completed_at,
            },
        }

    def _get_translator_completion_details(self, job):
        """Get completion details for translator role"""
        accepted_by_first_reviewer = FirstReview.objects.filter(
            job=job, action__in=["accept", "edit"]
        ).count()
        translations = Translation.objects.filter(job=job)

        actions = translations.values("action").annotate(count=Count("action"))
        action_counts = {item["action"]: item["count"] for item in actions}

        # Get latest completion timestamp
        latest_translation = translations.order_by("-updated_at").first()
        completed_at = (
            latest_translation.updated_at.isoformat() if latest_translation else None
        )

        return {
            "work_completed": {
                "total_segments": accepted_by_first_reviewer,
                "segments_processed": translations.exclude(action="pending").count(),
                "completion_rate": (
                    round(
                        (
                            translations.exclude(action="pending").count()
                            / accepted_by_first_reviewer
                            * 100
                        ),
                        1,
                    )
                    if accepted_by_first_reviewer > 0
                    else 0.0
                ),
            },
            "completion_details": {
                "actions_taken": {
                    "accept": action_counts.get("accept", 0),
                    "reject": action_counts.get("reject", 0),
                },
                "completed_at": completed_at,
            },
        }

    def _get_reviewer2_completion_details(self, job):
        """Get completion details for reviewer2 role"""
        rejected_by_translator = Translation.objects.filter(
            job=job, action="reject"
        ).count()
        reviewer2s = Reviewer2.objects.filter(job=job)

        actions = reviewer2s.values("action").annotate(count=Count("action"))
        action_counts = {item["action"]: item["count"] for item in actions}

        # Get latest completion timestamp
        latest_review = reviewer2s.order_by("-updated_at").first()
        completed_at = latest_review.updated_at.isoformat() if latest_review else None

        return {
            "work_completed": {
                "total_segments": rejected_by_translator,
                "segments_processed": reviewer2s.exclude(action="pending").count(),
                "completion_rate": (
                    round(
                        (
                            reviewer2s.exclude(action="pending").count()
                            / rejected_by_translator
                            * 100
                        ),
                        1,
                    )
                    if rejected_by_translator > 0
                    else 0.0
                ),
            },
            "completion_details": {
                "actions_taken": {
                    "accept": action_counts.get("accept", 0),
                    "edit": action_counts.get("edit", 0),
                    "reject": action_counts.get("reject", 0),
                },
                "completed_at": completed_at,
            },
        }

    def _get_arbitrator_completion_details(self, job):
        """Get completion details for arbitrator role"""
        rejected_by_reviewer2 = sum(
            1 for r in Reviewer2.objects.filter(
                job=job, action__in=["edit", "reject"]
            ).select_related('translation', 'translation__first_review')
            if _reviewer2_eligible_for_arbitrator(r)
        )
        arbitrators = Arbitrator.objects.filter(job=job)

        actions = arbitrators.values("action").annotate(count=Count("action"))
        action_counts = {item["action"]: item["count"] for item in actions}

        # Get latest completion timestamp
        latest_arbitration = arbitrators.order_by("-updated_at").first()
        completed_at = (
            latest_arbitration.updated_at.isoformat() if latest_arbitration else None
        )

        return {
            "work_completed": {
                "total_segments": rejected_by_reviewer2,
                "segments_processed": arbitrators.exclude(action="pending").count(),
                "completion_rate": (
                    round(
                        (
                            arbitrators.exclude(action="pending").count()
                            / rejected_by_reviewer2
                            * 100
                        ),
                        1,
                    )
                    if rejected_by_reviewer2 > 0
                    else 0.0
                ),
            },
            "completion_details": {
                "actions_taken": {
                    "accept": action_counts.get("accept", 0),
                    "edit": action_counts.get("edit", 0),
                    "reject": action_counts.get("reject", 0),
                },
                "completed_at": completed_at,
            },
        }


class FailedAIProcessingPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class FailedAIProcessingListAPIView(APIView):
    """
    API view to list all failed AI processing records with filtering and pagination
    """

    permission_classes = [IsAuthenticated]
    pagination_class = FailedAIProcessingPagination

    @swagger_auto_schema(
        operation_summary="List Failed AI Processing Records",
        operation_description="""
        **Get Failed AI Processing Records**
       
        Returns a paginated list of failed AI processing attempts for tracking and analysis.
       
        **Features:**
        - Pagination support
        - Filter by job ID
        - Filter by failure type
        - Filter by retry status
        - Ordered by most recent failures first
       
        **Use Cases:**
        - Monitor AI processing failures
        - Analyze failure patterns
        - Track retry attempts
        - Debug processing issues
       
        **Query Parameters:**
        - `page`: Page number (default: 1)
        - `page_size`: Items per page (default: 20, max: 100)
        - `job_id`: Filter by specific job ID
        - `failure_type`: Filter by failure type
        - `is_retried`: Filter by retry status (true/false)
        """,
        tags=["Failed AI Processing"],
        manual_parameters=[
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination",
                type=openapi.TYPE_INTEGER,
                default=1,
                example=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of items per page (max: 100)",
                type=openapi.TYPE_INTEGER,
                default=20,
                example=20,
            ),
            openapi.Parameter(
                "job_id",
                openapi.IN_QUERY,
                description="Filter by job ID",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=102,
            ),
            openapi.Parameter(
                "failure_type",
                openapi.IN_QUERY,
                description="Filter by failure type",
                type=openapi.TYPE_STRING,
                required=False,
                enum=[
                    "celery_error",
                    "sigsegv",
                    "timeout",
                    "model_error",
                    "missing_model",
                    "data_error",
                    "unknown",
                ],
                example="sigsegv",
            ),
            openapi.Parameter(
                "is_retried",
                openapi.IN_QUERY,
                description="Filter by retry status",
                type=openapi.TYPE_BOOLEAN,
                required=False,
                example=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Failed AI processing records retrieved successfully",
                examples={
                    "application/json": {
                        "count": 25,
                        "next": "http://api.example.com/api/lqa/failed-ai-processing/?page=2",
                        "previous": None,
                        "results": [
                            {
                                "id": 1,
                                "job_id": 117,
                                "job_name": "Agilent - Copy",
                                "project_name": "EN to FR",
                                "failure_type": "sigsegv",
                                "failure_type_display": "Segmentation Fault",
                                "error_message": "Worker exited prematurely: signal 11 (SIGSEGV)",
                                "celery_task_id": "abc-123-def",
                                "segments_total": 150,
                                "segments_processed": 75,
                                "segments_failed": 0,
                                "processing_duration": 15.5,
                                "retry_count": 1,
                                "is_retried": True,
                                "retry_succeeded": False,
                                "failed_at": "2025-10-03T14:48:39.135942Z",
                                "retried_at": "2025-10-03T15:01:32.207676Z",
                                "system_info": {},
                            }
                        ],
                    }
                },
            ),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def get(self, request):
        """
        Get paginated list of failed AI processing records
        """
        try:
            # Base queryset
            queryset = FailedAIProcessing.objects.select_related(
                "job", "job__project"
            ).all()

            # Filter by job_id if provided
            job_id = request.query_params.get("job_id")
            if job_id:
                queryset = queryset.filter(job_id=job_id)

            # Filter by failure_type if provided
            failure_type = request.query_params.get("failure_type")
            if failure_type:
                queryset = queryset.filter(failure_type=failure_type)

            # Filter by is_retried if provided
            is_retried = request.query_params.get("is_retried")
            if is_retried is not None:
                is_retried_bool = is_retried.lower() == "true"
                queryset = queryset.filter(is_retried=is_retried_bool)

            # Paginate results
            paginator = self.pagination_class()
            paginated_queryset = paginator.paginate_queryset(queryset, request)

            # Serialize
            serializer = FailedAIProcessingSerializer(paginated_queryset, many=True)

            # Return paginated response
            return paginator.get_paginated_response(serializer.data)

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "error": f"Failed to retrieve failed AI processing records: {str(e)}",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class FailedAIProcessingDetailAPIView(APIView):
    """
    API view to get all failed AI processing records for a specific job
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Failed AI Processing Records by Job ID",
        operation_description="""
        **Get All Failed AI Processing Records for a Specific Job**
       
        Returns all failed AI processing attempts for a given job, ordered by most recent first.
       
        **Response includes:**
        - All failure records for the job
        - Full error messages and stack traces
        - Segment processing statistics
        - Retry information
        - System information (if available)
        - Associated project details
       
        **Use Cases:**
        - View complete failure history for a job
        - Debug recurring failures
        - Track retry attempts for a job
        - Analyze job-specific error patterns
        """,
        tags=["Failed AI Processing"],
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="Job ID to get failure records for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            )
        ],
        responses={
            200: openapi.Response(
                description="Failed AI processing records retrieved successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "job_id": 102,
                        "total_failures": 3,
                        "data": [
                            {
                                "id": 3,
                                "job_id": 102,
                                "job_name": "Sample Job",
                                "project_name": "Sample Project",
                                "failure_type": "sigsegv",
                                "failure_type_display": "Segmentation Fault",
                                "error_message": "Worker exited prematurely: signal 11 (SIGSEGV)",
                                "segments_total": 150,
                                "segments_processed": 75,
                                "retry_count": 1,
                                "is_retried": True,
                                "failed_at": "2025-10-08T06:25:21Z",
                            }
                        ],
                    }
                },
            ),
            404: openapi.Response(description="Job not found"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def get(self, request, job_id):
        """
        Get all failed AI processing records for a specific job
        """
        try:
            # Check if job exists
            from apps.jobs.models import Job

            try:
                job = Job.objects.get(id=job_id)
            except Job.DoesNotExist:
                return Response(
                    {"success": False, "error": f"Job with ID {job_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get all failure records for this job
            records = (
                FailedAIProcessing.objects.filter(job_id=job_id)
                .select_related("job", "job__project")
                .order_by("-failed_at")
            )

            # Serialize and return
            serializer = FailedAIProcessingSerializer(records, many=True)

            return Response(
                {
                    "success": True,
                    "job_id": job_id,
                    "total_failures": records.count(),
                    "data": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {
                    "success": False,
                    "error": f"Failed to retrieve failed AI processing records: {str(e)}",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class FailedAIProcessingStatsAPIView(APIView):
    """
    API view to get statistics about failed AI processing
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Failed AI Processing Statistics",
        operation_description="""
        **Get Statistics about Failed AI Processing**
       
        Returns aggregated statistics about AI processing failures.
       
        **Statistics include:**
        - Total failures
        - Failures by type
        - Retry statistics
        - Recent failures (last 24 hours)
        - Most common error patterns
        """,
        tags=["Failed AI Processing"],
        responses={
            200: openapi.Response(
                description="Statistics retrieved successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "data": {
                            "total_failures": 25,
                            "failures_last_24h": 5,
                            "total_retried": 15,
                            "retry_success_rate": 60.0,
                            "failures_by_type": {
                                "sigsegv": 12,
                                "timeout": 5,
                                "model_error": 3,
                                "celery_error": 3,
                                "missing_model": 2,
                            },
                            "average_processing_duration": 12.5,
                            "total_segments_lost": 1250,
                        },
                    }
                },
            ),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def get(self, request):
        """
        Get statistics about failed AI processing
        """
        try:
            from datetime import timedelta

            from django.db.models import Avg, Count, Sum
            from django.utils import timezone

            # Get all failures
            all_failures = FailedAIProcessing.objects.all()
            total_failures = all_failures.count()

            # Failures in last 24 hours
            yesterday = timezone.now() - timedelta(hours=24)
            failures_last_24h = all_failures.filter(failed_at__gte=yesterday).count()

            # Retry statistics
            total_retried = all_failures.filter(is_retried=True).count()
            retry_succeeded = all_failures.filter(retry_succeeded=True).count()
            retry_success_rate = (
                (retry_succeeded / total_retried * 100) if total_retried > 0 else 0
            )

            # Failures by type
            failures_by_type = dict(
                all_failures.values("failure_type")
                .annotate(count=Count("id"))
                .values_list("failure_type", "count")
            )

            # Average processing duration
            avg_duration = (
                all_failures.aggregate(avg=Avg("processing_duration"))["avg"] or 0
            )

            # Total segments lost (segments processed but failed)
            total_segments_lost = (
                all_failures.aggregate(total=Sum("segments_processed"))["total"] or 0
            )

            return Response(
                {
                    "success": True,
                    "data": {
                        "total_failures": total_failures,
                        "failures_last_24h": failures_last_24h,
                        "total_retried": total_retried,
                        "retry_success_rate": round(retry_success_rate, 1),
                        "failures_by_type": failures_by_type,
                        "average_processing_duration": round(avg_duration, 1),
                        "total_segments_lost": total_segments_lost,
                    },
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"success": False, "error": f"Failed to retrieve statistics: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class FileDownloadAPIView(APIView):
    """
    API view for downloading files uploaded via /lqa/file-upload/
    Supports downloading original files and AI-processed files with multiple file types
    """

    permission_classes = [LQAAuthenticatedPermission]

    @swagger_auto_schema(
        operation_summary="Download job file",
        operation_description="""
        Download files associated with a job. The job must have a file_upload linked to it.
       
        **File Types:**
        - `original`: Download the original uploaded file (default)
        - `ai_processed`: Download file with AI processing results applied to target column
        - `first_review_processed`: Download file with First Reviewer decisions applied to target column
        - `translator_processed`: Download file with only accepted segments from First Review (for translator)
        - `reviewer2_processed`: Download file with Reviewer2 decisions applied (fallback: Reviewer2 → First Review → AI)
        - `arbitrator_processed`: Download file with Arbitrator decisions applied (fallback: Arbitrator → Reviewer2 → First Review → AI)
       
        **Access Control:**
        - Users can download files from jobs they are assigned to (reviewer/translator/arbitrator)
        - PM/Admin/Staff can download files from any job
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to download file from",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "file_type",
                openapi.IN_QUERY,
                description="Type of file to download: original (default), ai_processed, first_review_processed, translator_processed, reviewer2_processed, or arbitrator_processed",
                type=openapi.TYPE_STRING,
                enum=[
                    "original",
                    "ai_processed",
                    "first_review_processed",
                    "translator_processed",
                    "reviewer2_processed",
                    "arbitrator_processed",
                ],
                default="original",
                required=False,
            ),
        ],
        tags=["File Download"],
        responses={
            200: openapi.Response(
                description="File downloaded successfully",
                schema=openapi.Schema(type=openapi.TYPE_FILE),
            ),
            403: openapi.Response(
                description="Access denied - not assigned to this job"
            ),
            404: openapi.Response(description="Job or file not found"),
            400: openapi.Response(
                description="Invalid file type or file not available"
            ),
        },
    )
    def get(self, request, job_id):
        """Download file associated with the job"""
        try:
            # Get the job
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Check permissions - user must be assigned to the job or be PM/admin/staff
            user = request.user
            is_pm_admin = (
                getattr(user, "is_superuser", False)
                or getattr(user, "is_staff", False)
                or (
                    getattr(user, "is_admin", lambda: False)()
                    if callable(getattr(user, "is_admin", None))
                    else getattr(user, "is_admin", False)
                )
                or (
                    getattr(user, "is_project_manager", lambda: False)()
                    if callable(getattr(user, "is_project_manager", None))
                    else getattr(user, "is_project_manager", False)
                )
            )

            # Check if user is assigned to this job
            user_assigned = (
                job.reviewer_id == user.id
                or job.translator_id == user.id
                or job.arbitrator_id == user.id
            )

            if not is_pm_admin and not user_assigned:
                return Response(
                    {"error": "Access denied. You are not assigned to this job."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Get file type parameter
            file_type = request.query_params.get("file_type", "original").lower()
            if file_type not in [
                "original",
                "ai_processed",
                "first_review_processed",
                "translator_processed",
                "reviewer2_processed",
                "arbitrator_processed",
            ]:
                return Response(
                    {
                        "error": 'Invalid file_type. Must be "original", "ai_processed", "first_review_processed", "translator_processed", "reviewer2_processed", or "arbitrator_processed"'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get the file upload associated with the job
            if not job.file_upload:
                return Response(
                    {"error": "No file upload associated with this job"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            file_upload = job.file_upload

            # Get the appropriate file based on file_type
            if file_type == "original":
                if not file_upload.file_source:
                    return Response(
                        {"error": "Original file not available"},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                file_field = file_upload.file_source
                filename = file_upload.file_name
            elif file_type == "ai_processed":
                # Create AI-processed file dynamically
                return self._create_ai_processed_file(job, file_upload)
            elif file_type == "first_review_processed":
                # Create First Review processed file dynamically
                return self._create_first_review_processed_file(job, file_upload)
            elif file_type == "translator_processed":
                # Create Translator processed file (only accepted segments)
                return self._create_translator_processed_file(job, file_upload)
            elif file_type == "reviewer2_processed":
                # Create Reviewer2 processed file with fallback logic
                return self._create_reviewer2_processed_file(job, file_upload)
            elif file_type == "arbitrator_processed":
                # Create Arbitrator processed file with fallback logic
                return self._create_arbitrator_processed_file(job, file_upload)

            # Check if file exists in storage
            if not default_storage.exists(file_field.name):
                return Response(
                    {"error": "File not found in storage"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Open and read the file
            try:
                file_content = default_storage.open(file_field.name, "rb").read()
            except Exception as e:
                return Response(
                    {"error": f"Error reading file: {str(e)}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            # Determine content type
            content_type, _ = mimetypes.guess_type(filename)
            if not content_type:
                content_type = "application/octet-stream"

            # Create HTTP response with file content
            response = HttpResponse(file_content, content_type=content_type)
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            response["Content-Length"] = len(file_content)
            response["X-File-Extension"] = Path(filename).suffix.lower()
            response["Access-Control-Expose-Headers"] = "X-File-Extension, Content-Disposition"

            return response

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _parse_file_to_dataframe(self, file_path: str, file_ext: str) -> pd.DataFrame:
        """
        Parse a file into a pandas DataFrame based on file extension.
        Supports Excel, CSV, TSV, and XLIFF formats.
       
        Args:
            file_path: Path to the file to parse
            file_ext: File extension (e.g., '.xlsx', '.xliff')
           
        Returns:
            pandas DataFrame with parsed data
           
        Raises:
            ValueError: If file type is not supported
            Exception: If parsing fails
        """
        file_ext_lower = file_ext.lower()
       
        if file_ext_lower in [".csv"]:
            return pd.read_csv(file_path)
        elif file_ext_lower in [".tsv"]:
            return pd.read_csv(file_path, delimiter="\t")
        elif file_ext_lower in [".xlsx", ".xls"]:
            return pd.read_excel(file_path)
        elif file_ext_lower in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
            # Map file extension to file type
            file_type_map = {
                ".xliff": "xliff",
                ".xlf": "xliff",
                ".mqxliff": "mqxliff",
                ".sdlxliff": "sdlxliff",
                ".mxliff": "mxliff",
                ".xtmxliff": "xtmxliff",
            }
            file_type = file_type_map.get(file_ext_lower)
            if not file_type:
                raise ValueError(f"Unsupported XLIFF extension: {file_ext_lower}")
           
            # Get the appropriate parser
            parse_file, _, _ = FileParserService.get_file_processor(file_type)
            return parse_file(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_ext_lower}")

    def _create_ai_processed_file(self, job, file_upload):
        """Create a file with AI processing results applied to target column"""
        try:
            # Check if original file exists
            if not file_upload.file_source:
                return Response(
                    {"error": "Original file not available for AI processing"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if file exists in storage
            if not default_storage.exists(file_upload.file_source.name):
                return Response(
                    {"error": "Original file not found in storage"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get AI processing results for this job
            ai_results = AIProcessingResult.objects.filter(
                job=job, processing_status="completed"
            ).order_by("segment_order")

            if not ai_results.exists():
                return Response(
                    {"error": "No AI processing results found for this job"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get file extension to determine file type
            file_ext = Path(file_upload.file_name).suffix.lower()

            # Create temporary files for processing
            with tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_input, tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_output:

                # Copy original file to temp input
                with default_storage.open(
                    file_upload.file_source.name, "rb"
                ) as original_file:
                    temp_input.write(original_file.read())
                    temp_input.flush()
                    temp_input.close()

                # Parse the original file based on file type
                try:
                    df = self._parse_file_to_dataframe(temp_input.name, file_ext)
                   
                    if df is None or df.empty:
                        return Response(
                            {"error": "Could not parse original file"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        )
                except ValueError as e:
                    return Response(
                        {
                            "error": f"AI processing not supported for file type: {file_ext}. {str(e)}"
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                except Exception as e:
                    return Response(
                        {"error": f"Error parsing original file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Get AI processing results
                ai_results_dict = {}
                for result in ai_results:
                    # Use edited_target if available and not None/empty, otherwise keep original
                    new_target = (
                        result.edited_target
                        if result.edited_target
                        else result.original_target
                    )
                    if new_target:  # Only include if we have valid content
                        ai_results_dict[result.segment_order] = new_target

                # Update target column with AI results
                target_col = job.target_column or "Target"

                # Check if target column exists in the dataframe
                if target_col not in df.columns:
                    # Try common target column names
                    target_candidates = [
                        "Target",
                        "target",
                        "target_text",
                        "Target Text",
                    ]
                    target_col = next(
                        (col for col in target_candidates if col in df.columns), None
                    )

                    if not target_col:
                        return Response(
                            {
                                "error": f"Target column not found. Available columns: {list(df.columns)}"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                # Apply AI results to target column
                # Use row index as segment order (1-based) or look for segment_order column
                if "segment_order" in df.columns:
                    # Use segment_order column if available
                    for idx, row in df.iterrows():
                        segment_order = row.get("segment_order")
                        if segment_order in ai_results_dict:
                            df.at[idx, target_col] = ai_results_dict[segment_order]
                else:
                    # Use row index as segment order (1-based)
                    for idx, row in df.iterrows():
                        segment_order = (
                            idx + 1
                        )  # Convert 0-based index to 1-based segment order
                        if segment_order in ai_results_dict:
                            df.at[idx, target_col] = ai_results_dict[segment_order]

                # Write the processed file
                try:
                    if file_ext in [".csv"]:
                        df.to_csv(temp_output.name, index=False)
                    elif file_ext in [".tsv"]:
                        df.to_csv(temp_output.name, delimiter="\t", index=False)
                    elif file_ext in [".xlsx", ".xls"]:
                        df.to_excel(temp_output.name, index=False)
                    elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                        # For XLIFF files, use the processor's insert_updated_targets
                        # which modifies the XML tree and writes to output
                        xliff_type_map = {
                            ".xliff": "xliff",
                            ".xlf": "xliff",
                            ".mqxliff": "mqxliff",
                            ".sdlxliff": "sdlxliff",
                            ".mxliff": "mxliff",
                            ".xtmxliff": "xtmxliff",
                        }
                        xliff_type = xliff_type_map.get(file_ext)
                        _, _, insert_updated_targets = FileParserService.get_file_processor(xliff_type)
                        # Ensure AI results are in 'Original Target' column for insert_updated_targets
                        if target_col != "Original Target" and "Original Target" in df.columns:
                            df["Original Target"] = df[target_col]
                        insert_updated_targets(temp_input.name, temp_output.name, df)
                except Exception as e:
                    return Response(
                        {"error": f"Error creating AI-processed file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Read the processed file content
                try:
                    with open(temp_output.name, "rb") as processed_file:
                        file_content = processed_file.read()
                except Exception as e:
                    return Response(
                        {"error": f"Error reading processed file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )
                finally:
                    # Clean up temp files
                    for tmp in (temp_input.name, temp_output.name):
                        try:
                            os.unlink(tmp)
                        except:
                            pass

                # Determine content type
                content_type, _ = mimetypes.guess_type(file_upload.file_name)
                if not content_type:
                    content_type = "application/octet-stream"

                # Create filename for AI-processed file
                name_parts = (
                    Path(file_upload.file_name).stem,
                    Path(file_upload.file_name).suffix,
                )
                ai_filename = f"{name_parts[0]}_ai_processed{name_parts[1]}"

                # Create HTTP response with file content
                response = HttpResponse(file_content, content_type=content_type)
                response["Content-Disposition"] = (
                    f'attachment; filename="{ai_filename}"'
                )
                response["Content-Length"] = len(file_content)
                response["X-File-Extension"] = file_ext
                response["Access-Control-Expose-Headers"] = "X-File-Extension, Content-Disposition"

                return response

        except Exception as e:
            return Response(
                {
                    "error": f"Internal server error creating AI-processed file: {str(e)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _create_first_review_processed_file(self, job, file_upload):
        """Create a file with First Review decisions applied to target column"""
        try:
            # Check if original file exists
            if not file_upload.file_source:
                return Response(
                    {
                        "error": "Original file not available for First Review processing"
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if file exists in storage
            if not default_storage.exists(file_upload.file_source.name):
                return Response(
                    {"error": "Original file not found in storage"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get First Review results for this job
            first_reviews = (
                FirstReview.objects.filter(job=job)
                .select_related("ai_processing_result")
                .order_by("segment_order")
            )

            # If no First Review records exist, fall back to AI processing results
            if not first_reviews.exists():
                # Check if AI processing results exist
                ai_results = AIProcessingResult.objects.filter(
                    job=job, processing_status="completed"
                ).order_by("segment_order")

                if not ai_results.exists():
                    return Response(
                        {
                            "error": "No First Review or AI processing results found for this job"
                        },
                        status=status.HTTP_404_NOT_FOUND,
                    )

                # Use AI results as fallback
                first_reviews = ai_results
                use_ai_fallback = True
            else:
                use_ai_fallback = False

            # Get file extension to determine file type
            file_ext = Path(file_upload.file_name).suffix.lower()

            # Create temporary files for processing
            with tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_input, tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_output:

                # Copy original file to temp input
                with default_storage.open(
                    file_upload.file_source.name, "rb"
                ) as original_file:
                    temp_input.write(original_file.read())
                    temp_input.flush()
                    temp_input.close()

                # Parse the original file based on file type
                try:
                    df = self._parse_file_to_dataframe(temp_input.name, file_ext)
                   
                    if df is None or df.empty:
                        return Response(
                            {"error": "Could not parse original file"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        )
                except Exception as e:
                    return Response(
                        {"error": f"Error parsing original file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Get First Review processing results
                first_review_dict = {}
                for review in first_reviews:
                    segment_order = review.segment_order

                    if use_ai_fallback:
                        # When using AI fallback, use AI's final target
                        if hasattr(review, "edited_target") and hasattr(
                            review, "original_target"
                        ):
                            new_target = review.edited_target or review.original_target
                        else:
                            new_target = None
                    else:
                        # Normal First Review processing
                        if review.action == "accept":
                            # Use AI's final target (edited_target or original_target)
                            if review.ai_processing_result:
                                new_target = (
                                    review.ai_processing_result.edited_target
                                    or review.ai_processing_result.original_target
                                )
                            else:
                                new_target = None
                        elif review.action == "edit":
                            # Use First Reviewer's edited target
                            new_target = review.edited_target
                        else:  # reject or pending
                            # Keep original target (don't update)
                            new_target = None

                    if new_target:  # Only include if we have valid content to replace
                        first_review_dict[segment_order] = new_target

                # Update target column with First Review results
                target_col = job.target_column or "Target"

                # Check if target column exists in the dataframe
                if target_col not in df.columns:
                    # Try common target column names
                    target_candidates = [
                        "Target",
                        "target",
                        "target_text",
                        "Target Text",
                    ]
                    target_col = next(
                        (col for col in target_candidates if col in df.columns), None
                    )

                    if not target_col:
                        return Response(
                            {
                                "error": f"Target column not found. Available columns: {list(df.columns)}"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                # Apply First Review results to target column
                # Use row index as segment order (1-based) or look for segment_order column
                if "segment_order" in df.columns:
                    # Use segment_order column if available
                    for idx, row in df.iterrows():
                        segment_order = row.get("segment_order")
                        if segment_order in first_review_dict:
                            df.at[idx, target_col] = first_review_dict[segment_order]
                else:
                    # Use row index as segment order (1-based)
                    for idx, row in df.iterrows():
                        segment_order = (
                            idx + 1
                        )  # Convert 0-based index to 1-based segment order
                        if segment_order in first_review_dict:
                            df.at[idx, target_col] = first_review_dict[segment_order]

                # Write the processed file
                try:
                    if file_ext in [".csv"]:
                        df.to_csv(temp_output.name, index=False)
                    elif file_ext in [".tsv"]:
                        df.to_csv(temp_output.name, delimiter="\t", index=False)
                    elif file_ext in [".xlsx", ".xls"]:
                        df.to_excel(temp_output.name, index=False)
                    elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                        xliff_type_map = {
                            ".xliff": "xliff",
                            ".xlf": "xliff",
                            ".mqxliff": "mqxliff",
                            ".sdlxliff": "sdlxliff",
                            ".mxliff": "mxliff",
                            ".xtmxliff": "xtmxliff",
                        }
                        xliff_type = xliff_type_map.get(file_ext)
                        _, _, insert_updated_targets = FileParserService.get_file_processor(xliff_type)
                        if target_col != "Original Target" and "Original Target" in df.columns:
                            df["Original Target"] = df[target_col]
                        insert_updated_targets(temp_input.name, temp_output.name, df)
                except Exception as e:
                    return Response(
                        {
                            "error": f"Error creating First Review processed file: {str(e)}"
                        },
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Read the processed file content
                try:
                    with open(temp_output.name, "rb") as processed_file:
                        file_content = processed_file.read()
                except Exception as e:
                    return Response(
                        {"error": f"Error reading processed file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )
                finally:
                    # Clean up temp files
                    for tmp in (temp_input.name, temp_output.name):
                        try:
                            os.unlink(tmp)
                        except:
                            pass

                # Determine content type
                content_type, _ = mimetypes.guess_type(file_upload.file_name)
                if not content_type:
                    content_type = "application/octet-stream"

                # Create filename for First Review processed file
                name_parts = (
                    Path(file_upload.file_name).stem,
                    Path(file_upload.file_name).suffix,
                )
                if use_ai_fallback:
                    fr_filename = f"{name_parts[0]}_first_review_processed_ai_fallback{name_parts[1]}"
                else:
                    fr_filename = (
                        f"{name_parts[0]}_first_review_processed{name_parts[1]}"
                    )

                # Create HTTP response with file content
                response = HttpResponse(file_content, content_type=content_type)
                response["Content-Disposition"] = (
                    f'attachment; filename="{fr_filename}"'
                )
                response["Content-Length"] = len(file_content)
                response["X-File-Extension"] = file_ext
                response["Access-Control-Expose-Headers"] = "X-File-Extension, Content-Disposition"

                return response

        except Exception as e:
            return Response(
                {
                    "error": f"Internal server error creating First Review processed file: {str(e)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _create_translator_processed_file(self, job, file_upload):
        """Create a file with only accepted segments from First Review (for translator)"""
        try:
            # Check if original file exists
            if not file_upload.file_source:
                return Response(
                    {"error": "Original file not available for Translator processing"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if file exists in storage
            if not default_storage.exists(file_upload.file_source.name):
                return Response(
                    {"error": "Original file not found in storage"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get Translation results for this job (only accepted by translator)
            accepted_translations = (
                Translation.objects.filter(
                    job=job,
                    action="accept",  # Only include segments accepted by translator
                )
                .select_related("first_review", "first_review__ai_processing_result")
                .order_by("segment_order")
            )

            if not accepted_translations.exists():
                # Fallback chain: First Review → AI
                use_tr_fallback = True
                # Try First Review
                first_reviews = (
                    FirstReview.objects.filter(job=job)
                    .select_related("ai_processing_result")
                    .order_by("segment_order")
                )

                if not first_reviews.exists():
                    # Try AI results
                    ai_results = AIProcessingResult.objects.filter(
                        job=job, processing_status="completed"
                    ).order_by("segment_order")
                    if not ai_results.exists():
                        return Response(
                            {
                                "error": "No Translation, First Review or AI results found for this job"
                            },
                            status=status.HTTP_404_NOT_FOUND,
                        )
                    # Use AI results iterable in place of translations
                    accepted_translations = ai_results
                    tr_fallback_source = "ai"
                else:
                    accepted_translations = first_reviews
                    tr_fallback_source = "first_review"
            else:
                use_tr_fallback = False

            # Get file extension to determine file type
            file_ext = Path(file_upload.file_name).suffix.lower()

            # Create temporary files for processing
            with tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_input, tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_output:

                # Copy original file to temp input
                with default_storage.open(
                    file_upload.file_source.name, "rb"
                ) as original_file:
                    temp_input.write(original_file.read())
                    temp_input.flush()
                    temp_input.close()

                # Parse the original file based on file type
                try:
                    df = self._parse_file_to_dataframe(temp_input.name, file_ext)
                   
                    if df is None or df.empty:
                        return Response(
                            {"error": "Could not parse original file"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        )
                except Exception as e:
                    return Response(
                        {"error": f"Error parsing original file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Get accepted segments from Translation and their First Review results
                accepted_segments = set()
                segment_targets = {}

                for translation in accepted_translations:
                    segment_order = translation.segment_order
                    accepted_segments.add(segment_order)

                    if use_tr_fallback:
                        # Using fallback sources
                        if tr_fallback_source == "first_review":
                            fr = translation  # actually a FirstReview
                            if fr.action == "edit" and fr.edited_target:
                                target_value = fr.edited_target
                            elif fr.action == "accept" and fr.ai_processing_result:
                                target_value = (
                                    fr.ai_processing_result.edited_target
                                    or fr.ai_processing_result.original_target
                                )
                            else:
                                target_value = None
                        else:  # ai
                            ai = translation  # actually an AIProcessingResult
                            target_value = getattr(
                                ai, "edited_target", None
                            ) or getattr(ai, "original_target", None)
                    else:
                        # Normal translator (accepted) processing via First Review
                        first_review = translation.first_review
                        if first_review.action == "accept":
                            # Use AI's final target (edited_target or original_target)
                            if first_review.ai_processing_result:
                                target_value = (
                                    first_review.ai_processing_result.edited_target
                                    or first_review.ai_processing_result.original_target
                                )
                            else:
                                target_value = None
                        elif first_review.action == "edit":
                            # Use First Reviewer's edited target
                            target_value = first_review.edited_target
                        else:  # reject or pending
                            target_value = None

                    if target_value:
                        segment_targets[segment_order] = target_value

                # Update target column for ALL segments
                target_col = job.target_column or "Target"

                # Check if target column exists in the dataframe
                if target_col not in df.columns:
                    # Try common target column names
                    target_candidates = [
                        "Target",
                        "target",
                        "target_text",
                        "Target Text",
                    ]
                    target_col = next(
                        (col for col in target_candidates if col in df.columns), None
                    )

                    if not target_col:
                        return Response(
                            {
                                "error": f"Target column not found. Available columns: {list(df.columns)}"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                # Update target column for ALL segments in DataFrame
                # Accepted segments get First Review results, others keep original data

                if "segment_order" in df.columns:
                    # Use segment_order column if available
                    for idx, row in df.iterrows():
                        segment_order = row.get("segment_order")
                        if segment_order in segment_targets:
                            # Update with First Review result (for accepted segments)
                            df.at[idx, target_col] = segment_targets[segment_order]
                        # If segment not accepted by translator, keep original value
                else:
                    # Use row index as segment order (1-based)
                    for idx, row in df.iterrows():
                        segment_order = (
                            idx + 1
                        )  # Convert 0-based index to 1-based segment order
                        if segment_order in segment_targets:
                            # Update with First Review result (for accepted segments)
                            df.at[idx, target_col] = segment_targets[segment_order]
                        # If segment not accepted by translator, keep original value

                # Write the processed file
                try:
                    if file_ext in [".csv"]:
                        df.to_csv(temp_output.name, index=False)
                    elif file_ext in [".tsv"]:
                        df.to_csv(temp_output.name, delimiter="\t", index=False)
                    elif file_ext in [".xlsx", ".xls"]:
                        df.to_excel(temp_output.name, index=False)
                    elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                        xliff_type_map = {
                            ".xliff": "xliff",
                            ".xlf": "xliff",
                            ".mqxliff": "mqxliff",
                            ".sdlxliff": "sdlxliff",
                            ".mxliff": "mxliff",
                            ".xtmxliff": "xtmxliff",
                        }
                        xliff_type = xliff_type_map.get(file_ext)
                        _, _, insert_updated_targets = FileParserService.get_file_processor(xliff_type)
                        if target_col != "Original Target" and "Original Target" in df.columns:
                            df["Original Target"] = df[target_col]
                        insert_updated_targets(temp_input.name, temp_output.name, df)
                except Exception as e:
                    return Response(
                        {
                            "error": f"Error creating Translator processed file: {str(e)}"
                        },
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Read the processed file content
                try:
                    with open(temp_output.name, "rb") as processed_file:
                        file_content = processed_file.read()
                except Exception as e:
                    return Response(
                        {"error": f"Error reading processed file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )
                finally:
                    # Clean up temp files
                    for tmp in (temp_input.name, temp_output.name):
                        try:
                            os.unlink(tmp)
                        except:
                            pass

                # Determine content type
                content_type, _ = mimetypes.guess_type(file_upload.file_name)
                if not content_type:
                    content_type = "application/octet-stream"

                # Create filename for Translator processed file
                name_parts = (
                    Path(file_upload.file_name).stem,
                    Path(file_upload.file_name).suffix,
                )
                if "use_tr_fallback" in locals() and use_tr_fallback:
                    suffix = (
                        "first_review_fallback"
                        if tr_fallback_source == "first_review"
                        else "ai_fallback"
                    )
                    tr_filename = (
                        f"{name_parts[0]}_translator_processed_{suffix}{name_parts[1]}"
                    )
                else:
                    tr_filename = f"{name_parts[0]}_translator_processed{name_parts[1]}"

                # Create HTTP response with file content
                response = HttpResponse(file_content, content_type=content_type)
                response["Content-Disposition"] = (
                    f'attachment; filename="{tr_filename}"'
                )
                response["Content-Length"] = len(file_content)
                response["X-File-Extension"] = file_ext
                response["Access-Control-Expose-Headers"] = "X-File-Extension, Content-Disposition"

                return response

        except Exception as e:
            return Response(
                {
                    "error": f"Internal server error creating Translator processed file: {str(e)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _create_reviewer2_processed_file(self, job, file_upload):
        """Create a file with Reviewer2 decisions applied (fallback: Reviewer2 → First Review → AI)"""
        try:
            # Check if original file exists
            if not file_upload.file_source:
                return Response(
                    {"error": "Original file not available for Reviewer2 processing"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if file exists in storage
            if not default_storage.exists(file_upload.file_source.name):
                return Response(
                    {"error": "Original file not found in storage"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get file extension to determine file type
            file_ext = Path(file_upload.file_name).suffix.lower()

            # Create temporary files for processing
            with tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_input, tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_output:

                # Copy original file to temp input
                with default_storage.open(
                    file_upload.file_source.name, "rb"
                ) as original_file:
                    temp_input.write(original_file.read())
                    temp_input.flush()
                    temp_input.close()

                # Parse the original file based on file type
                try:
                    df = self._parse_file_to_dataframe(temp_input.name, file_ext)
                   
                    if df is None or df.empty:
                        return Response(
                            {"error": "Could not parse original file"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        )
                except Exception as e:
                    return Response(
                        {"error": f"Error parsing original file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Get ALL Reviewer2 results for this job
                reviewer2_results = (
                    Reviewer2.objects.filter(job=job)
                    .select_related(
                        "translation",
                        "translation__first_review",
                        "translation__first_review__ai_processing_result",
                    )
                    .order_by("segment_order")
                )

                use_r2_fallback = False
                r2_fallback_source = None
                if not reviewer2_results.exists():
                    # Fallback chain: First Review → AI
                    first_reviews = (
                        FirstReview.objects.filter(job=job)
                        .select_related("ai_processing_result")
                        .order_by("segment_order")
                    )
                    if first_reviews.exists():
                        reviewer2_results = first_reviews
                        use_r2_fallback = True
                        r2_fallback_source = "first_review"
                    else:
                        ai_results = AIProcessingResult.objects.filter(
                            job=job, processing_status="completed"
                        ).order_by("segment_order")
                        if ai_results.exists():
                            reviewer2_results = ai_results
                            use_r2_fallback = True
                            r2_fallback_source = "ai"
                        else:
                            return Response(
                                {
                                    "error": "No Reviewer2, First Review or AI results found for this job"
                                },
                                status=status.HTTP_404_NOT_FOUND,
                            )

                # Create mapping of segment order to target values with fallback logic
                segment_targets = {}

                for reviewer2 in reviewer2_results:
                    segment_order = reviewer2.segment_order

                    # Fallback logic: Reviewer2 → First Review → AI
                    target_value = None

                    if use_r2_fallback:
                        if r2_fallback_source == "first_review":
                            fr = reviewer2  # actually a FirstReview
                            if fr.action == "edit" and fr.edited_target:
                                target_value = fr.edited_target
                            elif fr.action == "accept" and fr.ai_processing_result:
                                target_value = (
                                    fr.ai_processing_result.edited_target
                                    or fr.ai_processing_result.original_target
                                )
                        else:  # ai
                            ai = reviewer2  # actually an AIProcessingResult
                            target_value = getattr(
                                ai, "edited_target", None
                            ) or getattr(ai, "original_target", None)
                    else:
                        if (
                            reviewer2.action in ["edit", "reject"]
                            and reviewer2.reviewer2_edited_target
                        ):
                            # Use Reviewer2's edited target if available
                            target_value = reviewer2.reviewer2_edited_target
                        elif (
                            reviewer2.translation and reviewer2.translation.first_review
                        ):
                            # Fallback to First Review result
                            first_review = reviewer2.translation.first_review
                            if (
                                first_review.action == "edit"
                                and first_review.edited_target
                            ):
                                target_value = first_review.edited_target
                            elif (
                                first_review.action == "accept"
                                and first_review.ai_processing_result
                            ):
                                # Use AI's result for accepted First Review
                                target_value = (
                                    first_review.ai_processing_result.edited_target
                                    or first_review.ai_processing_result.original_target
                                )

                    if target_value:
                        segment_targets[segment_order] = target_value

                # Update target column for ALL segments in DataFrame
                target_col = job.target_column or "Target"

                # Check if target column exists in the dataframe
                if target_col not in df.columns:
                    # Try common target column names
                    target_candidates = [
                        "Target",
                        "target",
                        "target_text",
                        "Target Text",
                    ]
                    target_col = next(
                        (col for col in target_candidates if col in df.columns), None
                    )

                    if not target_col:
                        return Response(
                            {
                                "error": f"Target column not found. Available columns: {list(df.columns)}"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                # Apply Reviewer2 results to target column for ALL segments
                if "segment_order" in df.columns:
                    # Use segment_order column if available
                    for idx, row in df.iterrows():
                        segment_order = row.get("segment_order")
                        if segment_order in segment_targets:
                            # Update with Reviewer2 result (with fallback)
                            df.at[idx, target_col] = segment_targets[segment_order]
                        # If segment not processed by Reviewer2, keep original value
                else:
                    # Use row index as segment order (1-based)
                    for idx, row in df.iterrows():
                        segment_order = (
                            idx + 1
                        )  # Convert 0-based index to 1-based segment order
                        if segment_order in segment_targets:
                            # Update with Reviewer2 result (with fallback)
                            df.at[idx, target_col] = segment_targets[segment_order]
                        # If segment not processed by Reviewer2, keep original value

                # Write the processed file
                try:
                    if file_ext in [".csv"]:
                        df.to_csv(temp_output.name, index=False)
                    elif file_ext in [".tsv"]:
                        df.to_csv(temp_output.name, delimiter="\t", index=False)
                    elif file_ext in [".xlsx", ".xls"]:
                        df.to_excel(temp_output.name, index=False)
                    elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                        xliff_type_map = {
                            ".xliff": "xliff",
                            ".xlf": "xliff",
                            ".mqxliff": "mqxliff",
                            ".sdlxliff": "sdlxliff",
                            ".mxliff": "mxliff",
                            ".xtmxliff": "xtmxliff",
                        }
                        xliff_type = xliff_type_map.get(file_ext)
                        _, _, insert_updated_targets = FileParserService.get_file_processor(xliff_type)
                        if target_col != "Original Target" and "Original Target" in df.columns:
                            df["Original Target"] = df[target_col]
                        insert_updated_targets(temp_input.name, temp_output.name, df)
                except Exception as e:
                    return Response(
                        {"error": f"Error creating Reviewer2 processed file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Read the processed file content
                try:
                    with open(temp_output.name, "rb") as processed_file:
                        file_content = processed_file.read()
                except Exception as e:
                    return Response(
                        {"error": f"Error reading processed file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )
                finally:
                    # Clean up temp files
                    for tmp in (temp_input.name, temp_output.name):
                        try:
                            os.unlink(tmp)
                        except:
                            pass

                # Determine content type
                content_type, _ = mimetypes.guess_type(file_upload.file_name)
                if not content_type:
                    content_type = "application/octet-stream"

                # Create filename for Reviewer2 processed file
                name_parts = (
                    Path(file_upload.file_name).stem,
                    Path(file_upload.file_name).suffix,
                )
                if use_r2_fallback:
                    suffix = (
                        "first_review_fallback"
                        if r2_fallback_source == "first_review"
                        else "ai_fallback"
                    )
                    r2_filename = (
                        f"{name_parts[0]}_reviewer2_processed_{suffix}{name_parts[1]}"
                    )
                else:
                    r2_filename = f"{name_parts[0]}_reviewer2_processed{name_parts[1]}"

                # Create HTTP response with file content
                response = HttpResponse(file_content, content_type=content_type)
                response["Content-Disposition"] = (
                    f'attachment; filename="{r2_filename}"'
                )
                response["Content-Length"] = len(file_content)
                response["X-File-Extension"] = file_ext
                response["Access-Control-Expose-Headers"] = "X-File-Extension, Content-Disposition"

                return response

        except Exception as e:
            return Response(
                {
                    "error": f"Internal server error creating Reviewer2 processed file: {str(e)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _create_arbitrator_processed_file(self, job, file_upload):
        """Create a file with Arbitrator decisions applied (fallback: Arbitrator → Reviewer2 → First Review → AI)"""
        try:
            # Check if original file exists
            if not file_upload.file_source:
                return Response(
                    {"error": "Original file not available for Arbitrator processing"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if file exists in storage
            if not default_storage.exists(file_upload.file_source.name):
                return Response(
                    {"error": "Original file not found in storage"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Get file extension to determine file type
            file_ext = Path(file_upload.file_name).suffix.lower()

            # Create temporary files for processing
            with tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_input, tempfile.NamedTemporaryFile(
                suffix=file_ext, delete=False
            ) as temp_output:

                # Copy original file to temp input
                with default_storage.open(
                    file_upload.file_source.name, "rb"
                ) as original_file:
                    temp_input.write(original_file.read())
                    temp_input.flush()
                    temp_input.close()

                # Parse the original file based on file type
                try:
                    df = self._parse_file_to_dataframe(temp_input.name, file_ext)
                   
                    if df is None or df.empty:
                        return Response(
                            {"error": "Could not parse original file"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        )
                except Exception as e:
                    return Response(
                        {"error": f"Error parsing original file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Get ALL Arbitrator results for this job
                arbitrator_results = (
                    Arbitrator.objects.filter(job=job)
                    .select_related(
                        "reviewer2_review",
                        "reviewer2_review__translation",
                        "reviewer2_review__translation__first_review",
                        "reviewer2_review__translation__first_review__ai_processing_result",
                    )
                    .order_by("segment_order")
                )

                use_arb_fallback = False
                arb_fallback_source = None
                if not arbitrator_results.exists():
                    # Fallback chain: Reviewer2 → First Review → AI
                    reviewer2_results = (
                        Reviewer2.objects.filter(job=job)
                        .select_related(
                            "translation",
                            "translation__first_review",
                            "translation__first_review__ai_processing_result",
                        )
                        .order_by("segment_order")
                    )
                    if reviewer2_results.exists():
                        arbitrator_results = reviewer2_results
                        use_arb_fallback = True
                        arb_fallback_source = "reviewer2"
                    else:
                        first_reviews = (
                            FirstReview.objects.filter(job=job)
                            .select_related("ai_processing_result")
                            .order_by("segment_order")
                        )
                        if first_reviews.exists():
                            arbitrator_results = first_reviews
                            use_arb_fallback = True
                            arb_fallback_source = "first_review"
                        else:
                            ai_results = AIProcessingResult.objects.filter(
                                job=job, processing_status="completed"
                            ).order_by("segment_order")
                            if ai_results.exists():
                                arbitrator_results = ai_results
                                use_arb_fallback = True
                                arb_fallback_source = "ai"
                            else:
                                return Response(
                                    {
                                        "error": "No Arbitrator, Reviewer2, First Review or AI results found for this job"
                                    },
                                    status=status.HTTP_404_NOT_FOUND,
                                )

                # Create mapping of segment order to target values with fallback logic
                segment_targets = {}

                for arbitrator in arbitrator_results:
                    segment_order = arbitrator.segment_order

                    # Fallback logic: Arbitrator → Reviewer2 → First Review → AI
                    target_value = None

                    if use_arb_fallback:
                        if arb_fallback_source == "reviewer2":
                            r2 = arbitrator  # actually a Reviewer2
                            if r2.reviewer2_edited_target:
                                target_value = r2.reviewer2_edited_target
                            elif r2.translation and r2.translation.first_review:
                                fr = r2.translation.first_review
                                if fr.action == "edit" and fr.edited_target:
                                    target_value = fr.edited_target
                                elif fr.action == "accept" and fr.ai_processing_result:
                                    target_value = (
                                        fr.ai_processing_result.edited_target
                                        or fr.ai_processing_result.original_target
                                    )
                        elif arb_fallback_source == "first_review":
                            fr = arbitrator  # actually a FirstReview
                            if fr.action == "edit" and fr.edited_target:
                                target_value = fr.edited_target
                            elif fr.action == "accept" and fr.ai_processing_result:
                                target_value = (
                                    fr.ai_processing_result.edited_target
                                    or fr.ai_processing_result.original_target
                                )
                        else:  # ai
                            ai = arbitrator  # actually an AIProcessingResult
                            target_value = getattr(
                                ai, "edited_target", None
                            ) or getattr(ai, "original_target", None)
                    else:
                        if (
                            arbitrator.action == "edit"
                            and arbitrator.arbitrator_edited_target
                        ):
                            # Use Arbitrator's edited target if available
                            target_value = arbitrator.arbitrator_edited_target
                        elif arbitrator.action == "accept":
                            # Use Reviewer2's result (with further fallback)
                            reviewer2 = arbitrator.reviewer2_review
                            if reviewer2 and reviewer2.reviewer2_edited_target:
                                target_value = reviewer2.reviewer2_edited_target
                            elif (
                                reviewer2
                                and reviewer2.translation
                                and reviewer2.translation.first_review
                            ):
                                # Fallback to First Review result
                                first_review = reviewer2.translation.first_review
                                if (
                                    first_review.action == "edit"
                                    and first_review.edited_target
                                ):
                                    target_value = first_review.edited_target
                                elif (
                                    first_review.action == "accept"
                                    and first_review.ai_processing_result
                                ):
                                    # Use AI's result for accepted First Review
                                    target_value = (
                                        first_review.ai_processing_result.edited_target
                                        or first_review.ai_processing_result.original_target
                                    )
                        elif arbitrator.action == "reject":
                            # For reject, keep original data (don't update - handled below)
                            target_value = None

                    if target_value:
                        segment_targets[segment_order] = target_value

                # Update target column for ALL segments in DataFrame
                target_col = job.target_column or "Target"

                # Check if target column exists in the dataframe
                if target_col not in df.columns:
                    # Try common target column names
                    target_candidates = [
                        "Target",
                        "target",
                        "target_text",
                        "Target Text",
                    ]
                    target_col = next(
                        (col for col in target_candidates if col in df.columns), None
                    )

                    if not target_col:
                        return Response(
                            {
                                "error": f"Target column not found. Available columns: {list(df.columns)}"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                # Apply Arbitrator results to target column for ALL segments
                if "segment_order" in df.columns:
                    # Use segment_order column if available
                    for idx, row in df.iterrows():
                        segment_order = row.get("segment_order")
                        if segment_order in segment_targets:
                            # Update with Arbitrator result (with fallback)
                            df.at[idx, target_col] = segment_targets[segment_order]
                        # If segment not processed by Arbitrator or rejected, keep original value
                else:
                    # Use row index as segment order (1-based)
                    for idx, row in df.iterrows():
                        segment_order = (
                            idx + 1
                        )  # Convert 0-based index to 1-based segment order
                        if segment_order in segment_targets:
                            # Update with Arbitrator result (with fallback)
                            df.at[idx, target_col] = segment_targets[segment_order]
                        # If segment not processed by Arbitrator or rejected, keep original value

                # Write the processed file
                try:
                    if file_ext in [".csv"]:
                        df.to_csv(temp_output.name, index=False)
                    elif file_ext in [".tsv"]:
                        df.to_csv(temp_output.name, delimiter="\t", index=False)
                    elif file_ext in [".xlsx", ".xls"]:
                        df.to_excel(temp_output.name, index=False)
                    elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                        xliff_type_map = {
                            ".xliff": "xliff",
                            ".xlf": "xliff",
                            ".mqxliff": "mqxliff",
                            ".sdlxliff": "sdlxliff",
                            ".mxliff": "mxliff",
                            ".xtmxliff": "xtmxliff",
                        }
                        xliff_type = xliff_type_map.get(file_ext)
                        _, _, insert_updated_targets = FileParserService.get_file_processor(xliff_type)
                        if target_col != "Original Target" and "Original Target" in df.columns:
                            df["Original Target"] = df[target_col]
                        insert_updated_targets(temp_input.name, temp_output.name, df)
                except Exception as e:
                    return Response(
                        {
                            "error": f"Error creating Arbitrator processed file: {str(e)}"
                        },
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

                # Read the processed file content
                try:
                    with open(temp_output.name, "rb") as processed_file:
                        file_content = processed_file.read()
                except Exception as e:
                    return Response(
                        {"error": f"Error reading processed file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )
                finally:
                    # Clean up temp files
                    for tmp in (temp_input.name, temp_output.name):
                        try:
                            os.unlink(tmp)
                        except:
                            pass

                # Determine content type
                content_type, _ = mimetypes.guess_type(file_upload.file_name)
                if not content_type:
                    content_type = "application/octet-stream"

                # Create filename for Arbitrator processed file
                name_parts = (
                    Path(file_upload.file_name).stem,
                    Path(file_upload.file_name).suffix,
                )
                if use_arb_fallback:
                    if arb_fallback_source == "reviewer2":
                        suffix = "reviewer2_fallback"
                    elif arb_fallback_source == "first_review":
                        suffix = "first_review_fallback"
                    else:
                        suffix = "ai_fallback"
                    arb_filename = (
                        f"{name_parts[0]}_arbitrator_processed_{suffix}{name_parts[1]}"
                    )
                else:
                    arb_filename = (
                        f"{name_parts[0]}_arbitrator_processed{name_parts[1]}"
                    )

                # Create HTTP response with file content
                response = HttpResponse(file_content, content_type=content_type)
                response["Content-Disposition"] = (
                    f'attachment; filename="{arb_filename}"'
                )
                response["Content-Length"] = len(file_content)
                response["X-File-Extension"] = file_ext
                response["Access-Control-Expose-Headers"] = "X-File-Extension, Content-Disposition"

                return response

        except Exception as e:
            return Response(
                {
                    "error": f"Internal server error creating Arbitrator processed file: {str(e)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class FirstReviewBySegmentAPIView(APIView):
    """
    API view for getting first review data by segment

    Provides first review information for a specific segment in a job
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "reviewer"

    @swagger_auto_schema(
        tags=["First Review"],
        operation_description="""
        **Get First Review by Segment**
       
        Retrieve first review information for a specific segment in a job.
        This endpoint provides complete first review data including AI processing
        results and reviewer decisions.
       
        **Response (simplified, stage-focused):**
        - No AI-prefixed fields in the output
        - Unified fields with fallback to AI when reviewer fields are missing
        - Keys for error_2_* and error_3_* are always present (null when missing)
       
        **Use Cases:**
        - Display segment-specific review information
        - Show review status for individual segments
        - Get complete review context for a segment
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "segment_order",
                openapi.IN_PATH,
                description="Order of the segment in the job",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=1,
            ),
        ],
        responses={
            200: openapi.Response(
                description="First review data retrieved successfully",
                examples={
                    "application/json": {
                        "id": 1,
                        "job": 102,
                        "segment_order": 1,
                        "ai_processing_result": 287,
                        "reviewer_name": "admin admin",
                        "action": "edit",
                        "action_display": "Edit",
                        "source_text": "Agilent InfinityLab LC Solutions provide ...",
                        "target_text": "Les solutions série LC Agilent InfinityLab ...",
                        "edited_target": "edited target",
                        "rationale": "edited rationale",
                        "error_1_category": "testing category for errors",
                        "error_1_severity": "testing",
                        "error_2_category": None,
                        "error_2_severity": None,
                        "error_3_category": None,
                        "error_3_severity": None,
                        "reviewed_at": "2025-09-04T06:23:16.184024",
                    }
                },
            ),
            404: openapi.Response(
                description="Job or segment not found",
                examples={
                    "application/json": {
                        "error": "No AI processing result found for segment 1"
                    }
                },
            ),
        },
    )
    def get(self, request, job_id, segment_order):
        """Get first review data for a specific segment"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Get first review for this segment
            first_review = FirstReview.objects.filter(
                job=job, segment_order=segment_order, is_deleted=False
            ).first()

            if first_review:
                # Use the same serializer as the main first review API
                serializer = FirstReviewListSerializer(first_review)
                data = serializer.data
            else:
                # Create a FirstReview object for this segment (not saved to DB) - same pattern as main API
                ai_result = AIProcessingResult.objects.filter(
                    job=job, segment_order=segment_order, is_deleted=False
                ).first()

                if ai_result:
                    # Create FirstReview record for this segment (not saved to DB yet) - same pattern as main API
                    first_review = FirstReview(
                        job=job,
                        segment_order=ai_result.segment_order,
                        ai_processing_result=ai_result,
                        reviewer=None,  # Not assigned yet
                        action="pending",  # Not reviewed yet
                        is_deleted=False,
                    )

                    # Use the same serializer as the main first review API
                    serializer = FirstReviewListSerializer(first_review)
                    data = serializer.data
                else:
                    return Response(
                        {
                            "error": f"No AI processing result found for segment {segment_order}"
                        },
                        status=status.HTTP_404_NOT_FOUND,
                    )

            # Add navigation metadata
            all_orders, completed = _get_first_review_segment_orders(job)
            data.update(_compute_segment_navigation(all_orders, completed, segment_order))
            return Response(data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(
                f"Error retrieving first review for job {job_id}, segment {segment_order}: {str(e)}"
            )
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class LQAFilterPagination(PageNumberPagination):
    """Pagination for LQA filtered results"""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class LQAStageFiltersAPIView(APIView):
    """
    Generic API for filtering LQA data across all stages
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = None  # Allow all roles to filter data
    pagination_class = LQAFilterPagination

    @swagger_auto_schema(
        tags=["LQA - Filters"],
        operation_summary="Filter LQA stage data",
        operation_description="""
        **Generic LQA Stage Filtering**
       
        Filter data across all LQA stages with stage selection:
        - Select stage from dropdown: first_reviewer, translator, reviewer2, arbitrator
        - Apply consistent filters across all stages
        - Get stage-specific data with unified filtering interface
       
        **Available Stages:**
        - first_reviewer: First review data and actions
        - translator: Translation data and actions
        - reviewer2: Second review data and actions  
        - arbitrator: Arbitrator data and actions
       
        **Filter Options:**
        - segment_order: Exact segment number
        - segment_status: pending/completed only
        - source_text: Case-insensitive content search
        - action: Stage-specific actions (accept/reject/edit/pending)
       
        **Use Cases:**
        - Filter any LQA stage data consistently
        - Search across different processing stages
        - Quality analysis for specific stages
        - Unified filtering interface
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to filter LQA stage data for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "stage",
                openapi.IN_QUERY,
                description="LQA stage to filter (required - select from dropdown)",
                type=openapi.TYPE_STRING,
                required=True,
                enum=["first_reviewer", "translator", "reviewer2", "arbitrator"],
                example="first_reviewer",
            ),
            openapi.Parameter(
                "segment_order",
                openapi.IN_QUERY,
                description="Filter by specific segment order number",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=5,
            ),
            openapi.Parameter(
                "segment_status",
                openapi.IN_QUERY,
                description="Filter by segment processing status",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["pending", "completed"],
                example="completed",
            ),
            openapi.Parameter(
                "source_text",
                openapi.IN_QUERY,
                description="Search within source text content (case-insensitive)",
                type=openapi.TYPE_STRING,
                required=False,
                example="chromatography",
            ),
            openapi.Parameter(
                "action",
                openapi.IN_QUERY,
                description="Filter by stage-specific action",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["accept", "reject", "edit", "pending"],
                example="edit",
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
                description="Number of results per page (max 100)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Filtered LQA stage data retrieved successfully",
                examples={
                    "application/json": {
                        "count": 15,
                        "next": "http://localhost:8000/api/lqa/filters/{job_id}/?page=2&stage=first_reviewer",
                        "previous": None,
                        "stage": "first_reviewer",
                        "filters_applied": {
                            "segment_status": "completed",
                            "action": "edit",
                        },
                        "results": [
                            {
                                "id": 1,
                                "job": 102,
                                "segment_order": 5,
                                "ai_processing_result_id": 456,
                                "action": "edit",
                                "segment_status": "completed",
                                "source_text": "Advanced chromatography...",
                                "reviewed_at": "2024-01-15T10:30:00Z",
                            }
                        ],
                    }
                },
            ),
            400: openapi.Response(description="Invalid stage or filter parameters"),
            404: openapi.Response(description="Job not found"),
        },
    )
    def get(self, request, job_id):
        """Filter LQA stage data with stage selection"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Get and validate stage parameter
            stage = request.query_params.get("stage")
            valid_stages = ["first_reviewer", "translator", "reviewer2", "arbitrator"]

            if not stage:
                return Response(
                    {
                        "error": "Stage parameter required",
                        "message": f'Please specify stage parameter. Valid options: {", ".join(valid_stages)}',
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if stage not in valid_stages:
                return Response(
                    {
                        "error": "Invalid stage parameter",
                        "message": f'Stage must be one of: {", ".join(valid_stages)}',
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get filtered data based on selected stage
            if stage == "first_reviewer":
                filtered_data = self._filter_first_reviewer_data(
                    job, request.query_params
                )
                serializer = FirstReviewListSerializer(filtered_data, many=True)
                serialized_data = serializer.data
            elif stage == "translator":
                filtered_data = self._filter_translator_data(job, request.query_params)
                serialized_data = [
                    self._serialize_translation_data(item) for item in filtered_data
                ]
            elif stage == "reviewer2":
                filtered_data = self._filter_reviewer2_data(job, request.query_params)
                serialized_data = [
                    self._serialize_reviewer2_data(item) for item in filtered_data
                ]
            elif stage == "arbitrator":
                filtered_data = self._filter_arbitrator_data(job, request.query_params)
                serialized_data = [
                    self._serialize_arbitrator_data(item) for item in filtered_data
                ]

            # Apply pagination
            paginator = self.pagination_class()
            paginated_data = paginator.paginate_queryset(serialized_data, request)

            # Build response
            response = paginator.get_paginated_response(paginated_data)
            response.data["stage"] = stage
            response.data["filters_applied"] = self._get_applied_filters(
                request.query_params
            )

            return response

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _filter_first_reviewer_data(self, job, query_params):
        """Filter first reviewer data"""
        # Get existing reviews
        queryset = (
            FirstReview.objects.filter(job=job, is_deleted=False)
            .select_related("reviewer", "ai_processing_result")
            .order_by("segment_order")
        )

        # Include virtual segments for pending reviews
        ai_results = AIProcessingResult.objects.filter(job=job).order_by(
            "segment_order"
        )
        existing_reviews = {fr.segment_order: fr for fr in queryset}

        all_segments = []
        for ai_result in ai_results:
            if ai_result.segment_order in existing_reviews:
                all_segments.append(existing_reviews[ai_result.segment_order])
            else:
                virtual_review = FirstReview(
                    job=job,
                    segment_order=ai_result.segment_order,
                    ai_processing_result=ai_result,
                    reviewer=None,
                    action="pending",
                    segment_status="pending",
                    is_deleted=False,
                )
                all_segments.append(virtual_review)

        return self._apply_common_filters(all_segments, query_params)

    def _filter_translator_data(self, job, query_params):
        """Filter translator data"""
        # Base set: First Review items eligible for translation (accept/edit)
        base_first_reviews = (
            FirstReview.objects.filter(
                job=job, is_deleted=False, action__in=["accept", "edit"]
            )
            .select_related("ai_processing_result")
            .order_by("segment_order")
        )

        # Existing translations
        translations = (
            Translation.objects.filter(job=job, is_deleted=False)
            .select_related("translator", "first_review")
            .order_by("segment_order")
        )

        # Map existing translations by segment_order
        existing_by_segment = {t.segment_order: t for t in translations}

        # Build unified list: existing translations + virtual pending ones for missing
        from types import SimpleNamespace

        unified = []
        for fr in base_first_reviews:
            existing = existing_by_segment.get(fr.segment_order)
            if existing:
                unified.append(existing)
            else:
                # Create a virtual pending translation record
                virtual = SimpleNamespace(
                    id=None,
                    job=job,
                    segment_order=fr.segment_order,
                    first_review=fr,
                    translator=None,
                    action="pending",
                    segment_status="pending",
                    translated_at=None,
                )
                unified.append(virtual)

        return self._apply_common_filters(unified, query_params)

    def _filter_reviewer2_data(self, job, query_params):
        """Filter reviewer2 data"""
        # Base set: Translations eligible for reviewer2 (translator rejected)
        base_translations = (
            Translation.objects.filter(job=job, is_deleted=False, action="reject")
            .select_related("first_review")
            .order_by("segment_order")
        )

        # Existing reviewer2 records
        reviewer2_records = (
            Reviewer2.objects.filter(job=job, is_deleted=False)
            .select_related("reviewer2", "translation")
            .order_by("segment_order")
        )

        existing_by_segment = {r.segment_order: r for r in reviewer2_records}

        from types import SimpleNamespace

        unified = []
        for tr in base_translations:
            existing = existing_by_segment.get(tr.segment_order)
            if existing:
                unified.append(existing)
            else:
                virtual = SimpleNamespace(
                    id=None,
                    job=job,
                    segment_order=tr.segment_order,
                    translation=tr,
                    reviewer=None,
                    action="pending",
                    segment_status="pending",
                    created_at=None,
                )
                unified.append(virtual)

        return self._apply_common_filters(unified, query_params)

    def _filter_arbitrator_data(self, job, query_params):
        """Filter arbitrator data"""
        # Base set: Reviewer2 eligible for arbitrator (edit, or fresh reject).
        eligible_ids = [
            r.id for r in Reviewer2.objects.filter(
                job=job, is_deleted=False, action__in=["edit", "reject"]
            ).select_related('translation', 'translation__first_review')
            if _reviewer2_eligible_for_arbitrator(r)
        ]
        base_reviewer2 = (
            Reviewer2.objects.filter(id__in=eligible_ids)
            .select_related("translation")
            .order_by("segment_order")
        )

        # Existing arbitrator decisions
        arbitrator_records = (
            Arbitrator.objects.filter(job=job, is_deleted=False)
            .select_related("arbitrator", "reviewer2_review")
            .order_by("segment_order")
        )

        existing_by_segment = {a.segment_order: a for a in arbitrator_records}

        from types import SimpleNamespace

        unified = []
        for r2 in base_reviewer2:
            existing = existing_by_segment.get(r2.segment_order)
            if existing:
                unified.append(existing)
            else:
                virtual = SimpleNamespace(
                    id=None,
                    job=job,
                    segment_order=r2.segment_order,
                    reviewer2_review=r2,
                    arbitrator=None,
                    action="pending",
                    segment_status="pending",
                    created_at=None,
                )
                unified.append(virtual)

        return self._apply_common_filters(unified, query_params)

    def _apply_common_filters(self, data_list, query_params):
        """Apply common filters to any stage data"""
        filtered = data_list

        # Filter by exact segment_order
        segment_order = query_params.get("segment_order")
        if segment_order:
            try:
                segment_order = int(segment_order)
                filtered = [
                    item for item in filtered if item.segment_order == segment_order
                ]
            except (ValueError, TypeError):
                pass

        # Filter by segment_status
        segment_status = query_params.get("segment_status")
        if segment_status and segment_status in ["pending", "completed"]:
            filtered = [
                item
                for item in filtered
                if getattr(item, "segment_status", "pending") == segment_status
            ]

        # Filter by action
        action = query_params.get("action")
        if action and action in ["accept", "reject", "edit", "pending"]:
            filtered = [
                item
                for item in filtered
                if getattr(item, "action", "pending") == action
            ]

        # Filter by source_text
        source_text = query_params.get("source_text")
        if source_text:
            source_text_lower = source_text.lower()
            filtered = [
                item
                for item in filtered
                if self._get_source_text(item)
                and source_text_lower in self._get_source_text(item).lower()
            ]

        return filtered

    def _get_applied_filters(self, query_params):
        """Summarize which filters were applied in the response payload."""
        applied = {}
        for param in ["segment_order", "segment_status", "source_text", "action"]:
            value = query_params.get(param)
            if value:
                applied[param] = value
        return applied

    def _get_source_text(self, item):
        """Get source text from different stage objects"""
        if hasattr(item, "ai_processing_result") and item.ai_processing_result:
            return item.ai_processing_result.original_source
        elif (
            hasattr(item, "first_review")
            and item.first_review
            and item.first_review.ai_processing_result
        ):
            return item.first_review.ai_processing_result.original_source
        elif (
            hasattr(item, "translation")
            and item.translation
            and item.translation.first_review
            and item.translation.first_review.ai_processing_result
        ):
            return item.translation.first_review.ai_processing_result.original_source
        elif (
            hasattr(item, "reviewer2_review")
            and item.reviewer2_review
            and item.reviewer2_review.translation
            and item.reviewer2_review.translation.first_review
            and item.reviewer2_review.translation.first_review.ai_processing_result
        ):
            return (
                item.reviewer2_review.translation.first_review.ai_processing_result.original_source
            )
        return None

    def _serialize_translation_data(self, translation):
        """Serialize translation data"""
        return {
            "id": translation.id,
            "job": translation.job.id,
            "segment_order": translation.segment_order,
            "action": translation.action,
            "segment_status": getattr(translation, "segment_status", "pending"),
            "source_text": self._get_source_text(translation),
            "target_text": (
                getattr(
                    translation.first_review.ai_processing_result,
                    "original_target",
                    None,
                )
                if translation.first_review
                and translation.first_review.ai_processing_result
                else None
            ),
            "translator_name": (
                f"{translation.translator.first_name} {translation.translator.last_name}".strip()
                if translation.translator
                else None
            ),
            "translated_at": (
                translation.translated_at.isoformat()
                if hasattr(translation, "translated_at") and translation.translated_at
                else None
            ),
        }

    def _serialize_reviewer2_data(self, reviewer2):
        """Serialize reviewer2 data"""
        return {
            "id": reviewer2.id,
            "job": reviewer2.job.id,
            "segment_order": reviewer2.segment_order,
            "action": reviewer2.action,
            "segment_status": getattr(reviewer2, "segment_status", "pending"),
            "source_text": self._get_source_text(reviewer2),
            "reviewer2_edited_target": getattr(
                reviewer2, "reviewer2_edited_target", None
            ),
            "reviewer_name": (
                f"{getattr(reviewer2.reviewer2, 'first_name', '')} {getattr(reviewer2.reviewer2, 'last_name', '')}".strip()
                if getattr(reviewer2, "reviewer2", None)
                else None
            ),
            "reviewed_at": (
                reviewer2.reviewed_at.isoformat()
                if getattr(reviewer2, "reviewed_at", None)
                else (
                    reviewer2.updated_at.isoformat()
                    if getattr(reviewer2, "updated_at", None)
                    else None
                )
            ),
        }

    def _serialize_arbitrator_data(self, arbitrator):
        """Serialize arbitrator data"""
        return {
            "id": arbitrator.id,
            "job": arbitrator.job.id,
            "segment_order": arbitrator.segment_order,
            "action": arbitrator.action,
            "segment_status": getattr(arbitrator, "segment_status", "pending"),
            "source_text": self._get_source_text(arbitrator),
            "arbitrator_edited_target": getattr(
                arbitrator, "arbitrator_edited_target", None
            ),
            "arbitrator_name": (
                f"{getattr(arbitrator.arbitrator, 'first_name', '')} {getattr(arbitrator.arbitrator, 'last_name', '')}".strip()
                if getattr(arbitrator, "arbitrator", None)
                else None
            ),
            "arbitrated_at": (
                arbitrator.arbitrated_at.isoformat()
                if getattr(arbitrator, "arbitrated_at", None)
                else (
                    arbitrator.updated_at.isoformat()
                    if getattr(arbitrator, "updated_at", None)
                    else None
                )
            ),
        }



User = get_user_model()


class JobAssignmentUpdateAPIView(APIView):
    """
    API view for updating job user assignments

    Allows Project Managers to assign or reassign users to different roles
    (reviewer, translator, arbitrator) for specific jobs.
    """

    permission_classes = [LQAAuthenticatedPermission]

    @swagger_auto_schema(
        operation_summary="Update job user assignments",
        operation_description="""
**Update Job User Assignments**

Allows Project Managers to assign or reassign users to different roles for a specific job.
Can add new assignments or update existing ones.

**Permissions:**
- Only Project Managers, Admins, and Staff can update assignments
- Regular users cannot modify job assignments

**Available Roles:**
- reviewer: Handles both First Review and Reviewer2 stages
- translator: Handles Translation stage
- arbitrator: Handles Arbitrator stage

**Request Body:**
- reviewer_id: User ID for reviewer role (optional)
- translator_id: User ID for translator role (optional)  
- arbitrator_id: User ID for arbitrator role (optional)

**Use Cases:**
- Assign users to new jobs
- Reassign users when team changes
- Remove assignments (set to null)
- Manage workload distribution
- Update specific roles only
""",
        tags=["LQA - Job Management"],
        manual_parameters=[
            openapi.Parameter(
                "role",
                openapi.IN_QUERY,
                description="Specific role to update (select from dropdown)",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["reviewer", "translator", "arbitrator"],
                example="reviewer",
            )
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="User ID to assign to the selected role",
                    example=54,
                    nullable=True,
                )
            },
            example={"id": 54},
        ),
        responses={
            200: openapi.Response(
                description="Job assignments updated successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Job assignments updated successfully",
                        "job_id": 102,
                        "job_name": "Agilent",
                        "updated_assignments": {
                            "reviewer": {
                                "user_id": 54,
                                "email": "reviewer@example.com",
                                "display_name": "John Reviewer",
                            },
                            "translator": {
                                "user_id": 55,
                                "email": "translator@example.com",
                                "display_name": "Jane Translator",
                            },
                            "arbitrator": {
                                "user_id": 56,
                                "email": "arbitrator@example.com",
                                "display_name": "Bob Arbitrator",
                            },
                        },
                        "updated_at": "2025-09-19T10:30:00Z",
                    }
                },
            ),
            400: openapi.Response(description="Bad request - Invalid user IDs or data"),
            403: openapi.Response(
                description="Permission denied - Only PMs can update assignments"
            ),
            404: openapi.Response(description="Job or user not found"),
        },
    )
    def patch(self, request, job_id):
        """Update job user assignments - creates notifications instead of direct assignment"""
        try:
            from apps.lqa.tasks import send_job_assignment_email
            from apps.vendors.services.notification_service import NotificationService

            # Check if user has permission to update assignments
            user = request.user
            is_pm_admin = (
                getattr(user, "is_superuser", False)
                or getattr(user, "is_staff", False)
                or (
                    getattr(user, "is_admin", lambda: False)()
                    if callable(getattr(user, "is_admin", None))
                    else getattr(user, "is_admin", False)
                )
                or (
                    getattr(user, "is_project_manager", lambda: False)()
                    if callable(getattr(user, "is_project_manager", None))
                    else getattr(user, "is_project_manager", False)
                )
            )

            if not is_pm_admin:
                return Response(
                    {
                        "success": False,
                        "error": "Permission denied",
                        "message": "Only Project Managers, Admins, and Staff can update job assignments",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Get the job
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Check if specific role is being updated via role parameter
            role_param = request.query_params.get("role")
            valid_roles = ["reviewer", "translator", "arbitrator"]

            if role_param and role_param not in valid_roles:
                return Response(
                    {
                        "success": False,
                        "error": "Invalid role parameter",
                        "message": f'Role must be one of: {", ".join(valid_roles)}',
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get assignment data from request
            if role_param:
                # When role parameter is used, get id for that specific role
                user_id = request.data.get("id")
                reviewer_id = user_id if role_param == "reviewer" else None
                translator_id = user_id if role_param == "translator" else None
                arbitrator_id = user_id if role_param == "arbitrator" else None
            else:
                # Fallback: support old format for backward compatibility
                reviewer_id = request.data.get("reviewer_id") or request.data.get("id")
                translator_id = request.data.get("translator_id")
                arbitrator_id = request.data.get("arbitrator_id")

            # Map of role -> (role_key for notification, user_id, job_field_name)
            role_assignments = {
                "reviewer": ("reviewer_1", reviewer_id, "reviewer"),
                "translator": ("translator", translator_id, "translator"),
                "arbitrator": ("arbitrator", arbitrator_id, "arbitrator"),
            }

            # Determine which stage is currently active on this job
            # Normalize job.stages to the role_key format used in notifications
            stage_mapping = {
                "ai1_processing": "ai_processing",
                "ai2_processing": "ai_processing",
                "reviewer1": "reviewer_1",
                "translator": "translator",
                "reviewer2": "reviewer_2",
                "arbitrator": "arbitrator",
            }
            current_active_stage = stage_mapping.get(job.stages, job.stages)

            updated_assignments = {}
            notifications_created = []

            for role_name, (role_key, assigned_user_id, job_field) in role_assignments.items():
                if assigned_user_id is None:
                    continue

                if assigned_user_id == 0 or assigned_user_id == "":
                    # Remove assignment — clear from job directly
                    setattr(job, job_field, None)
                    updated_assignments[role_name] = None

                    # Cancel any pending notifications for this role
                    NotificationService.cancel_pending_notifications(job, role=role_key)

                    # Reset stage status back to pending
                    stage_status = job.get_stage_status(role_key)
                    if stage_status in ("assigned", "getting_ready"):
                        job.set_stage_status(role_key, "pending")
                else:
                    try:
                        assignee = get_object_or_404(User, id=assigned_user_id)
                    except Exception:
                        return Response(
                            {
                                "success": False,
                                "error": f"Invalid {role_name}_id",
                                "message": f"User with ID {assigned_user_id} not found",
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    # Cancel any previous pending notifications for this role
                    NotificationService.cancel_pending_notifications(job, role=role_key)

                    # Always store the user on the job model so future stage
                    # transitions know who to assign
                    setattr(job, job_field, assignee)

                    # For reviewer role, also handle reviewer_2 mapping
                    if role_name == "reviewer":
                        NotificationService.cancel_pending_notifications(job, role="reviewer_2")

                    # Only create notification + set "getting_ready" for the
                    # CURRENTLY ACTIVE stage. For future stages, just store the
                    # user silently — the notification will be created
                    # automatically by StageCompletionService when the previous
                    # stage completes and transitions to the next one.
                    is_active_stage = (role_key == current_active_stage)
                    # reviewer_2 uses the same person as reviewer_1
                    if role_name == "reviewer" and current_active_stage == "reviewer_2":
                        is_active_stage = True

                    if is_active_stage:
                        # This role matches the current active stage — notify now
                        stage_status = job.get_stage_status(role_key)
                        if stage_status in ("pending", "assigned", "getting_ready"):
                            job.set_stage_status(role_key, "getting_ready")

                        notification = NotificationService.create_job_assignment_notification(
                            job=job,
                            user=assignee,
                            role=role_key,
                            created_by=user,
                        )

                        if notification:
                            notifications_created.append({
                                "notification_id": notification.id,
                                "role": role_name,
                                "user_email": assignee.email,
                            })

                        # Send assignment email via Celery task
                        try:
                            send_job_assignment_email.delay(job.id, role_key, assignee.id)
                        except Exception as email_err:
                            logger.warning(f"Failed to queue assignment email: {email_err}")

                        updated_assignments[role_name] = {
                            "user_id": assignee.id,
                            "email": assignee.email,
                            "display_name": getattr(assignee, "display_name", assignee.email),
                            "status": "notification_sent",
                        }
                    else:
                        # Future stage — just save the user, no notification yet
                        updated_assignments[role_name] = {
                            "user_id": assignee.id,
                            "email": assignee.email,
                            "display_name": getattr(assignee, "display_name", assignee.email),
                            "status": "assigned_for_future_stage",
                        }

            # Save the job (stage statuses may have been updated)
            job.save()

            return Response(
                {
                    "success": True,
                    "message": "Job assignment notifications sent successfully. Users must accept before they can start working.",
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "updated_assignments": updated_assignments,
                    "notifications_created": notifications_created,
                    "updated_at": job.updated_at.isoformat(),
                    "updated_by": {
                        "user_id": user.id,
                        "email": user.email,
                        "display_name": getattr(user, "display_name", user.email),
                    },
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_summary="Get current job assignments",
        operation_description="""
**Get Current Job Assignments**

Retrieve current user assignments for a specific job.
Shows which users are assigned to each role.

**Response includes:**
- Current reviewer assignment
- Current translator assignment  
- Current arbitrator assignment
- User details for each assigned role
""",
        tags=["LQA - Job Management"],
        manual_parameters=[
            openapi.Parameter(
                "role",
                openapi.IN_QUERY,
                description="Filter by specific role to view assignment",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["reviewer", "translator", "arbitrator"],
                example="reviewer",
            )
        ],
        responses={
            200: openapi.Response(
                description="Job assignments retrieved successfully",
                examples={
                    "application/json": {
                        "job_id": 102,
                        "job_name": "Agilent",
                        "current_assignments": {
                            "reviewer": {
                                "user_id": 54,
                                "email": "reviewer@example.com",
                                "display_name": "John Reviewer",
                            },
                            "translator": {
                                "user_id": 55,
                                "email": "translator@example.com",
                                "display_name": "Jane Translator",
                            },
                            "arbitrator": None,
                        },
                    }
                },
            ),
            404: openapi.Response(description="Job not found"),
        },
    )
    def get(self, request, job_id):
        """Get current job assignments - shows 3 selection areas"""
        try:
            # Get the job
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Check if specific role is requested (for Swagger testing)
            role_filter = request.query_params.get("role")

            # Build assignments for all 3 roles
            reviewer_assignment = (
                {
                    "user_id": job.reviewer.id,
                    "email": job.reviewer.email,
                    "display_name": getattr(
                        job.reviewer, "display_name", job.reviewer.email
                    ),
                }
                if job.reviewer
                else None
            )

            translator_assignment = (
                {
                    "user_id": job.translator.id,
                    "email": job.translator.email,
                    "display_name": getattr(
                        job.translator, "display_name", job.translator.email
                    ),
                }
                if job.translator
                else None
            )

            arbitrator_assignment = (
                {
                    "user_id": job.arbitrator.id,
                    "email": job.arbitrator.email,
                    "display_name": getattr(
                        job.arbitrator, "display_name", job.arbitrator.email
                    ),
                }
                if job.arbitrator
                else None
            )

            # If role filter is provided, return only that role (for Swagger demo)
            if role_filter:
                if role_filter == "reviewer":
                    return Response(
                        {
                            "job_id": job.id,
                            "job_name": getattr(job, "name", f"Job {job.id}"),
                            "role": "reviewer",
                            "assignment": reviewer_assignment,
                        },
                        status=status.HTTP_200_OK,
                    )
                elif role_filter == "translator":
                    return Response(
                        {
                            "job_id": job.id,
                            "job_name": getattr(job, "name", f"Job {job.id}"),
                            "role": "translator",
                            "assignment": translator_assignment,
                        },
                        status=status.HTTP_200_OK,
                    )
                elif role_filter == "arbitrator":
                    return Response(
                        {
                            "job_id": job.id,
                            "job_name": getattr(job, "name", f"Job {job.id}"),
                            "role": "arbitrator",
                            "assignment": arbitrator_assignment,
                        },
                        status=status.HTTP_200_OK,
                    )

            # Default: Return all 3 selection areas
            return Response(
                {
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "reviewer": reviewer_assignment,
                    "translator": translator_assignment,
                    "arbitrator": arbitrator_assignment,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class AcceptAssignmentAPIView(APIView):
    """
    Accept current stage assignment and move status from 'assigned' -> 'in-progress'.
    Only the assigned user for the active stage can accept.
    """

    permission_classes = [LQAAuthenticatedPermission]

    @swagger_auto_schema(
        operation_summary="Accept assignment (by stage)",
        operation_description="Accepts the assignment for the selected stage (or current stage if omitted). Only the assigned user can accept when status is 'assigned'.",
        tags=["LQA - Stages"],
        manual_parameters=[
            openapi.Parameter(
                "stage",
                openapi.IN_QUERY,
                description="Stage to accept (reviewer1|translator|reviewer2|arbitrator). If omitted, uses current stage.",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["reviewer1", "translator", "reviewer2", "arbitrator"],
            )
        ],
        responses={
            200: openapi.Response(description="Assignment accepted"),
            400: openapi.Response(description="Invalid state or not assigned"),
            403: openapi.Response(description="Permission denied"),
            404: openapi.Response(description="Job not found"),
        },
    )
    def post(self, request, job_id):
        try:
            user = request.user
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            stage_map = {
                "reviewer1": ("reviewer_1", job.reviewer),
                "translator": ("translator", job.translator),
                "reviewer2": ("reviewer_2", job.reviewer),
                "arbitrator": ("arbitrator", job.arbitrator),
            }

            requested_stage = request.query_params.get("stage")
            stage_name = requested_stage if requested_stage in stage_map else job.stages
            if stage_name not in stage_map:
                return Response(
                    {
                        "success": False,
                        "error": "Current stage does not support acceptance",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Only allow accepting the active stage
            if stage_name != job.stages:
                return Response(
                    {
                        "success": False,
                        "error": f"Stage '{stage_name}' is not the active stage for this job",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            stage_key, assigned_user = stage_map[stage_name]
            current_status = job.get_stage_status(stage_key)

            if current_status not in ("assigned", "getting_ready"):
                return Response(
                    {
                        "success": False,
                        "error": f"Stage '{stage_key}' is not in 'assigned' or 'getting_ready' status (current: '{current_status}')",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not assigned_user or assigned_user.id != user.id:
                return Response(
                    {
                        "success": False,
                        "error": "Only the assigned user may accept this assignment",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            job.set_stage_status(stage_key, "in-progress")
            job.save()

            return Response(
                {
                    "success": True,
                    "message": "Assignment accepted. Stage set to in-progress.",
                    "job_id": job.id,
                    "stage": stage_name,
                    "stage_key": stage_key,
                    "stage_status": job.get_stage_status(stage_key),
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_summary="Check assignment status (boolean)",
        operation_description="Returns simple booleans for the current stage: accepted (in-progress) and can_accept (assigned to requesting user).",
        tags=["LQA - Stages"],
        manual_parameters=[
            openapi.Parameter(
                "stage",
                openapi.IN_QUERY,
                description="Stage to query (reviewer1|translator|reviewer2|arbitrator). If omitted, uses current stage.",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["reviewer1", "translator", "reviewer2", "arbitrator"],
            )
        ],
        responses={
            200: openapi.Response(description="Assignment status booleans"),
            400: openapi.Response(
                description="Current stage does not support acceptance"
            ),
            404: openapi.Response(description="Job not found"),
        },
    )
    def get(self, request, job_id):
        try:
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            stage_map = {
                "reviewer1": ("reviewer_1", job.reviewer),
                "translator": ("translator", job.translator),
                "reviewer2": ("reviewer_2", job.reviewer),
                "arbitrator": ("arbitrator", job.arbitrator),
            }

            requested_stage = request.query_params.get("stage")
            stage_name = requested_stage if requested_stage in stage_map else job.stages
            if stage_name not in stage_map:
                return Response(
                    {
                        "success": False,
                        "error": "Current stage does not support acceptance",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            stage_key, assigned_user = stage_map[stage_name]
            stage_status = job.get_stage_status(stage_key)

            accepted = stage_status == "in-progress"
            can_accept = (
                stage_status in ("assigned", "getting_ready")
                and assigned_user
                and assigned_user.id == request.user.id
            )

            return Response(
                {
                    "job_id": job.id,
                    "stage": stage_name,
                    "accepted": accepted,
                    "can_accept": can_accept,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class FileDetailsAPIView(APIView):
    """
    API to get key file details for a specific job including:
    - Total segments count from the file
    - Total word count calculated from source text
    - Source and target language information
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = None  # Allow all roles to access file details

    @swagger_auto_schema(
        operation_summary="Get file details",
        operation_description="""
        Returns key file details for a specific job including:
        - Total segments count from selected/filtered segments (used for AI processing)
        - Total word count from selected/filtered segments
        - Total segments count from the complete original file (before filtering)
        - Total word count from the complete original file (before filtering)
        - Source language code and name
        - Target language code and name

        Note: total_segments/total_words reflect the segments selected for processing (e.g., rows 1-25).
        total_file_segments/total_file_words reflect the entire uploaded file (e.g., all 150 rows).
        """,
        tags=["LQA - File Details"],
        responses={
            200: openapi.Response(
                description="File details retrieved successfully",
                examples={
                    "application/json": {
                        "job_id": 356,
                        "job_name": "Translation Quality Check",
                        "created_at": "2026-02-04T02:48:38.342939",
                        "total_segments": 25,
                        "total_words": 460,
                        "total_file_segments": 150,
                        "total_file_words": 2543,
                        "source_language": "en",
                        "target_language": "fr",
                    }
                },
            ),
            404: openapi.Response(description="Job not found"),
            403: openapi.Response(
                description="Access denied - not assigned to this job"
            ),
        },
    )
    def get(self, request, job_id):
        """Get key file details for a specific job"""
        try:
            # select_related avoids extra queries for FK fields accessed below
            job = get_object_or_404(
                Job.objects.select_related(
                    "source_language", "target_language", "file_upload"
                ),
                id=job_id,
                is_deleted=False,
            )

            file_upload = getattr(job, "file_upload", None)
            initial_row = job.initial_row_number or 0
            final_row = job.final_row_number or 0
            percentage = getattr(job, 'percentage', 0) or 0
            number_of_words = getattr(job, 'number_of_words', 0) or 0

            # --- Fast path: derive segment counts from stored upload headers ---
            # file_upload.headers is populated at upload time (no file I/O needed).
            total_file_segments = 0
            if file_upload and file_upload.headers:
                h = file_upload.headers
                total_file_segments = (
                    h.get("total_row")
                    or h.get("total_rows")
                    or h.get("translation_units")
                    or 0
                )

            # Apply filter arithmetically (still no file I/O where possible)
            if initial_row > 0 and final_row > 0 and final_row >= initial_row:
                total_segments = max(0, min(final_row, total_file_segments) - (initial_row - 1))
            elif percentage > 0 and total_file_segments > 0:
                total_segments = max(1, int(round(total_file_segments * percentage / 100)))
            elif number_of_words > 0:
                # Word count filtering requires file I/O — will be resolved in fallback below
                total_segments = 0
            else:
                total_segments = total_file_segments

            # --- Fast path: use stored word count ---
            total_words = job.total_words_count or 0

            # --- total_file_words: read file ONCE if not already known ---
            # Pass the job so we can use job.source_column for word counting,
            # but disable row-range filtering so we count the ENTIRE file.
            total_file_words = 0
            if file_upload:
                file_data = self._read_original_file_data(
                    file_upload, job=job, apply_filter=False
                )
                if file_data:
                    total_file_words = file_data["total_words"]
                    # Also use file segment count as authoritative if headers were empty
                    if not total_file_segments:
                        total_file_segments = file_data["total_segments"]
                        if initial_row > 0 and final_row > 0 and final_row >= initial_row:
                            total_segments = max(0, min(final_row, total_file_segments) - (initial_row - 1))
                        elif percentage > 0 and total_file_segments > 0:
                            total_segments = max(1, int(round(total_file_segments * percentage / 100)))
                        elif number_of_words <= 0:
                            total_segments = total_file_segments

            # --- Fallback: total_segments from DB ---
            if total_segments == 0:
                file_processing = LQAFileProcessing.objects.filter(job=job).first()
                if file_processing and file_processing.total_segments > 0:
                    total_segments = file_processing.total_segments
                else:
                    total_segments = LQASegment.objects.filter(job=job).count()

            # --- Fallback: total_words from file slice (only if filtering differs from full file) ---
            has_filter = (
                (initial_row > 0 and final_row > 0)
                or percentage > 0
                or number_of_words > 0
            )
            if total_words == 0:
                if has_filter and file_upload:
                    filtered_data = self._read_original_file_data(file_upload, job)
                    if filtered_data:
                        total_words = filtered_data["total_words"]
                        # For word count / percentage filters, also update total_segments from filtered data
                        if (percentage > 0 or number_of_words > 0) and total_segments == 0:
                            total_segments = filtered_data["total_segments"]
                else:
                    # No filter — filtered words = file words
                    total_words = total_file_words

            # Language codes (resolved from select_related, no extra queries)
            source_language = getattr(job.source_language, "code", None) if job.source_language else None
            target_language = getattr(job.target_language, "code", None) if job.target_language else None

            response_data = {
                "job_id": job.id,
                "job_name": getattr(job, "name", f"Job {job.id}"),
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "total_segments": total_segments,
                "total_words": total_words,
                "total_file_segments": total_file_segments,
                "total_file_words": total_file_words,
                "source_language": source_language,
                "target_language": target_language,
            }

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _filter_by_row_range(self, df, job):
        """
        Filter dataframe based on job segment selection settings.
        Supports row range, percentage, and word count filtering.
        """
        initial_row = getattr(job, 'initial_row_number', 0) or 0
        final_row = getattr(job, 'final_row_number', 0) or 0
        percentage = getattr(job, 'percentage', 0) or 0
        number_of_words = getattr(job, 'number_of_words', 0) or 0

        # Priority 1: Row range filtering
        if initial_row > 0 and final_row > 0 and final_row >= initial_row:
            start_idx = initial_row - 1
            end_idx = final_row

            start_idx = max(0, start_idx)
            end_idx = min(len(df), end_idx)

            return df.iloc[start_idx:end_idx]

        # Priority 2: Percentage filtering
        if percentage > 0:
            total_rows = len(df)
            num_rows = max(1, int(round(total_rows * percentage / 100)))
            return df.iloc[:num_rows]

        # Priority 3: Word count filtering
        if number_of_words > 0:
            source_column = getattr(job, 'source_column', None)
            if not source_column or source_column not in df.columns:
                source_candidates = ["Source", "source", "source_text", "Source Text"]
                source_column = next(
                    (col for col in source_candidates if col in df.columns), None
                )
            if source_column:
                cumulative_words = 0
                cutoff_index = len(df)
                for idx in range(len(df)):
                    cell_value = df.iloc[idx][source_column] if source_column in df.columns else ""
                    word_count = len(str(cell_value).split()) if pd.notna(cell_value) else 0
                    cumulative_words += word_count
                    if cumulative_words >= number_of_words:
                        cutoff_index = idx + 1
                        break
                return df.iloc[:cutoff_index]

        return df

    def _read_original_file_data(self, file_upload, job=None, apply_filter=True):
        """
        Read the original uploaded file to get segment count and word count.

        Args:
            file_upload: The FileUpload model instance.
            job: Optional Job instance — used to resolve ``source_column`` and
                (when ``apply_filter`` is True) to slice rows by the job's
                segment selection (initial/final row, percentage, word count).
            apply_filter: When True (default), apply ``job``'s row-range filter
                before counting. Pass False when you want totals for the
                ENTIRE file even though a job is supplied (e.g. for the
                ``total_file_words`` field, which should reflect the whole
                uploaded file regardless of segment selection).

        Returns:
            dict with ``total_segments`` and ``total_words``, or None if
            reading fails.
        """
        try:
            if not file_upload.file_source or not default_storage.exists(
                file_upload.file_source.name
            ):
                return None

            file_path = default_storage.path(file_upload.file_source.name)
            if not os.path.exists(file_path):
                return None

            # Read file based on type
            df = None
            if file_upload.file_type in [".csv", ".tsv"]:
                delimiter = "\t" if file_upload.file_type == ".tsv" else ","
                df = pd.read_csv(file_path, delimiter=delimiter)
            elif file_upload.file_type in [".xlsx", ".xls"]:
                df = pd.read_excel(file_path)
            elif file_upload.file_type == ".json":
                # M-Editor InputBatchFile — use the canonical v2 parser.
                # Same code path as the upload endpoint; produces a
                # DataFrame with `Source` / `Target` columns that the
                # downstream word-count code expects.
                from apps.lqa.processors.v2.generic_parser import GenericFileParser
                df = GenericFileParser(file_path, file_type="json").parse()
            elif file_upload.file_type in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                # Use FileParserService for XLIFF files
                from apps.lqa.services.file_parser_service import FileParserService
                file_type_map = {
                    ".xliff": "xliff",
                    ".xlf": "xliff",
                    ".mqxliff": "mqxliff",
                    ".sdlxliff": "sdlxliff",
                    ".mxliff": "mxliff",
                    ".xtmxliff": "xtmxliff",
                }
                file_type = file_type_map.get(file_upload.file_type)
                if file_type:
                    parse_file, _, _ = FileParserService.get_file_processor(file_type)
                    df = parse_file(file_path)

            if df is None or df.empty:
                return None

            # Filter by row range if job has initial/final row set AND
            # the caller wants filtering applied. When ``apply_filter`` is
            # False we skip slicing so totals reflect the WHOLE file even
            # though we still use ``job.source_column`` for word counting.
            if job and apply_filter:
                df = self._filter_by_row_range(df, job)

            # Get segment count (after filtering)
            total_segments = len(df)

            # Calculate word count from source column
            total_words = 0
           
            # Use job's source_column if available, otherwise try defaults
            source_column = getattr(job, 'source_column', None) if job else None

           
            if not source_column or source_column not in df.columns:
                # Try common source column names
                source_candidates = ["Source", "source", "source_text", "Source Text"]
                source_column = next(
                    (col for col in source_candidates if col in df.columns), None
                )

            if source_column and source_column in df.columns:
                # Vectorized word count — ~100x faster than iterrows for 37k rows
                total_words = int(
                    df[source_column]
                    .dropna()
                    .astype(str)
                    .str.split()
                    .str.len()
                    .sum()
                )

            return {"total_segments": total_segments, "total_words": total_words}

        except Exception:
            # Log error but don't fail the API call
            return None

    def _calculate_word_count_from_original_segments(self, job):
        """
        Calculate total word count from source text in LQASegment rows.
        Uses a single DB aggregate (array_length on split) to avoid fetching
        all segment text into Python.
        """
        from django.db.models import IntegerField, Sum
        from django.db.models.expressions import RawSQL

        # Use PostgreSQL's array_length(string_to_array(...)) for server-side word count
        try:
            result = (
                LQASegment.objects.filter(job=job)
                .annotate(
                    wc=RawSQL(
                        "array_length(string_to_array(trim(COALESCE(NULLIF(original_source,''), source_text)), ' '), 1)",
                        [],
                        output_field=IntegerField(),
                    )
                )
                .aggregate(total=Sum("wc"))
            )
            return result["total"] or 0
        except Exception:
            # Non-PostgreSQL fallback: single values_list fetch + vectorized count
            texts = list(
                LQASegment.objects.filter(job=job).values_list(
                    "original_source", "source_text"
                )
            )
            return sum(
                len((orig or src or "").split())
                for orig, src in texts
            )


class FirstReviewPagination(PageNumberPagination):
    """Pagination for first review lists"""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class FirstReviewAPIView(APIView):
    """
    API view for managing first reviews

    Supports CRUD operations for first reviewer states and actions
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "reviewer"
    pagination_class = FirstReviewPagination

    def dispatch(self, request, *args, **kwargs):
        """Route to appropriate method based on URL pattern"""
        # Check if this is an AI result lookup
        if "ai_processing_result_id" in kwargs:
            return self.get_by_ai_result(request, kwargs["ai_processing_result_id"])
        # Default to job-based lookup
        return super().dispatch(request, *args, **kwargs)

    @swagger_auto_schema(
        tags=["First Review"],
        operation_description="""
        **Get First Reviews for a Job**
       
        Retrieve first reviews for a specific job with optional filtering.
        Supports pagination and filtering by segment order, action, and AI processing result.
       
        **Use Cases:**
        - View all first reviews for a job
        - Filter by segment order
        - Filter by action (accept/reject/edit)
        - Filter by AI processing result
        - Paginate through large numbers of first reviews
       
        **Response includes:**
        - Complete review information
        - Linked AI processing result details
        - Original and edited content
        - Error categories and severities
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to get review states for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "segment_order",
                openapi.IN_QUERY,
                description="Filter by specific segment order",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=5,
            ),
            openapi.Parameter(
                "action",
                openapi.IN_QUERY,
                description="Filter by action (accept, reject, edit)",
                type=openapi.TYPE_STRING,
                required=False,
                example="accept",
            ),
            openapi.Parameter(
                "ai_processing_result",
                openapi.IN_QUERY,
                description="Filter by specific AI processing result ID",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=456,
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
                description="Number of results per page",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Review states retrieved successfully",
                examples={
                    "application/json": {
                        "count": 45,
                        "next": "http://localhost:8000/api/lqa/first-reviews/102/?page=2",
                        "previous": None,
                        "results": [
                            {
                                "id": 1,
                                "job": 102,
                                "segment_order": 1,
                                "ai_processing_result": 456,
                                "reviewer_name": "John Doe",
                                "action": "edit",
                                "action_display": "Edit",
                                "source_text": "Asset management",
                                "target_text": "Asset management",
                                "ai_edited_target": "Gestion d'actifs (AI corrected)",
                                "ai_rationale": "AI detected terminology error",
                                "ai_error_1_category": "terminology",
                                "ai_error_1_severity": "major",
                                "edited_target": "Gestion d'actifs",
                                "rationale": "Corrected translation for financial context",
                                "error_data": {
                                    "errors": [
                                        {
                                            "category": "terminology",
                                            "severity": "major",
                                            "description": "Incorrect translation for financial term",
                                        }
                                    ]
                                },
                                "reviewed_at": "2024-01-15T10:30:00Z",
                            }
                        ],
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
    def get(self, request, job_id):
        """Get first reviews for a specific job with enhanced filtering"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Get all segments that FirstReviewer should see:
            # 1. All AI processing results for this job (segments that need to be reviewed)
            # 2. Include existing FirstReview records for segments already reviewed
            from apps.lqa.models import AIProcessingResult

            # Get all AI processing results for this job
            ai_results = (
                AIProcessingResult.objects.filter(job=job)
                .select_related("job")
                .order_by("segment_order")
            )

            # Get existing FirstReview records
            existing_reviews = FirstReview.objects.filter(
                job=job, is_deleted=False
            ).select_related("reviewer", "ai_processing_result")

            # Build list of all segments the FirstReviewer should see
            all_segments = []

            # Add existing reviews
            for review in existing_reviews:
                all_segments.append(review)

            # Add segments that don't have FirstReview records yet
            existing_ai_result_ids = set(
                existing_reviews.values_list("ai_processing_result_id", flat=True)
            )
            for ai_result in ai_results:
                if ai_result.id not in existing_ai_result_ids:
                    # Create FirstReview record for this segment (not saved to DB yet)
                    first_review = FirstReview(
                        job=job,
                        segment_order=ai_result.segment_order,
                        ai_processing_result=ai_result,
                        reviewer=None,  # Not assigned yet
                        action="pending",  # Not reviewed yet
                        is_deleted=False,
                    )
                    all_segments.append(first_review)

            # Sort by segment_order
            all_segments.sort(key=lambda x: x.segment_order)

            queryset = all_segments

            # Apply filters
            segment_order = request.query_params.get("segment_order")
            if segment_order:
                try:
                    segment_order = int(segment_order)
                    all_segments = [
                        seg
                        for seg in all_segments
                        if seg.segment_order == segment_order
                    ]
                except (ValueError, TypeError):
                    return Response(
                        {"error": "Invalid segment_order parameter"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            action = request.query_params.get("action")
            if action:
                if action not in ["accept", "reject", "edit", "pending"]:
                    return Response(
                        {
                            "error": "Invalid action parameter. Must be: accept, reject, edit, or pending"
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                all_segments = [seg for seg in all_segments if seg.action == action]

            ai_processing_result = request.query_params.get("ai_processing_result")
            if ai_processing_result:
                try:
                    ai_processing_result = int(ai_processing_result)
                    all_segments = [
                        seg
                        for seg in all_segments
                        if seg.ai_processing_result_id == ai_processing_result
                    ]
                except (ValueError, TypeError):
                    return Response(
                        {"error": "Invalid ai_processing_result parameter"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Apply pagination
            paginator = self.pagination_class()
            paginated_queryset = paginator.paginate_queryset(all_segments, request)

            # Serialize results
            serializer = FirstReviewListSerializer(paginated_queryset, many=True)

            # Get job metadata
            source_lang = (
                getattr(job.source_language, "code", None)
                if hasattr(job, "source_language") and job.source_language
                else None
            )
            target_lang = (
                getattr(job.target_language, "code", None)
                if hasattr(job, "target_language") and job.target_language
                else None
            )

            # Get paginated response and add job metadata
            response = paginator.get_paginated_response(serializer.data)
            response.data['job_name'] = getattr(job, "name", f"Job {job.id}")
            response.data['source_language'] = source_lang
            response.data['target_language'] = target_lang
            response.data['languages'] = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
            # Aggregate has_error breakdown over the full filtered list.
            # Computed off ``all_segments`` (post-filters, pre-pagination) so
            # the totals match the pagination ``count`` and stay consistent
            # with the per-row ``has_error`` cascade.
            response.data['counts'] = compute_segment_error_counts(
                FirstReviewListSerializer(), all_segments
            )

            return response

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        tags=["First Review"],
        operation_description="""
        **Create or Update First Review**
       
        Create a new first review or update an existing one for a segment. This endpoint allows first reviewers
        to submit their decisions (accept/reject/edit) for a specific segment. The API can be called multiple times
        for the same segment - subsequent calls will update the existing review.
       
        **Required Fields:**
        - ai_processing_result_id: ID of the AI processing result (required for traceability)
        - segment_id: ID of the segment being reviewed
        - action: Action taken (accept, reject, edit)
       
        **Auto-Assigned:**
        - reviewer: Automatically assigned from request context
       
        **Conditional Fields:**
        - edited_target: Optional when action is 'edit'
        - rationale: Optional when action is 'reject' or 'edit'
        - error_1_category, error_1_severity: Optional reviewer error corrections
        - error_2_category, error_2_severity: Optional reviewer error corrections  
        - error_3_category, error_3_severity: Optional reviewer error corrections
       
        **Data Linkage:**
        - All original AI data is automatically populated from ai_processing_result_id
        - Job, segment_order, and all AI fields are auto-populated
        - Review maintains clear traceability to source AI processing
        """,
        request_body=FirstReviewCreateSerializer,
        responses={
            200: openapi.Response(description="Review state updated successfully"),
            201: openapi.Response(description="Review state created successfully"),
            400: openapi.Response(description="Bad request - Invalid data"),
            404: openapi.Response(description="AI processing result not found"),
        },
    )
    def post(self, request, job_id):
        """Create a new first review"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Use serializer to handle all validation and creation
            serializer = FirstReviewCreateSerializer(
                data=request.data, context={"request": request, "job": job}
            )

            if serializer.is_valid():
                first_review = serializer.save()

                # Check if this was an update or create
                is_update = (
                    hasattr(serializer, "_existing_review")
                    and serializer._existing_review
                )

                return Response(
                    {
                        "success": True,
                        "data": FirstReviewListSerializer(first_review).data,
                        "message": (
                            "First review updated successfully"
                            if is_update
                            else "First review created successfully"
                        ),
                    },
                    status=status.HTTP_200_OK if is_update else status.HTTP_201_CREATED,
                )
            else:
                return Response(
                    {"success": False, "error": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        tags=["First Review"],
        operation_description="""
        **Get First Reviews by AI Processing Result**
       
        Retrieve first reviews that are linked to a specific AI processing result.
        This endpoint is useful for understanding how reviewers have handled
        specific AI-generated results.
       
        **Use Cases:**
        - View all reviews for a specific AI processing result
        - Track how AI results were handled by reviewers
        - Analyze reviewer decisions for specific AI outputs
        """,
        manual_parameters=[
            openapi.Parameter(
                "ai_processing_result_id",
                openapi.IN_PATH,
                description="ID of the AI processing result to get reviews for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=456,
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
                description="Number of results per page",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Reviews retrieved successfully",
                examples={
                    "application/json": {
                        "count": 1,
                        "next": None,
                        "previous": None,
                        "results": [
                            {
                                "id": 1,
                                "job": 102,
                                "segment_order": 5,
                                "ai_processing_result": 456,
                                "reviewer_name": "John Doe",
                                "action": "edit",
                                "action_display": "Edit",
                                "source_text": "Asset management",
                                "target_text": "Asset management",
                                "ai_edited_target": "Gestion d'actifs (AI corrected)",
                                "ai_rationale": "AI detected terminology error",
                                "edited_target": "Gestion d'actifs",
                                "rationale": "Corrected translation for financial context",
                                "reviewed_at": "2024-01-15T10:30:00Z",
                            }
                        ],
                    }
                },
            ),
            404: openapi.Response(
                description="AI processing result not found",
                examples={
                    "application/json": {
                        "success": False,
                        "error": "AI processing result with ID 456 not found",
                    }
                },
            ),
        },
    )
    def get_by_ai_result(self, request, ai_processing_result_id):
        """Get first reviews for a specific AI processing result"""
        try:
            # Validate AI processing result exists
            ai_result = get_object_or_404(
                AIProcessingResult, id=ai_processing_result_id, is_deleted=False
            )

            # Build queryset for reviews linked to this AI result
            queryset = FirstReview.objects.filter(
                ai_processing_result=ai_result, is_deleted=False
            ).select_related("reviewer", "job")

            # Apply pagination - handle request object safely
            try:
                paginator = self.pagination_class()
                paginated_queryset = paginator.paginate_queryset(queryset, request)

                # Serialize results
                serializer = FirstReviewListSerializer(paginated_queryset, many=True)

                return paginator.get_paginated_response(serializer.data)
            except AttributeError:
                # Fallback for test requests that don't have proper request structure
                serializer = FirstReviewListSerializer(queryset, many=True)
                return Response(
                    {
                        "count": queryset.count(),
                        "next": None,
                        "previous": None,
                        "results": serializer.data,
                    }
                )

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SubmitFirstReviewAPIView(APIView):
    """
    Submit First Review - completes reviewer 1 stage and moves job to translator
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "reviewer"

    @swagger_auto_schema(
        tags=["First Review"],
        operation_description="""
        **Submit First Review**

        Marks the Reviewer 1 stage as completed and advances the job to the
        Translator stage (setting Translator status to in-progress).
       
        Also supports PM retroactive changes - if the job has already progressed
        past Reviewer 1, this will recalculate scores for all downstream stages.

        No request body is required.
        """,
    )
    def post(self, request, job_id):
        """Complete reviewer 1 and move to translator"""
        try:
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Check if AI processing is completed
            status_data = get_job_status_data(job)

            if status_data["all_stages"]["ai_processing"]["status"] != "completed":
                return Response(
                    {
                        "success": False,
                        "error": "First review can only be submitted when AI processing is completed",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Check if this is a retroactive change (job has progressed past Reviewer 1)
            is_retroactive = status_data["current_stage"] != "Reviewer 1"
           
            if is_retroactive:
                # PM retroactive change - just recalculate scores, don't change job stage
                from apps.lqa.services.pm_retroactive_service import ScoreRecalculationService
               
                recalculated_scores = ScoreRecalculationService.recalculate_from_first_review(job)
               
                return Response(
                    {
                        "success": True,
                        "message": "First review changes applied and scores recalculated",
                        "is_retroactive": True,
                        "recalculated_scores": recalculated_scores,
                        "data": {
                            "job_id": job.id,
                            "status": job.status,
                            "stages": job.stages,
                            "reviewer_1_status": job.reviewer_1_status,
                            "translator_status": job.translator_status,
                            "reviewer_2_status": job.reviewer_2_status,
                            "arbitrator_status": job.arbitrator_status,
                        },
                    },
                    status=status.HTTP_200_OK,
                )

            # Normal flow - job is at Reviewer 1 stage
            # Use StageCompletionService to handle automatic stage progression/skipping
            from apps.lqa.services.stage_completion_service import (
                StageCompletionService,
            )

            StageCompletionService.complete_reviewer1_stage(job)

            # Refresh to get updated status
            job.refresh_from_db()

            return Response(
                {
                    "success": True,
                    "message": "First review submitted successfully",
                    "data": {
                        "job_id": job.id,
                        "status": job.status,
                        "stages": job.stages,
                        "reviewer_1_status": job.reviewer_1_status,
                        "translator_status": job.translator_status,
                        "reviewer_2_status": job.reviewer_2_status,
                        "arbitrator_status": job.arbitrator_status,
                    },
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class Reviewer2APIView(APIView):
    """
    API View for Reviewer2 operations
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "reviewer"
    pagination_class = PageNumberPagination

    @swagger_auto_schema(
        operation_summary="Get Reviewer2 Reviews for a Job",
        operation_description="""
        **Get Reviewer2 Reviews for a Job (Simplified Format)**
       
        Retrieve all reviewer2 reviews for a specific job with pagination.
       
        **Data Flow:**
        - Only segments that were rejected by the translator are available for reviewer2
        - Reviewer2 can accept, reject, or edit the translation result
        - Reviewer2 sees translation's final target text and rationale
       
        **Simplified Response Format:**
        - Clean, consolidated fields without redundancy
        - `final_target_text`: Latest change (Reviewer2 → First Review → AI)
        - `rationale`: Latest rationale (Reviewer2 → First Review → AI)
        - `comment`: Reviewer2's comment
        - `translation_comment`: Translation's comment
        - `error_*`: Simplified error fields without prefixes
        """,
        manual_parameters=[
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination",
                type=openapi.TYPE_INTEGER,
                default=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of items per page",
                type=openapi.TYPE_INTEGER,
                default=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Reviewer2 reviews retrieved successfully",
                schema=Reviewer2ListSerializer(many=True),
            ),
            404: openapi.Response(
                description="Job not found",
                examples={
                    "application/json": {"success": False, "error": "Job not found"}
                },
            ),
        },
        tags=["Reviewer2"],
    )
    def get(self, request, job_id):
        """Get all reviewer2 reviews for a job"""
        try:
            # Validate job exists
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Get all segments that Reviewer2 should see:
        # 1. All segments rejected by Translator
        # 2. Include existing Reviewer2 records for segments already reviewed

        # Get all Translation segments that were rejected (eligible for reviewer2)
        eligible_translations = Translation.objects.filter(
            job=job, action="reject", is_deleted=False
        ).select_related("first_review", "first_review__ai_processing_result")

        # Get existing Reviewer2 records for this job
        existing_reviews = Reviewer2.objects.filter(job=job, is_deleted=False).select_related(
            "translation", "translation__first_review", "translation__first_review__ai_processing_result"
        )

        # Build list of all segments the reviewer2 should see
        all_segments = []

        # Build two parallel lists: ``actionable`` (segments R2 can act on)
        # and ``locked`` (auto-resolved fully-locked segments). The response
        # prefers the actionable list; if empty, we fall back to ``locked``
        # so the FE always has at least the auto-resolved rows to render
        # — otherwise the queue would be empty and the user couldn't submit
        # the stage to advance the job.
        actionable = []
        any_locked = False
        for review in existing_reviews:
            _maybe_auto_resolve_reviewer2(review, review.translation)
            if _translator_locked_all_errors(review.translation):
                any_locked = True
                continue
            actionable.append(review)

        # Add segments that don't have Reviewer2 records yet
        existing_segment_orders = set(
            existing_reviews.values_list("segment_order", flat=True)
        )
        for translation in eligible_translations:
            if translation.segment_order not in existing_segment_orders:
                reviewer2_review, created = Reviewer2.objects.get_or_create(
                    job=job,
                    segment_order=translation.segment_order,
                    translation=translation,
                    defaults={
                        "action": "pending",  # Not reviewed yet - use pending as default
                        "reviewer2": None,
                    },
                )
                _maybe_auto_resolve_reviewer2(reviewer2_review, translation)
                if _translator_locked_all_errors(translation):
                    any_locked = True
                    continue
                actionable.append(reviewer2_review)

        # Locked segments are hidden from R2's queue unconditionally —
        # they have nothing actionable. If *every* eligible segment is
        # locked, server-side auto-completes R2 stage so the workflow
        # advances rather than leaving the user stuck on an empty page.
        all_segments = actionable
        if (
            not all_segments
            and any_locked
            and getattr(job, "reviewer_2_status", None) != "completed"
        ):
            try:
                from apps.lqa.services.stage_completion_service import (
                    StageCompletionService,
                )
                StageCompletionService.complete_reviewer2_stage(job)
            except Exception:
                pass

        # Sort by segment_order
        all_segments.sort(key=lambda x: x.segment_order)

        # Apply pagination
        paginator = self.pagination_class()
        paginated_queryset = paginator.paginate_queryset(all_segments, request)

        # Serialize the data
        serializer = Reviewer2ListSerializer(paginated_queryset, many=True)

        # Get job metadata
        source_lang = (
            getattr(job.source_language, "code", None)
            if hasattr(job, "source_language") and job.source_language
            else None
        )
        target_lang = (
            getattr(job.target_language, "code", None)
            if hasattr(job, "target_language") and job.target_language
            else None
        )

        # Get paginated response and add job metadata
        response = paginator.get_paginated_response(serializer.data)
        response.data['job_name'] = getattr(job, "name", f"Job {job.id}")
        response.data['source_language'] = source_lang
        response.data['target_language'] = target_lang
        response.data['languages'] = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
        response.data['counts'] = compute_segment_error_counts(
            Reviewer2ListSerializer(), all_segments
        )

        return response

    @swagger_auto_schema(
        operation_summary="Create or Update Reviewer2 Review",
        operation_description="""
        **Create or Update Reviewer2 Review**
       
        Create a new reviewer2 review or update an existing one for a segment.
       
        **Required Fields:**
        - segment_id: ID of the segment being reviewed
        - action: Action taken (accept, reject, edit)
       
        **Optional Fields:**
        - reviewer2_edited_target: Required when action is 'edit'
        - reviewer2_rationale: Optional rationale for decision
        - comments: Optional reviewer2 comments
        - reviewer2_error_*: Optional error corrections
       
        **Response Format:**
        Returns the same simplified format as GET API with consolidated fields.
        """,
        request_body=Reviewer2CreateBySegmentSerializer,
        responses={
            201: openapi.Response(
                description="Reviewer2 review created successfully",
                schema=Reviewer2ListSerializer,
            ),
            200: openapi.Response(
                description="Reviewer2 review updated successfully",
                schema=Reviewer2ListSerializer,
            ),
            400: openapi.Response(description="Bad request - Invalid data"),
            404: openapi.Response(description="Job not found"),
        },
        tags=["Reviewer2"],
    )
    def post(self, request, job_id):
        """Create or update a reviewer2 review"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Create serializer with context
        serializer = Reviewer2CreateBySegmentSerializer(
            data=request.data, context={"job": job, "request": request}
        )

        if serializer.is_valid():
            reviewer2_review = serializer.save()
            # Return simplified format using Reviewer2ListSerializer
            response_serializer = Reviewer2ListSerializer(reviewer2_review)
            return Response(
                {
                    "success": True,
                    "message": "Reviewer2 review created successfully",
                    "data": response_serializer.data,
                },
                status=status.HTTP_201_CREATED,
            )
        else:
            return Response(
                {"success": False, "error": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )


class SubmitReviewer2APIView(APIView):
    """
    API View for submitting Reviewer2 reviews
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "reviewer"

    @swagger_auto_schema(
        operation_summary="Submit Reviewer2 Review",
        operation_description="""
        **Submit Reviewer2 Review**
       
        Submit all reviewer2 reviews for a job and update job status to next stage.
       
        Also supports PM retroactive changes - if the job has already progressed
        past Reviewer 2 stage, this will recalculate scores for the Arbitrator stage.
       
        **Job Status Updates:**
        - If any segments are rejected: job.stages = 'arbitrator', arbitrator_status = 'in-progress'
        - If no rejected segments: job.stages = 'completed', overall job status = 'completed'
       
        **Response includes:**
        - Number of reviews submitted
        - Next stage information
        - Job status updates
        """,
        responses={
            200: openapi.Response(
                description="Reviewer2 reviews submitted successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Reviewer2 reviews submitted successfully",
                        "data": {
                            "reviews_submitted": 3,
                            "next_stage": "arbitrator",
                            "job_status": "arbitrator",
                        },
                    }
                },
            ),
            404: openapi.Response(
                description="Job not found",
                examples={
                    "application/json": {"success": False, "error": "Job not found"}
                },
            ),
        },
        tags=["Reviewer2"],
    )
    def post(self, request, job_id):
        """Submit all reviewer2 reviews for a job"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        status_data = get_job_status_data(job)

        if status_data["all_stages"]["translator"]["status"] != "completed":
            return Response(
                {
                    "success": False,
                    "error": "Reviewer2 can only be submitted when translation is completed",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if this is a retroactive change (job has progressed past Reviewer 2)
        is_retroactive = status_data["current_stage"] != "Reviewer 2"
       
        if is_retroactive:
            # PM retroactive change - just recalculate scores, don't change job stage
            from apps.lqa.services.pm_retroactive_service import ScoreRecalculationService
           
            recalculated_scores = ScoreRecalculationService.recalculate_from_reviewer2(job)
           
            return Response(
                {
                    "success": True,
                    "message": "Reviewer2 changes applied and scores recalculated",
                    "is_retroactive": True,
                    "recalculated_scores": recalculated_scores,
                    "data": {
                        "job_id": job.id,
                        "status": job.status,
                        "stages": job.stages,
                        "reviewer_2_status": job.reviewer_2_status,
                        "arbitrator_status": job.arbitrator_status,
                    },
                },
                status=status.HTTP_200_OK,
            )

        # Normal flow - job is at Reviewer 2 stage
        # Use StageCompletionService to handle automatic stage progression/skipping
        from apps.lqa.services.stage_completion_service import StageCompletionService

        StageCompletionService.complete_reviewer2_stage(job)

        # Refresh to get updated status
        job.refresh_from_db()

        # Check if job was completed (no conflicts for Arbitrator)
        is_completed = job.status == "completed" and job.stages == "completed"
       
        response_data = {
            "job_id": job.id,
            "status": job.status,
            "stages": job.stages,
            "reviewer_2_status": job.reviewer_2_status,
            "arbitrator_status": job.arbitrator_status,
        }
       
        if is_completed:
            response_data["message"] = "All errors resolved. Job completed without Arbitrator."
        else:
            response_data["message"] = "Job moved to Arbitrator stage."

        return Response(
            {
                "success": True,
                "message": "Reviewer2 reviews submitted successfully",
                "data": response_data,
            },
            status=status.HTTP_200_OK,
        )


class Reviewer2BySegmentAPIView(APIView):
    """
    API View for Reviewer2 operations by segment
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "reviewer"

    @swagger_auto_schema(
        operation_summary="Get Reviewer2 Review for a Specific Segment",
        operation_description="""
        **Get Reviewer2 Review for a Specific Segment (Simplified Format)**
       
        Retrieve the reviewer2 review for a specific segment in a job.
       
        **Data Flow:**
        - Only segments that were rejected by the translator are available for reviewer2
        - Shows full context including translation details and reviewer2 review
       
        **Simplified Response Format:**
        - Clean, consolidated fields without redundancy
        - `final_target_text`: Latest change (Reviewer2 → First Review → AI)
        - `rationale`: Latest rationale (Reviewer2 → First Review → AI)
        - `comment`: Reviewer2's comment
        - `translation_comment`: Translation's comment
        - `error_*`: Simplified error fields without prefixes
        """,
        responses={
            200: openapi.Response(
                description="Reviewer2 review retrieved successfully",
                schema=Reviewer2ListSerializer,
            ),
            404: openapi.Response(
                description="Job or Reviewer2 review not found",
                examples={
                    "application/json": {
                        "success": False,
                        "error": "Reviewer2 review not found for segment 5",
                    }
                },
            ),
        },
        tags=["Reviewer2"],
    )
    def get(self, request, job_id, segment_order):
        """Get reviewer2 review for a specific segment"""
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"success": False, "error": "Job not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Try to find an existing Reviewer2 record for the requested segment.
        reviewer2_review = Reviewer2.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).select_related(
            "translation",
            "translation__first_review",
            "translation__first_review__ai_processing_result",
        ).first()

        # Auto-resolve placeholder rows so locked-everywhere segments persist
        # as ``action='accept'`` (mirrors the list-endpoint behaviour).
        if reviewer2_review is not None:
            _maybe_auto_resolve_reviewer2(reviewer2_review, reviewer2_review.translation)

        # If the requested segment is missing OR locked-everywhere (every
        # populated error slot was R1-rejected — nothing for R2 to do),
        # silently fall through to the next available (non-locked) segment.
        # We resolve the fallback from ``Translation`` records (the source of
        # truth) rather than ``Reviewer2`` records, because on a fresh job
        # the placeholder R2 rows aren't created until the list endpoint
        # is hit — which races the by-segment fetch.
        requested_locked = (
            reviewer2_review is None
            or _translator_locked_all_errors(reviewer2_review.translation)
        )
        if requested_locked:
            eligible_translations = list(
                Translation.objects.filter(
                    job=job, action='reject', is_deleted=False
                ).select_related(
                    "first_review", "first_review__ai_processing_result"
                ).order_by("segment_order")
            )
            non_locked = [
                t for t in eligible_translations
                if not _translator_locked_all_errors(t)
            ]
            # Prefer the next non-locked segment after the requested one;
            # wrap to the first non-locked if none follow.
            target_translation = next(
                (t for t in non_locked if t.segment_order > segment_order),
                non_locked[0] if non_locked else None,
            )
            # If every segment in the job is locked, fall back to the
            # requested segment (or the first locked one) and serve it
            # auto-resolved — mirrors the list endpoint's all-locked
            # fallback so the FE can still render and the user can submit.
            if target_translation is None:
                target_translation = next(
                    (t for t in eligible_translations if t.segment_order == segment_order),
                    eligible_translations[0] if eligible_translations else None,
                )
            if target_translation is None:
                # Every segment in the job has nothing actionable for R2.
                # Trigger the same auto-skip the list endpoint uses (advances
                # the job past R2) and return a 200 with a ``stage_skipped``
                # flag so the FE can navigate away cleanly instead of seeing
                # a 404.
                if getattr(job, "reviewer_2_status", None) != "completed":
                    try:
                        from apps.lqa.services.stage_completion_service import (
                            StageCompletionService,
                        )
                        StageCompletionService.complete_reviewer2_stage(job)
                    except Exception:
                        pass
                return Response(
                    {
                        "success": True,
                        "stage_skipped": True,
                        "message": "Reviewer2 stage has no actionable segments and was auto-completed.",
                        "data": None,
                    },
                    status=status.HTTP_200_OK,
                )
            # Get-or-create the placeholder R2 row for the target segment.
            reviewer2_review, _ = Reviewer2.objects.get_or_create(
                job=job,
                segment_order=target_translation.segment_order,
                translation=target_translation,
                defaults={"action": "pending", "reviewer2": None},
            )
            _maybe_auto_resolve_reviewer2(reviewer2_review, target_translation)
            segment_order = reviewer2_review.segment_order

        serializer = Reviewer2ListSerializer(reviewer2_review)
        data = serializer.data

        # Add navigation metadata
        all_orders, completed = _get_reviewer2_segment_orders(job)
        data.update(_compute_segment_navigation(all_orders, completed, segment_order))
        return Response(data, status=status.HTTP_200_OK)


class ScorecardAPIView(APIView):
    """
    API view for generating and downloading scorecards
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Download Scorecard (CSV/Excel)",
        operation_description="""
        **Download Scorecard for Different Result Types**
       
        This endpoint generates and downloads comprehensive scorecard files (CSV or Excel) for different types of results.
        The scorecard includes detailed analysis with errors, rationales, and processing outcomes.
       
        **Excel Format Features:**
        - Colorful formatting with action-specific colors
        - Auto-adjusted column widths
        - Professional headers with blue background
        - Action cells colored: Green (accept), Red (reject), Yellow (edit), Gray (pending)
       
        **Available Result Types:**
        - **ai_results**: AI Processing Results (default)
        - **first_review_results**: First Reviewer Results (ALL actions: accept/reject/edit)
        - **translator_results**: Translator Results (rejected items only, includes Comment column)
        - **reviewer2_results**: Reviewer2 Results (edit/reject actions only, includes Action, Translator_Comment, and Reviewer2_Comment columns)
        - **arbitrator_results**: Arbitrator Results (all actions, includes Translator_Action, Reviewer2_Action, Arbitrator_Action, and all comment columns)
       
        **CSV Columns (varies by result type):**
        - Segment_ID: Unique identifier for each segment
        - Source: Original source text
        - Target: Initial target text
        - TB_Matches: Term base matches found (from term_base_matches table) in bulleted format
        - Target_Final: Final target text after reviews
        - Rationale: Review rationale/comments
        - Comment: Translator comments (translator_results)
        - Translator_Comment: Translator comments (reviewer2_results, arbitrator_results)
        - Reviewer2_Comment: Reviewer2 comments (reviewer2_results, arbitrator_results)
        - Arbitrator_Comment: Arbitrator comments (arbitrator_results)
        - First_Review_Action: First reviewer action (first_review_results, translator_results)
        - Translator_Action: Translator action (reviewer2_results, arbitrator_results)
        - Reviewer2_Action: Reviewer2 action (reviewer2_results, arbitrator_results)
        - Arbitrator_Action: Arbitrator action (arbitrator_results)
        - Error_1_Category, Error_1_Severity: Primary error details
        - Error_2_Category, Error_2_Severity: Secondary error details
        - Error_3_Category, Error_3_Severity: Tertiary error details
       
        **TB_Matches Format:**
        ```
        TB matches:
          • Source term: liquid
            Target term: liquide
         
          • Source term: range
            Target term: gamme
        ```
       
        **Use Cases:**
        - Quality analysis and reporting
        - Performance metrics export
        - Client deliverables
        - Process improvement analysis
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to generate scorecard for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "result_type",
                openapi.IN_QUERY,
                description="Type of results to include in scorecard (default: ai_results)",
                type=openapi.TYPE_STRING,
                required=False,
                default="ai_results",
                enum=[
                    "ai_results",
                    "first_review_results",
                    "translator_results",
                    "reviewer2_results",
                    "arbitrator_results",
                ],
                example="ai_results",
            ),
            openapi.Parameter(
                "output_format",
                openapi.IN_QUERY,
                description="Output format (default: csv)",
                type=openapi.TYPE_STRING,
                required=False,
                default="csv",
                enum=["csv", "excel"],
                example="csv",
            ),
        ],
        responses={
            200: openapi.Response(
                description="Scorecard CSV file download",
                examples={
                    "text/csv": 'Segment_ID,Source,Target,TB_Matches,Target_Final,Rationale,Error_1_Category,Error_1_Severity,Error_2_Category,Error_2_Severity,Error_3_Category,Error_3_Severity\n1,"Hello","Bonjour","TB matches:\n  • Source term: hello\n    Target term: bonjour","Bonjour","No errors found","","","","","",""\n'
                },
            ),
            400: openapi.Response(description="Bad request - Invalid parameters"),
            404: openapi.Response(description="Job not found"),
            500: openapi.Response(description="Internal server error"),
        },
        tags=["Score Card"],
    )
    def get(self, request, job_id):
        """
        Generate and download scorecard CSV for the specified job
        """
        try:
            # Get query parameters
            result_type = request.GET.get("result_type", "ai_results")
            format_type = request.GET.get(
                "output_format", "csv"
            )  # Changed from 'format' to 'output_format'

            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)
            # Generate and return file
            success, message, response = ScorecardService.generate_scorecard(
                job_id, result_type, format_type
            )
            if success:
                logger.info(
                    f"Generated scorecard download for job {job_id}, type {result_type}"
                )
                return response
            else:
                return Response(
                    {"success": False, "error": message},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            logger.error(f"Error in scorecard API for job {job_id}: {str(e)}")
            return Response(
                {
                    "success": False,
                    "error": f"Internal server error: {str(e)}",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ScorecardPreviewAPIView(APIView):
    """
    Preview scorecard data as JSON instead of downloading a file.
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Preview Scorecard (JSON)",
        operation_description="""
        Returns scorecard data as JSON for preview purposes.
        Same data as the download endpoint but returned as structured JSON.

        **Query Parameters:**
        - `result_type`: ai_results (default), first_review_results, translator_results, reviewer2_results, arbitrator_results
        - `page`: Page number (default: 1)
        - `page_size`: Number of rows per page (default: 50, max: 200)
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id", openapi.IN_PATH,
                description="ID of the job", type=openapi.TYPE_INTEGER, required=True,
            ),
            openapi.Parameter(
                "result_type", openapi.IN_QUERY,
                description="Type of results to preview",
                type=openapi.TYPE_STRING, required=False, default="ai_results",
                enum=["ai_results", "first_review_results", "translator_results", "reviewer2_results", "arbitrator_results"],
            ),
            openapi.Parameter(
                "page", openapi.IN_QUERY,
                description="Page number", type=openapi.TYPE_INTEGER, required=False, default=1,
            ),
            openapi.Parameter(
                "page_size", openapi.IN_QUERY,
                description="Rows per page (max 200)", type=openapi.TYPE_INTEGER, required=False, default=50,
            ),
        ],
        responses={
            200: openapi.Response(description="Scorecard preview data"),
            400: openapi.Response(description="Bad request"),
            404: openapi.Response(description="Job not found"),
        },
        tags=["Score Card"],
    )
    def get(self, request, job_id):
        try:
            result_type = request.GET.get("result_type", "ai_results")
            page = max(1, int(request.GET.get("page", 1)))
            page_size = min(200, max(1, int(request.GET.get("page_size", 50))))

            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            if not ScorecardService.is_valid_type(result_type):
                return Response(
                    {"success": False, "error": f"Invalid result_type: {result_type}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            generator = ScorecardService._generators[result_type]()
            headers = generator.get_headers()
            all_data = generator.get_data(job)

            total_rows = len(all_data)
            total_pages = max(1, -(-total_rows // page_size))  # ceil division
            start = (page - 1) * page_size
            end = start + page_size
            page_data = all_data[start:end]

            rows = []
            for item in page_data:
                formatted = generator.format_row(item)
                rows.append(dict(zip(headers, formatted, strict=False)))

            return Response({
                "success": True,
                "data": {
                    "job_id": job.id,
                    "job_name": job.name,
                    "result_type": result_type,
                    "headers": headers,
                    "rows": rows,
                    "pagination": {
                        "page": page,
                        "page_size": page_size,
                        "total_rows": total_rows,
                        "total_pages": total_pages,
                    },
                },
            })

        except Exception as e:
            logger.error(f"Error in scorecard preview for job {job_id}: {str(e)}")
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ErrorReportPreviewAPIView(APIView):
    """
    Preview error report data as JSON instead of downloading a file.
    Shows the processed file data with original vs updated targets and error details.
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Preview Error Report (JSON)",
        operation_description="""
        Returns error report data as JSON for preview purposes.
        Shows segments with their AI processing results including errors, edited targets, and rationales.

        **Query Parameters:**
        - `file_type`: Type of processed results to preview (default: ai_processed)
        - `page`: Page number (default: 1)
        - `page_size`: Rows per page (default: 50, max: 200)
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id", openapi.IN_PATH,
                description="ID of the job", type=openapi.TYPE_INTEGER, required=True,
            ),
            openapi.Parameter(
                "file_type", openapi.IN_QUERY,
                description="Type of processed results",
                type=openapi.TYPE_STRING, required=False, default="ai_processed",
                enum=["ai_processed", "first_review_processed", "translator_processed", "reviewer2_processed", "arbitrator_processed"],
            ),
            openapi.Parameter(
                "page", openapi.IN_QUERY,
                description="Page number", type=openapi.TYPE_INTEGER, required=False, default=1,
            ),
            openapi.Parameter(
                "page_size", openapi.IN_QUERY,
                description="Rows per page (max 200)", type=openapi.TYPE_INTEGER, required=False, default=50,
            ),
        ],
        responses={
            200: openapi.Response(description="Error report preview data"),
            400: openapi.Response(description="Bad request"),
            404: openapi.Response(description="Job not found or no results"),
        },
        tags=["File Download"],
    )
    def get(self, request, job_id):
        try:
            file_type = request.query_params.get("file_type", "ai_processed").lower()
            page = max(1, int(request.GET.get("page", 1)))
            page_size = min(200, max(1, int(request.GET.get("page_size", 50))))

            valid_types = [
                "ai_processed", "first_review_processed",
                "translator_processed", "reviewer2_processed", "arbitrator_processed",
            ]
            if file_type not in valid_types:
                return Response(
                    {"success": False, "error": f"Invalid file_type. Must be one of: {valid_types}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Build result rows from DB based on file_type
            rows, headers = self._get_report_data(job, file_type)

            total_rows = len(rows)
            total_pages = max(1, -(-total_rows // page_size))
            start = (page - 1) * page_size
            end = start + page_size
            page_rows = rows[start:end]

            return Response({
                "success": True,
                "data": {
                    "job_id": job.id,
                    "job_name": job.name,
                    "file_type": file_type,
                    "headers": headers,
                    "rows": page_rows,
                    "pagination": {
                        "page": page,
                        "page_size": page_size,
                        "total_rows": total_rows,
                        "total_pages": total_pages,
                    },
                },
            })

        except Exception as e:
            logger.error(f"Error in error report preview for job {job_id}: {str(e)}")
            return Response(
                {"success": False, "error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _get_report_data(self, job, file_type):
        """Build preview rows by reading the original file (same as download) and
        overlaying AI processing results and review stage data."""

        # ── Step 1: Read the original file into a DataFrame ──
        file_upload = job.file_upload
        df = None

        if file_upload and file_upload.file_source and default_storage.exists(file_upload.file_source.name):
            file_ext = Path(file_upload.file_name).suffix.lower()
            try:
                tmp = tempfile.NamedTemporaryFile(suffix=file_ext, delete=False)
                try:
                    with default_storage.open(file_upload.file_source.name, "rb") as f:
                        tmp.write(f.read())
                        tmp.flush()
                        tmp.close()

                    # Reuse the same parser the download endpoint uses
                    file_ext_lower = file_ext.lower()
                    if file_ext_lower in [".csv"]:
                        df = pd.read_csv(tmp.name)
                    elif file_ext_lower in [".tsv"]:
                        df = pd.read_csv(tmp.name, delimiter="\t")
                    elif file_ext_lower in [".xlsx", ".xls"]:
                        df = pd.read_excel(tmp.name)
                    elif file_ext_lower in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                        xliff_map = {
                            ".xliff": "xliff", ".xlf": "xliff",
                            ".mqxliff": "mqxliff", ".sdlxliff": "sdlxliff",
                            ".mxliff": "mxliff", ".xtmxliff": "xtmxliff",
                        }
                        ft = xliff_map.get(file_ext_lower)
                        if ft:
                            parse_file, _, _ = FileParserService.get_file_processor(ft)
                            df = parse_file(tmp.name)
                finally:
                    try:
                        os.unlink(tmp.name)
                    except Exception:
                        pass
            except Exception:
                logger.exception(f"Error reading original file for preview (job {job.id})")
                df = None

        # ── Step 2: Resolve source / target column names ──
        source_col = None
        target_col = None

        if df is not None and not df.empty:
            # Source column
            src = job.source_column
            if src and src in df.columns:
                source_col = src
            else:
                for candidate in ["Source", "source", "source_text", "Source Text", "Original Source"]:
                    if candidate in df.columns:
                        source_col = candidate
                        break

            # Target column
            tgt = job.target_column
            if tgt and tgt in df.columns:
                target_col = tgt
            else:
                for candidate in ["Target", "target", "target_text", "Target Text"]:
                    if candidate in df.columns:
                        target_col = candidate
                        break

        # ── Step 3: Build file rows list (1-based segment_order → source, target) ──
        file_rows = {}
        if df is not None and not df.empty:
            for idx, row in df.iterrows():
                seg_order = idx + 1  # 1-based segment order
                file_rows[seg_order] = {
                    "source": str(row.get(source_col, "")) if source_col else "",
                    "target": str(row.get(target_col, "")) if target_col else "",
                }

        # ── Step 4: Load DB data ──
        ai_map = {
            res.segment_order: res
            for res in AIProcessingResult.objects.filter(
                job=job, processing_status="completed", is_deleted=False
            )
        }

        fr_map = {}
        tr_map = {}
        r2_map = {}
        ar_map = {}

        if file_type in ["first_review_processed", "translator_processed", "reviewer2_processed", "arbitrator_processed"]:
            fr_map = {
                fr.segment_order: fr
                for fr in FirstReview.objects.filter(job=job, is_deleted=False)
            }
        if file_type in ["translator_processed", "reviewer2_processed", "arbitrator_processed"]:
            tr_map = {
                tr.segment_order: tr
                for tr in Translation.objects.filter(job=job, is_deleted=False)
            }
        if file_type in ["reviewer2_processed", "arbitrator_processed"]:
            r2_map = {
                r2.segment_order: r2
                for r2 in Reviewer2.objects.filter(job=job, is_deleted=False)
            }
        if file_type == "arbitrator_processed":
            ar_map = {
                ar.segment_order: ar
                for ar in Arbitrator.objects.filter(job=job, is_deleted=False)
            }

        # ── Step 5: Determine iteration source ──
        # Prefer file rows (matches the download exactly).
        # Fall back to LQASegment, then AIProcessingResult.
        if file_rows:
            all_segment_orders = sorted(file_rows.keys())
        else:
            seg_orders = set(
                LQASegment.objects.filter(job=job)
                .values_list("segment_order", flat=True)
            )
            if not seg_orders:
                seg_orders = set(ai_map.keys())
            if not seg_orders:
                return [], []
            all_segment_orders = sorted(seg_orders)

        # ── Step 6: Build headers ──
        base_headers = [
            "segment_order", "source", "original_target", "edited_target",
            "error_1_category", "error_1_severity",
            "error_2_category", "error_2_severity",
            "error_3_category", "error_3_severity",
            "rationale_1", "rationale_2", "rationale_3", "lqa_status",
        ]

        extra_headers = []
        if file_type == "first_review_processed":
            extra_headers = ["review_action", "review_target"]
        elif file_type == "translator_processed":
            extra_headers = ["review_action", "translator_target", "translator_comment"]
        elif file_type == "reviewer2_processed":
            extra_headers = ["review_action", "reviewer2_action", "reviewer2_target", "reviewer2_comment"]
        elif file_type == "arbitrator_processed":
            extra_headers = ["review_action", "reviewer2_action", "arbitrator_action", "arbitrator_target", "arbitrator_comment"]

        headers = base_headers + extra_headers

        # ── Step 7: Build rows ──
        rows = []
        for segment_order in all_segment_orders:
            res = ai_map.get(segment_order)
            file_row = file_rows.get(segment_order)

            # Source/target: prefer AI result, fall back to file data
            if res:
                source = res.original_source or (file_row["source"] if file_row else "")
                original_target = res.original_target or (file_row["target"] if file_row else "")
            elif file_row:
                source = file_row["source"]
                original_target = file_row["target"]
            else:
                source = ""
                original_target = ""

            row = {
                "segment_order": segment_order,
                "source": source,
                "original_target": original_target,
                "edited_target": (res.edited_target if res else "") or "",
                "error_1_category": (res.error_1_category if res else "") or "",
                "error_1_severity": (res.error_1_severity if res else "") or "",
                "error_2_category": (res.error_2_category if res else "") or "",
                "error_2_severity": (res.error_2_severity if res else "") or "",
                "error_3_category": (res.error_3_category if res else "") or "",
                "error_3_severity": (res.error_3_severity if res else "") or "",
                "rationale_1": (res.rationale_1 or res.rationale if res else "") or "",
                "rationale_2": (res.rationale_2 if res else "") or "",
                "rationale_3": (res.rationale_3 if res else "") or "",
                "lqa_status": (res.lqa_status if res else "") or "",
            }

            fr = fr_map.get(segment_order)
            tr = tr_map.get(segment_order)
            r2 = r2_map.get(segment_order)
            ar = ar_map.get(segment_order)

            if file_type == "first_review_processed":
                row["review_action"] = (getattr(fr, "action", "") or "") if fr else ""
                row["review_target"] = (fr.get_final_target_text() if fr else "") or ""
            elif file_type == "translator_processed":
                row["review_action"] = (getattr(fr, "action", "") or "") if fr else ""
                row["translator_target"] = (tr.get_final_target_text() if tr else "") or ""
                row["translator_comment"] = (tr.comment if tr else "") or ""
            elif file_type == "reviewer2_processed":
                row["review_action"] = (getattr(fr, "action", "") or "") if fr else ""
                row["reviewer2_action"] = (getattr(r2, "action", "") or "") if r2 else ""
                row["reviewer2_target"] = (r2.get_final_target_text() if r2 else "") or ""
                row["reviewer2_comment"] = (r2.comments if r2 else "") or ""
            elif file_type == "arbitrator_processed":
                row["review_action"] = (getattr(fr, "action", "") or "") if fr else ""
                row["reviewer2_action"] = (getattr(r2, "action", "") or "") if r2 else ""
                row["arbitrator_action"] = (getattr(ar, "action", "") or "") if ar else ""
                row["arbitrator_target"] = (ar.get_final_target_text() if ar else "") or ""
                row["arbitrator_comment"] = (ar.comments if ar else "") or ""

            rows.append(row)

        return rows, headers


class TranslationPagination(PageNumberPagination):
    """Custom pagination for translation lists"""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class TranslationAPIView(APIView):
    """API View for Translation operations"""

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "translator"
    pagination_class = TranslationPagination

    @swagger_auto_schema(
        tags=["Translator"],
        operation_description="""
        **Get Translations for a Job (Paginated)**
       
        Retrieve all segments that the translator should review for a specific job. This includes:
        - Segments that were accepted or edited in the first review stage
        - Both processed segments (with existing Translation records) and unprocessed segments
        - Unprocessed segments are shown with action='pending'
        - Results are paginated for better performance
       
        **Query Parameters:**
        - action: Filter by translation action (accept, reject, pending)
        - first_review: Filter by first review ID
        - segment_order: Filter by specific segment order
        - page: Page number for pagination (default: 1)
        - page_size: Results per page (default: 20, max: 100)
       
        **Response includes:**
        - Paginated results with count, next, previous URLs
        - First review data and error information
        - Translation status and comment
        """,
        manual_parameters=[
            openapi.Parameter(
                "action",
                openapi.IN_QUERY,
                description="Filter by translation action",
                type=openapi.TYPE_STRING,
                enum=["accept", "reject", "edit", "pending"],
            ),
            openapi.Parameter(
                "first_review",
                openapi.IN_QUERY,
                description="Filter by first review ID",
                type=openapi.TYPE_INTEGER,
            ),
            openapi.Parameter(
                "segment_order",
                openapi.IN_QUERY,
                description="Filter by specific segment order",
                type=openapi.TYPE_INTEGER,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination (default: 1)",
                type=openapi.TYPE_INTEGER,
                example=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of results per page (default: 20, max: 100)",
                type=openapi.TYPE_INTEGER,
                example=20,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Translations retrieved successfully",
                examples={
                    "application/json": {
                        "count": 25,
                        "next": "http://example.com/api/lqa/translations/102/?page=2",
                        "previous": None,
                        "results": [
                            {
                                "id": 5,
                                "job": 102,
                                "segment_order": 1,
                                "action": "pending",
                                "first_review_action": "accept",
                                "first_review_rationale": "Translation looks good",
                                "error_1_category": "terminology",
                                "error_1_severity": "minor",
                                "error_2_category": None,
                                "error_2_severity": None,
                                "error_3_category": None,
                                "error_3_severity": None,
                                "comment": None,
                                "translated_at": None,
                            }
                        ],
                    }
                },
            ),
            404: openapi.Response(description="Job not found"),
        },
    )
    def get(self, request, job_id):
        """Get all translations for a job"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Get all segments that the translator should see:
            # 1. All segments accepted/edited by FirstReviewer
            # 2. Include existing Translation records for segments already processed

            # Get all FirstReview segments where at least one error was confirmed (accept/edit).
            # Per-error action_N fields are checked to catch segments with mixed decisions:
            # e.g., action_1=accept + action_2=reject → segment action becomes "reject"
            # even though error_1 was confirmed. Those accepted errors must still reach
            # the translator.
            eligible_first_reviews = FirstReview.objects.filter(
                job=job, is_deleted=False
            ).filter(
                Q(action__in=["accept", "edit"])
                | Q(action_1__in=["accept", "edit"])
                | Q(action_2__in=["accept", "edit"])
                | Q(action_3__in=["accept", "edit"])
            ).select_related("reviewer", "ai_processing_result")

            # Get existing Translation records for this job
            existing_translations = Translation.objects.filter(
                job=job, is_deleted=False
            ).select_related(
                "translator", "first_review", "first_review__ai_processing_result"
            )

            # Build list of all segments the translator should see
            all_segments = []

            # Add existing translations
            for translation in existing_translations:
                if translation.first_review in eligible_first_reviews:
                    all_segments.append(translation)

            # Add segments that don't have Translation records yet
            existing_first_review_ids = set(
                existing_translations.values_list("first_review_id", flat=True)
            )
            for first_review in eligible_first_reviews:
                if first_review.id not in existing_first_review_ids:
                    # Create unsaved Translation object for segments not yet processed
                    translation = Translation(
                        job=job,
                        segment_order=first_review.segment_order,
                        first_review=first_review,
                        translator=None,
                        action="pending",  # Not processed yet
                        is_deleted=False,
                    )
                    all_segments.append(translation)

            # Sort by segment_order
            all_segments.sort(key=lambda x: x.segment_order)

            # Apply filters
            action = request.query_params.get("action")
            if action:
                if action not in ["accept", "reject", "pending"]:
                    return Response(
                        {
                            "error": "Invalid action parameter. Must be: accept, reject, or pending"
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                all_segments = [seg for seg in all_segments if seg.action == action]

            first_review = request.query_params.get("first_review")
            if first_review:
                try:
                    first_review_id = int(first_review)
                    all_segments = [
                        seg
                        for seg in all_segments
                        if seg.first_review and seg.first_review.id == first_review_id
                    ]
                except (ValueError, TypeError):
                    return Response(
                        {"error": "Invalid first_review parameter"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            segment_order = request.query_params.get("segment_order")
            if segment_order:
                try:
                    segment_order = int(segment_order)
                    all_segments = [
                        seg
                        for seg in all_segments
                        if seg.segment_order == segment_order
                    ]
                except (ValueError, TypeError):
                    return Response(
                        {"error": "Invalid segment_order parameter"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Apply pagination
            paginator = self.pagination_class()
            paginated_queryset = paginator.paginate_queryset(all_segments, request)

            # Serialize results
            serializer = TranslationListSerializer(paginated_queryset, many=True)

            # Get job metadata
            source_lang = (
                getattr(job.source_language, "code", None)
                if hasattr(job, "source_language") and job.source_language
                else None
            )
            target_lang = (
                getattr(job.target_language, "code", None)
                if hasattr(job, "target_language") and job.target_language
                else None
            )

            # Get paginated response and add job metadata
            response = paginator.get_paginated_response(serializer.data)
            response.data['job_name'] = getattr(job, "name", f"Job {job.id}")
            response.data['source_language'] = source_lang
            response.data['target_language'] = target_lang
            response.data['languages'] = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
            response.data['counts'] = compute_segment_error_counts(
                TranslationListSerializer(), all_segments
            )

            return response

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        tags=["Translator"],
        operation_description="""
        **Create or Update Translation**

        Create a new translation or update an existing one for a segment. This endpoint allows translators
        to submit their decisions (accept/reject) for segments that were accepted or edited in first review.
        The API can be called multiple times for the same segment - subsequent calls will update the existing translation.
       
        **Required Fields:**
        - segment_id: ID of the segment being translated (required)
        - action: Action taken (accept, reject) (required)
       
        **Auto-Assigned:**
        - translator: Automatically assigned from request context
       
        **Optional Fields:**
        - comment: Translator comment (visible to next reviewer)
       
        **Data Flow:**
        - Only segments with first review action 'accept' or 'edit' are available for translation
        - segment_id must correspond to a segment that has been accepted or edited by first reviewer
        - Translator sees first review's final target text and rationale
        - Comments are visible to next reviewer (review2)
       
        **Note:** Use GET /lqa/translations/{job_id}/segments/ to see which segments are available for translation
        """,
        request_body=TranslationCreateBySegmentSerializer,
        responses={
            200: openapi.Response(description="Translation updated successfully"),
            201: openapi.Response(description="Translation created successfully"),
            400: openapi.Response(description="Bad request - Invalid data"),
            404: openapi.Response(description="First review not found"),
        },
    )
    def post(self, request, job_id):
        """Create or update a translation"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Get segment_id from request data
            segment_id = request.data.get("segment_id")
            if not segment_id:
                return Response(
                    {"success": False, "error": "segment_id is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Use simplified serializer to handle all validation and creation
            serializer = TranslationCreateBySegmentSerializer(
                data=request.data, context={"request": request, "job": job}
            )

            if serializer.is_valid():
                translation = serializer.save()

                # Check if this was an update or create
                is_update = (
                    hasattr(serializer, "_existing_translation")
                    and serializer._existing_translation
                )

                return Response(
                    {
                        "success": True,
                        "data": TranslationListSerializer(translation).data,
                        "message": (
                            "Translation updated successfully"
                            if is_update
                            else "Translation created successfully"
                        ),
                    },
                    status=status.HTTP_200_OK if is_update else status.HTTP_201_CREATED,
                )
            else:
                return Response(
                    {"success": False, "error": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SubmitTranslationAPIView(APIView):
    """API View for submitting translation and advancing job stage"""

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "translator"

    @swagger_auto_schema(
        tags=["Translator"],
        operation_description="""
        **Submit Translation and Advance Job Stage**
       
        Submit all translations for a job and advance the job to the next stage (reviewer2).
        This endpoint will:
        1. Set job.translator_status to 'completed'
        2. Set job.stages to 'review2'
        3. Set job.reviewer_2_status to 'assigned' if reviewer is assigned, otherwise 'pending'
       
        Also supports PM retroactive changes - if the job has already progressed
        past Translator stage, this will recalculate scores for all downstream stages.
       
        If there are no segments that need translation (all first reviews were rejected),
        the job will be marked as completed.
        """,
        responses={
            200: openapi.Response(
                description="Translation submitted and job advanced successfully"
            ),
            404: openapi.Response(description="Job not found"),
            400: openapi.Response(description="No translations found for this job"),
        },
    )
    def post(self, request, job_id):
        """Submit translation and advance job stage"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Check if first review is completed
            status_data = get_job_status_data(job)

            if status_data["all_stages"]["reviewer_1"]["status"] != "completed":
                return Response(
                    {
                        "success": False,
                        "error": "Translation can only be submitted when first review is completed",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Check if this is a retroactive change (job has progressed past Translator)
            is_retroactive = status_data["current_stage"] != "Translator"
           
            if is_retroactive:
                # PM retroactive change - just recalculate scores, don't change job stage
                from apps.lqa.services.pm_retroactive_service import ScoreRecalculationService
               
                recalculated_scores = ScoreRecalculationService.recalculate_from_translation(job)
               
                return Response(
                    {
                        "success": True,
                        "message": "Translation changes applied and scores recalculated",
                        "is_retroactive": True,
                        "recalculated_scores": recalculated_scores,
                        "data": {
                            "job_id": job.id,
                            "status": job.status,
                            "stages": job.stages,
                            "translator_status": job.translator_status,
                            "reviewer_2_status": job.reviewer_2_status,
                            "arbitrator_status": job.arbitrator_status,
                        },
                    },
                    status=status.HTTP_200_OK,
                )

            # Normal flow - job is at Translator stage
            # Use StageCompletionService to handle automatic stage progression/skipping
            from apps.lqa.services.stage_completion_service import (
                StageCompletionService,
            )

            StageCompletionService.complete_translator_stage(job)

            # Refresh to get updated status
            job.refresh_from_db()

            return Response(
                {
                    "success": True,
                    "message": "Translation submitted successfully",
                    "data": {
                        "job_id": job.id,
                        "status": job.status,
                        "stages": job.stages,
                        "translator_status": job.translator_status,
                        "reviewer_2_status": job.reviewer_2_status,
                        "arbitrator_status": job.arbitrator_status,
                    },
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class TranslationBySegmentAPIView(APIView):
    """API View for Translation operations by segment"""

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
    required_job_role = "translator"

    @swagger_auto_schema(
        tags=["Translator"],
        operation_description="""
        **Get Translation for a Specific Segment**
       
        Retrieve the translation for a specific segment in a job.
        Only shows segments that were accepted or edited in the first review stage.
        """,
        responses={
            200: openapi.Response(description="Translation retrieved successfully"),
            404: openapi.Response(description="Job, segment, or translation not found"),
        },
    )
    def get(self, request, job_id, segment_order):
        """Get translation for a specific segment"""
        try:
            # Validate job exists
            job = get_object_or_404(Job, id=job_id, is_deleted=False)

            # Get translation for this segment
            translation = (
                Translation.objects.filter(
                    job=job, segment_order=segment_order, is_deleted=False
                )
                .select_related(
                    "translator", "first_review", "first_review__ai_processing_result"
                )
                .first()
            )

            if not translation:
                # If no translation exists yet, return a pending virtual record
                fr = (
                    FirstReview.objects.filter(
                        job=job,
                        segment_order=segment_order,
                        is_deleted=False,
                        action__in=["accept", "edit"],
                    )
                    .select_related("ai_processing_result")
                    .first()
                )

                if not fr:
                    return Response(
                        {
                            "success": False,
                            "error": f"Translation not found for segment {segment_order} in job {job_id}",
                        },
                        status=status.HTTP_404_NOT_FOUND,
                    )

                ai = fr.ai_processing_result
                data = {
                    "id": None,
                    "job": job.id,
                    "segment_order": fr.segment_order,
                    "first_review": fr.id,
                    "translator_name": None,
                    "action": "pending",
                    "action_display": "Pending",
                    "segment_status": "pending",
                    "source_text": ai.original_source if ai else None,
                    "target_text": ai.original_target if ai else None,
                    "edited_target": (
                        fr.get_final_target_text()
                        if hasattr(fr, "get_final_target_text")
                        else None
                    ),
                    "rationale": fr.rationale_1 or (ai.rationale_1 if ai else None),
                    "rationale_1": fr.rationale_1 or (ai.rationale_1 if ai else None),
                    "rationale_2": fr.rationale_2 or (ai.rationale_2 if ai else None),
                    "rationale_3": fr.rationale_3 or (ai.rationale_3 if ai else None),
                    "first_review_action": fr.action,
                    "action_1": "pending",
                    "error_1_is_error": review_error_action_to_disabled_flag(fr, 1),
                    "error_1_category": fr.error_1_category
                    or (ai.error_1_category if ai else None),
                    "error_1_severity": fr.error_1_severity
                    or (ai.error_1_severity if ai else None),
                    "action_2": "pending",
                    "error_2_is_error": review_error_action_to_disabled_flag(fr, 2),
                    "error_2_category": fr.error_2_category
                    or (ai.error_2_category if ai else None),
                    "error_2_severity": fr.error_2_severity
                    or (ai.error_2_severity if ai else None),
                    "action_3": "pending",
                    "error_3_is_error": review_error_action_to_disabled_flag(fr, 3),
                    "error_3_category": fr.error_3_category
                    or (ai.error_3_category if ai else None),
                    "error_3_severity": fr.error_3_severity
                    or (ai.error_3_severity if ai else None),
                    "comment": None,
                    "translated_at": None,
                }
            else:
                # Serialize result
                serializer = TranslationListSerializer(translation)
                data = serializer.data

            # Add navigation metadata
            all_orders, completed = _get_translation_segment_orders(job)
            data.update(_compute_segment_navigation(all_orders, completed, segment_order))
            return Response(data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# ── Cost Estimation Views ───────────────────────────────────────────


class CostEstimationAPIView(APIView):
    """
    Estimate AI processing costs for translation files.

    Accepts file uploads (single or multiple) or direct word counts,
    and returns estimated costs across all available AI models.

    POST /api/lqa/cost-estimate/
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @swagger_auto_schema(
        tags=["Cost Estimation"],
        operation_summary="Estimate AI Processing Cost",
        operation_description="""
        Upload one or more translation files (or provide word counts directly)
        to get estimated AI processing costs across all available models.

        **Mode 1 - File Upload:**
        Send files via multipart form data. Supported formats:
        XLSX, XLS, CSV, TSV, XLIFF, MQXLIFF, SDLXLIFF, XTMXLIFF.

        **Mode 2 - Direct Word Count:**
        Send source_word_count, target_word_count, and total_segments.

        **Optional Parameters:**
        - source_column / target_column: Column names for XLSX/CSV (default: Source/Target)
        - source_language / target_language: ISO codes for language-aware token estimation
        """,
        manual_parameters=[
            openapi.Parameter(
                "files",
                openapi.IN_FORM,
                description="Translation file(s) to analyze",
                type=openapi.TYPE_FILE,
            ),
            openapi.Parameter(
                "word_count",
                openapi.IN_FORM,
                description="Total word count of the file (alternative to uploading files). Accepts scientific notation (e.g. 1e+22).",
                type=openapi.TYPE_NUMBER,
            ),
            openapi.Parameter(
                "source_column",
                openapi.IN_FORM,
                description="Source column name for XLSX/CSV (default: Source)",
                type=openapi.TYPE_STRING,
            ),
            openapi.Parameter(
                "target_column",
                openapi.IN_FORM,
                description="Target column name for XLSX/CSV (default: Target)",
                type=openapi.TYPE_STRING,
            ),
            openapi.Parameter(
                "source_language",
                openapi.IN_FORM,
                description="ISO source language code (e.g., en, zh, ar)",
                type=openapi.TYPE_STRING,
            ),
            openapi.Parameter(
                "target_language",
                openapi.IN_FORM,
                description="ISO target language code (e.g., de, ja, ru)",
                type=openapi.TYPE_STRING,
            ),
        ],
        responses={
            200: CostEstimationResponseSerializer,
            400: "Validation error",
            500: "Internal server error",
        },
    )
    def post(self, request):
        """Handle cost estimation request."""
        files = request.FILES.getlist("files")

        serializer = CostEstimationRequestSerializer(data=request.data)
        if not serializer.is_valid():
            # If only error is about files and we have files from request.FILES, skip it
            if not files:
                return Response(
                    {"success": False, "errors": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        validated = serializer.validated_data if serializer.is_valid() else request.data

        # Build the segment filter from validated data when available, falling
        # back to request.data for the file-mode path (where the serializer may
        # have skipped validation because files came through request.FILES).
        def _seg_value(key, caster, default):
            raw = (
                validated.get(key)
                if isinstance(validated, dict) and key in validated
                else request.data.get(key, default)
            )
            try:
                return caster(raw) if raw is not None and raw != "" else default
            except (TypeError, ValueError):
                return default

        initial_row = _seg_value("initial_row_number", int, 0)
        final_row = _seg_value("final_row_number", int, 0)
        pct = _seg_value("percentage", float, 0.0)
        num_words = _seg_value("number_of_words", int, 0)

        # If the caller didn't explicitly send `all_segment`, infer it from the
        # other filter fields: any non-zero filter means "apply this subset",
        # not "price the whole file". This matches user intent for clients (and
        # Postman testers) who forget the flag, while still honoring an explicit
        # `all_segment=true` when sent alongside leftover filter values
        # (mirrors the Job model's documented contract: all_segment wins).
        if "all_segment" in request.data:
            all_segment = _seg_value(
                "all_segment",
                lambda v: str(v).lower() not in ("false", "0", "no"),
                True,
            )
        else:
            all_segment = not (initial_row or final_row or pct or num_words)

        segment_filter = {
            "all_segment": all_segment,
            "initial_row_number": initial_row,
            "final_row_number": final_row,
            "percentage": pct,
            "number_of_words": num_words,
        }

        try:
            if files:
                result = CostEstimationService.estimate_from_files(
                    files=files,
                    source_column=request.data.get("source_column", "Source"),
                    target_column=request.data.get("target_column", "Target"),
                    source_language=request.data.get("source_language"),
                    target_language=request.data.get("target_language"),
                    segment_filter=segment_filter,
                )
            elif validated.get("file_upload_id"):
                # Fast path: file is already on the server. No re-upload, no
                # temp file, and (for full-file estimates) no parse — counts
                # are read from the cached headers populated at upload time.
                result = CostEstimationService.estimate_from_file_upload(
                    file_upload_id=int(validated["file_upload_id"]),
                    source_column=request.data.get("source_column", "Source"),
                    target_column=request.data.get("target_column", "Target"),
                    source_language=validated.get("source_language"),
                    target_language=validated.get("target_language"),
                    segment_filter=segment_filter,
                )
            elif validated.get("word_count"):
                result = CostEstimationService.estimate_from_word_count(
                    word_count=int(validated["word_count"]),
                    source_language=validated.get("source_language"),
                    target_language=validated.get("target_language"),
                    segment_filter=segment_filter,
                )
            else:
                return Response(
                    {"success": False, "error": "Provide one of: 'files', 'file_upload_id', or 'word_count'."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response({"success": True, "data": result})

        except ValueError as e:
            return Response(
                {"success": False, "error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.exception("Cost estimation failed: %s", e)
            return Response(
                {"success": False, "error": "Cost estimation failed. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class JobCostEstimationAPIView(APIView):
    """
    Estimate AI processing cost for an existing Job, using the file already
    uploaded during the job-creation wizard and a specific (provider, model)
    pair for each of the two agents.

    GET /api/lqa/jobs/<job_id>/cost-estimate/
        ?agent1_provider=&agent1_model=&agent2_provider=&agent2_model=
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["Cost Estimation"],
        operation_summary="Estimate Job Cost for Selected Agent Models",
        operation_description=(
            "Returns per-agent estimated cost and combined total for a job, "
            "using the file already stored on the job and the specified "
            "models for Agent 1 and Agent 2."
        ),
        manual_parameters=[
            openapi.Parameter(
                "agent1_provider", openapi.IN_QUERY,
                description="Provider for Agent 1 (e.g. anthropic, openai, google)",
                type=openapi.TYPE_STRING, required=True,
            ),
            openapi.Parameter(
                "agent1_model", openapi.IN_QUERY,
                description="Model name for Agent 1 (e.g. claude-sonnet-4-6)",
                type=openapi.TYPE_STRING, required=True,
            ),
            openapi.Parameter(
                "agent2_provider", openapi.IN_QUERY,
                description="Provider for Agent 2",
                type=openapi.TYPE_STRING, required=True,
            ),
            openapi.Parameter(
                "agent2_model", openapi.IN_QUERY,
                description="Model name for Agent 2",
                type=openapi.TYPE_STRING, required=True,
            ),
        ],
        responses={
            200: "Per-agent and combined cost estimate",
            400: "Missing params, no file on job, or pricing unavailable",
            404: "Job not found",
            500: "Internal server error",
        },
    )
    def get(self, request, job_id):
        job = get_object_or_404(Job, id=job_id, is_deleted=False)

        required = [
            "agent1_provider",
            "agent1_model",
            "agent2_provider",
            "agent2_model",
        ]
        params = {k: request.query_params.get(k, "").strip() for k in required}
        missing = [k for k, v in params.items() if not v]
        if missing:
            return Response(
                {
                    "success": False,
                    "error": f"Missing query params: {', '.join(missing)}",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = CostEstimationService.estimate_for_job_agents(job=job, **params)
            return Response({"success": True, "data": result})
        except ValueError as e:
            return Response(
                {"success": False, "error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.exception("Job cost estimation failed for job %s: %s", job_id, e)
            return Response(
                {"success": False, "error": "Cost estimation failed."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ModelPricingListAPIView(APIView):
    """
    List current pricing for all AI models.

    GET /api/lqa/model-pricing/
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["Cost Estimation"],
        operation_summary="List Model Pricing",
        operation_description="Get current pricing data for all AI models.",
        manual_parameters=[
            openapi.Parameter(
                "provider",
                openapi.IN_QUERY,
                description="Filter by provider (openai, anthropic, google)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
        responses={200: ModelPricingSerializer(many=True)},
    )
    def get(self, request):
        """Return current model pricing data."""
        provider = request.query_params.get("provider")

        if provider:
            pricing_records = PricingService.get_pricing_by_provider(
                provider.lower().strip()
            )
        else:
            pricing_records = PricingService.get_all_pricing()

        serializer = ModelPricingSerializer(pricing_records, many=True)

        return Response({
            "success": True,
            "data": serializer.data,
            "count": len(serializer.data),
        })


# --------------------------------------------------------------------------- #
# v2 bulk file-upload view                                                     #
# --------------------------------------------------------------------------- #


class BulkFileUploadV2View(APIView):
    """POST /api/lqa/file-upload/bulk/

    Accepts one or more multipart files under ``files``. Returns a
    FileUploadGroup with per-file parse_status. Per-file corruption is
    reported as ``parse_status='failed'`` + structured error — the request
    itself still returns 201 with partial results.

    Thin view: validates payload via serializer, delegates to
    FileParserServiceV2, returns serialized response.
    """

    parser_classes = [MultiPartParser]
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        from apps.lqa.processors.v2 import FileParseError
        from apps.lqa.serializers import (
            BulkFileUploadRequestV2Serializer,
            BulkFileUploadResponseV2Serializer,
        )
        from apps.lqa.services.file_parser_service_v2 import FileParserServiceV2

        serializer = BulkFileUploadRequestV2Serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            result = FileParserServiceV2.process_bulk_upload(
                files=serializer.validated_data["files"],
                user=request.user,
                include_hidden_rows=serializer.validated_data.get(
                    "include_hidden_rows", False
                ),
                include_repetition=serializer.validated_data.get(
                    "include_repetition", False
                ),
            )
        except FileParseError as exc:
            return Response(
                {
                    "error_code": exc.error_code,
                    "message": exc.message or str(exc),
                    "details": exc.details,
                },
                status=exc.http_status,
            )

        return Response(
            BulkFileUploadResponseV2Serializer(result).data,
            status=status.HTTP_201_CREATED,
        )


class FileMergerV2View(APIView):
    """POST /api/lqa/file-upload/merge/

    Combine N already-uploaded FileUpload rows of the same extension into a
    single new FileUpload row. Source rows are soft-archived (archived_at set,
    merged_into pointing at the new row); their bytes are reclaimed by the
    cleanup_archived_file_uploads cron after a retention window.
    """

    permission_classes = [IsAuthenticated]

    def get_swagger_tags(self):
        return ["File Management"]

    @swagger_auto_schema(
        operation_summary="Merge already-uploaded files into one",
        operation_description=(
            "Combine 2-50 previously uploaded FileUpload rows that share the "
            "same extension into a single new FileUpload row. The merged file "
            "behaves like any other upload in downstream flows; the source "
            "rows are soft-archived (filtered out of pickers, reclaimed from "
            "disk after 30 days). Constraints: same extension, same parse "
            "status (validated/parsed), same column headers for CSV/XLSX, "
            "same source-language and target-language for XLIFF/MQXLIFF."
        ),
        tags=["File Management"],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["file_ids"],
            properties={
                "file_ids": openapi.Schema(
                    type=openapi.TYPE_ARRAY,
                    items=openapi.Schema(type=openapi.TYPE_INTEGER),
                    description="2-50 FileUpload ids owned by the calling user. Order matters: the first file is used as the structural template.",
                    min_items=2,
                    max_items=50,
                ),
                "output_name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Optional filename for the merged file. Path components stripped; extension forced to match input. Defaults to merged_<uuid8>.<ext>.",
                ),
            },
            example={"file_ids": [12, 13, 14], "output_name": "combined.xlsx"},
        ),
        responses={
            200: openapi.Response(
                description="Merge succeeded; new FileUpload row created.",
                examples={
                    "application/json": {
                        "id": 42,
                        "file_name": "combined.xlsx",
                        "parse_status": "validated",
                        "format": "xlsx",
                        "headers": {
                            "format": "xlsx",
                            "sheets": {"Sheet1": {"columns": ["Source", "Target"], "segment_count": 850}},
                            "sheet_names": ["Sheet1"],
                            "total_words": 12345,
                            "total_segments": 850,
                            "merged_from_ids": [12, 13, 14],
                            "merge_files_count": 3,
                            "merge_segments_written": 850,
                        },
                        "file_size": "1.42 MB",
                        "total_words": 12345,
                        "merged_from_ids": [12, 13, 14],
                        "error": None,
                    }
                },
            ),
            400: openapi.Response(
                description=(
                    "Validation or merge error. The 'error.code' field is one of: "
                    "FILE_NOT_FOUND, MIXED_FORMATS, UNSUPPORTED_FORMAT, "
                    "INVALID_PARSE_STATUS, COLUMN_MISMATCH, LANGUAGE_MISMATCH, "
                    "MERGE_FAILED. DRF body-validation errors (fewer than 2 ids, "
                    "duplicate ids, etc.) return DRF's standard 400 shape."
                ),
                examples={
                    "application/json": {
                        "error": {
                            "code": "LANGUAGE_MISMATCH",
                            "message": "All files must share the same target language",
                            "details": {
                                "field": "target_language",
                                "values_by_file_id": {"12": "fr", "13": "es"},
                            },
                        }
                    }
                },
            ),
            401: "Authentication required",
        },
    )
    def post(self, request, *args, **kwargs):
        from apps.lqa.serializers import FileMergerRequestSerializer
        from apps.lqa.services.file_merger_service import (
            FileMergeError,
            FileMergerService,
        )

        serializer = FileMergerRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            result = FileMergerService.merge(
                file_ids=serializer.validated_data["file_ids"],
                user=request.user,
                output_name=serializer.validated_data.get("output_name"),
            )
        except FileMergeError as exc:
            return Response(
                {
                    "error": {
                        "code": exc.error_code,
                        "message": exc.message,
                        "details": exc.details,
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(result, status=status.HTTP_200_OK)


# ─────────────────────────────────────────────────────────────────────────────
#  Segments index — slim sidebar for the four review stages
# ─────────────────────────────────────────────────────────────────────────────


class SegmentsIndexAPIView(APIView):
    """One endpoint, four roles. The ``role`` query param drives which model
    chain and eligibility apply; all the actual logic lives in
    :class:`SegmentsIndexSerializer`.

    URL: ``GET /api/lqa/segments-index/<int:job_id>/``

    Query params:
      * ``role`` — one of ``reviewer`` / ``translator`` / ``reviewer2`` / ``arbitrator`` (required)
      * ``filter`` — ``all`` (default) / ``error`` / ``no_error``
      * ``search`` — substring match against original source/target text (optional)
    """

    permission_classes = [LQAAuthenticatedPermission, JobRolePermission]

    # Map the API ``role`` query param to ``JobRolePermission.required_job_role``.
    # ``reviewer2`` shares the ``"reviewer"`` job role per backend/CLAUDE.md
    # known-tech-debt entry #7 (R1 and R2 use the same ``required_job_role``).
    _ROLE_TO_JOB_ROLE = {
        "reviewer": "reviewer",
        "translator": "translator",
        "reviewer2": "reviewer",
        "arbitrator": "arbitrator",
    }

    def initialize_request(self, request, *args, **kwargs):
        # Set ``required_job_role`` from the query param BEFORE
        # JobRolePermission.has_permission runs (called from initial()
        # which happens after initialize_request). If the param is missing
        # or invalid we fall back to ``"reviewer"`` so the permission check
        # has something to evaluate; the get() handler then surfaces a
        # clean 400 for the bad role value.
        request = super().initialize_request(request, *args, **kwargs)
        role = (request.query_params.get("role") or "").strip().lower()
        self.required_job_role = self._ROLE_TO_JOB_ROLE.get(role, "reviewer")
        return request

    @swagger_auto_schema(
        tags=["Segments Index"],
        operation_summary="Sidebar segment index for a stage",
        operation_description="""
        Slim feed designed for the left-hand segment list on every review
        screen. Returns one row per visible segment with ``segment_order``,
        ``error_source`` (``ai`` / ``manual`` / ``null``), and
        ``error_count`` — plus a top-level ``counts`` block ready for the
        filter chips and a ``pagination`` block (default 20 per page).

        The ``role`` query param picks which review stage's eligibility +
        cascade to use; everything else (all stages, all filters) is served
        by this single endpoint.
        """,
        manual_parameters=[
            openapi.Parameter(
                "role",
                openapi.IN_QUERY,
                description="Which review stage's view to render.",
                type=openapi.TYPE_STRING,
                required=True,
                enum=list(SegmentsIndexSerializer.VALID_ROLES),
            ),
            openapi.Parameter(
                "filter",
                openapi.IN_QUERY,
                description=(
                    "Filter the segments list. ``all`` (default) returns "
                    "everything. ``error`` / ``no_error`` / ``remaining`` "
                    "narrow to error-bearing / clean / unsorted-error "
                    "segments respectively. Counts are unaffected."
                ),
                type=openapi.TYPE_STRING,
                required=False,
                enum=list(SegmentsIndexSerializer.VALID_FILTERS),
                default="all",
            ),
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description=(
                    "Substring match against ``segment_order`` "
                    "(e.g. ``?search=10`` keeps segments 10, 100, 101 …)."
                ),
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number (1-based). Out-of-range falls back to the last page.",
                type=openapi.TYPE_INTEGER,
                required=False,
                default=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description=(
                    f"Items per page. Default "
                    f"{SegmentsIndexSerializer.DEFAULT_PAGE_SIZE}, "
                    f"max {SegmentsIndexSerializer.MAX_PAGE_SIZE}."
                ),
                type=openapi.TYPE_INTEGER,
                required=False,
                default=SegmentsIndexSerializer.DEFAULT_PAGE_SIZE,
            ),
        ],
        responses={200: openapi.Response("OK")},
    )
    def get(self, request, job_id):
        job = get_object_or_404(Job, id=job_id, is_deleted=False)
        try:
            data = SegmentsIndexSerializer.build(
                job=job,
                role=(request.query_params.get("role") or "").strip().lower(),
                filter=(request.query_params.get("filter") or "all").strip().lower(),
                search=(request.query_params.get("search") or "").strip(),
                page=request.query_params.get("page", 1),
                page_size=request.query_params.get("page_size"),
                request=request,
            )
        except serializers.ValidationError as exc:
            return Response({"error": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(data, status=status.HTTP_200_OK)
