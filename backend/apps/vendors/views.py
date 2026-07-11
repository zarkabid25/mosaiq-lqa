"""
Consolidated Views for Vendors App
"""

# === From VendorCreateAPIView.py ===

# vendor_app/views.py

import logging
from django.db.models import Count, Q
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny, BasePermission
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from apps.users.models import ROLE_CHOICES

from apps.vendors.serializers import (
    VendorCreateSerializer,
    VendorRegistrationResponseSerializer,
)
from apps.common.utils.response import ResponseBuilder
from apps.common.decorators.response import (
    handle_exceptions,
    log_api_call,
    validate_request_data,
)
from apps.common.exceptions.custom import ValidationException
from django.contrib.auth import get_user_model
from apps.jobs.models import Job
from apps.lqa.models import (
    AIProcessingResult,
    Arbitrator,
    FirstReview,
    LQASegment,
    Reviewer2,
    Translation,
)
from apps.vendors.models import JobNotification

User = get_user_model()
logger = logging.getLogger("apps.vendors.views")


class VendorCreateAPIView(APIView):
    """
    API endpoint for vendor user registration with VendorProfile details
    """

    permission_classes = [AllowAny]

    @swagger_auto_schema(request_body=VendorCreateSerializer)
    @handle_exceptions("Failed to register vendor")
    @log_api_call()
    @validate_request_data(
        required_fields=[
            "email",
            "password",
            "language_specializations",
            "locale",
            "display_name",
            "locale",
        ],
        optional_fields=[],
    )
    def post(self, request):
        """
        Register a new vendor user with VendorProfile

        Request Body:
        {
            "email": "vendor@example.com",
            "password": "securepassword123",
            "display_name": "Jane Smith",
            "locale": "en_US",
            "language_specializations": [1, 2, 3]
        }
        """

        try:
            logger.info(
                f"Vendor registration attempt for email: {request.data.get('email')}"
            )

            # Validate request data
            serializer = VendorCreateSerializer(data=request.data)

            if not serializer.is_valid():
                logger.warning(
                    f"Vendor registration validation failed: {serializer.errors}"
                )
                return ResponseBuilder.validation_error(
                    message="Vendor registration validation failed",
                    error_details=serializer.errors,
                ).to_response()

            # Create user and vendor profile
            result = serializer.save()

            # Serialize response
            response_serializer = VendorRegistrationResponseSerializer(result)

            response = ResponseBuilder.created(
                data=response_serializer.data,
                message="Vendor registered successfully",
                meta={
                    # 'user_id': result['user'].id,
                    # 'vendor_profile_id': result['vendor_profile'].id,
                    # 'role': result['user'].role,
                    # 'language_count': result['vendor_profile'].language_specializations.count(),
                },
            )

            logger.info(f"Vendor registered successfully: {result['user'].email}")
            return response.to_response()

        except ValidationException as e:
            logger.warning(f"Vendor registration validation error: {str(e)}")
            return ResponseBuilder.validation_error(
                message="Vendor registration failed",
                error_details={"validation_error": str(e)},
            ).to_response()

        except Exception as e:
            logger.error(f"Unexpected error during vendor registration: {str(e)}")
            raise


# === From VendorListView.py ===

# vendor_app/views.py

from rest_framework.generics import ListAPIView
from apps.vendors.models import VendorProfile
from apps.vendors.serializers import VendorSerializer
from django.db.models import Count, Q
from rest_framework.views import APIView
from rest_framework.response import Response


class VendorListAPIView(ListAPIView):
    queryset = VendorProfile.objects.select_related("user").prefetch_related(
        "language_specializations"
    )
    serializer_class = VendorSerializer


# === Vendor Dashboard APIs ===

class IsLinguistPermission(BasePermission):
    """Permission class to ensure only linguists can access the endpoint"""
    
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        # Check if user is a linguist
        return request.user.role == ROLE_CHOICES.LINGUISTIC


class CompletedTasksPagination(PageNumberPagination):
    """Pagination for completed tasks list"""
    
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50


class LinguistActiveJobsAPIView(APIView):
    """
    API endpoint for vendor dashboard to view all active jobs (in progress) for the authenticated linguist
    
    Returns all jobs where the authenticated linguist is currently assigned and working,
    showing progress, job details, and current stage.
    """
    
    permission_classes = [IsAuthenticated, IsLinguistPermission]
    
    @swagger_auto_schema(
        operation_summary="Get active jobs for authenticated linguist",
        operation_description="""
        Returns all active (in progress) jobs for the authenticated linguist user.
        This endpoint is designed for vendor dashboard use.
        
        **Authentication Required:** Access token must be provided in the request header.
        **Access:** Only users with the 'linguist' role can access this endpoint.
        
        **Response includes:**
        - Job name and project
        - Language pair (source → target)
        - Job type/stage (Quality Review, Translation, etc.)
        - Progress (segments reviewed / total segments)
        - Progress percentage
        - Next segment order to be reviewed
        - Job ID for navigation
        
        **Active jobs are defined as:**
        - Jobs where linguist is assigned as reviewer, translator, or arbitrator
        - Stage status is "assigned" or "in-progress" (not "completed")
        """,
        tags=["Vendor Dashboard"],
        responses={
            200: openapi.Response(
                description="Active jobs retrieved successfully",
                examples={
                    "application/json": {
                        "results": [
                            {
                                "job_id": 102,
                                "job_name": "HPLC System User Manual",
                                "project_name": "Shimadzu nexera LC system guide",
                                "languages": "EN → DE",
                                "source_language": "en-US",
                                "target_language": "de",
                                "job_type": "Quality Review",
                                "stage": "reviewer_1",
                                "segments_reviewed": 56,
                                "total_segments": 128,
                                "progress_percentage": 43.75,
                                "next_segment_order": 57,
                            }
                        ],
                        "count": 1,
                    }
                },
            ),
            403: "Forbidden - User is not a linguist",
        },
    )
    def get(self, request):
        """Get active jobs for the authenticated linguist"""
        try:
            linguist = request.user
            
            # Verify user is linguist
            if linguist.role != ROLE_CHOICES.LINGUISTIC:
                return Response(
                    {"error": "This endpoint is only accessible to users with the linguist role"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Find all active jobs where linguist is assigned
            active_jobs_data = []
            
            # Check jobs where linguist is reviewer and stage is active
            reviewer_jobs = Job.objects.filter(
                reviewer=linguist,
                reviewer_1_status__in=["assigned", "in-progress"],
                is_deleted=False
            ).select_related("project", "source_language", "target_language")
            
            for job in reviewer_jobs:
                job_data = self._build_active_job_data(job, linguist, "reviewer_1")
                if job_data:
                    active_jobs_data.append(job_data)
            
            # Check jobs where linguist is translator and stage is active
            translator_jobs = Job.objects.filter(
                translator=linguist,
                translator_status__in=["assigned", "in-progress"],
                is_deleted=False
            ).select_related("project", "source_language", "target_language")
            
            for job in translator_jobs:
                job_data = self._build_active_job_data(job, linguist, "translator")
                if job_data:
                    active_jobs_data.append(job_data)
            
            # Check jobs where linguist is reviewer2 and stage is active
            reviewer2_jobs = Job.objects.filter(
                reviewer=linguist,
                reviewer_2_status__in=["assigned", "in-progress"],
                is_deleted=False
            ).select_related("project", "source_language", "target_language")
            
            for job in reviewer2_jobs:
                job_data = self._build_active_job_data(job, linguist, "reviewer_2")
                if job_data:
                    active_jobs_data.append(job_data)
            
            # Check jobs where linguist is arbitrator and stage is active
            arbitrator_jobs = Job.objects.filter(
                arbitrator=linguist,
                arbitrator_status__in=["assigned", "in-progress"],
                is_deleted=False
            ).select_related("project", "source_language", "target_language")
            
            for job in arbitrator_jobs:
                job_data = self._build_active_job_data(job, linguist, "arbitrator")
                if job_data:
                    active_jobs_data.append(job_data)
            
            # Remove duplicates (same job might appear in multiple roles)
            unique_jobs = {}
            for job_data in active_jobs_data:
                job_id = job_data["job_id"]
                if job_id not in unique_jobs:
                    unique_jobs[job_id] = job_data
            
            # Convert to list and sort by job ID (most recent first)
            active_jobs_list = list(unique_jobs.values())
            active_jobs_list.sort(key=lambda x: x.get("job_id", 0), reverse=True)
            
            return Response({
                "results": active_jobs_list,
                "count": len(active_jobs_list),
            }, status=status.HTTP_200_OK)
            
        except ValueError as e:
            logger.warning(f"Invalid request parameter: {str(e)}")
            return Response(
                {"error": f"Invalid request: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.error(f"Unexpected error retrieving active jobs for linguist {linguist.id}: {str(e)}", exc_info=True)
            return Response(
                {"error": "An unexpected error occurred while retrieving active jobs"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
    
    def _build_active_job_data(self, job, linguist, role):
        """Build active job data for vendor dashboard format"""

        # Map role to job type/stage display name
        def _job_type_from_role(r):
            mapping = {
                "reviewer_1": "Quality Review",
                "translator": "Translation",
                "reviewer_2": "Quality Review",
                "arbitrator": "Arbitration",
            }
            return mapping.get(r, r.title())

        # Get project name
        project_name = (
            getattr(job.project, "project_name", None)
            if hasattr(job, "project") and job.project
            else None
        )

        if not project_name:
            return None

        # Get language codes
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

        # Format languages as "EN → DE"
        languages = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"

        # Calculate progress
        progress_data = self._calculate_progress(job, role)

        # Get next segment to be reviewed
        next_segment_order = self._get_next_segment(job, role)

        # Build job data
        job_data = {
            "job_id": job.id,
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "project_name": project_name,
            "languages": languages,
            "source_language": source_lang,
            "target_language": target_lang,
            "job_type": _job_type_from_role(role),
            "stage": role,
            "segments_reviewed": progress_data["reviewed"],
            "total_segments": progress_data["total"],
            "progress_percentage": progress_data["percentage"],
            "next_segment_order": next_segment_order,
        }

        return job_data
    
    def _calculate_progress(self, job, role):
        """Calculate progress for a job based on role"""
        total_segments = 0
        reviewed_segments = 0

        # Calculate total and reviewed segments based on role
        # Each stage only counts segments eligible for that stage
        if role == "reviewer_1":
            # Total = all AI Processing segments (matches /api/lqa/first-reviews/<job_id>/)
            total_segments = AIProcessingResult.objects.filter(
                job=job,
                is_deleted=False,
            ).count()

            # Reviewed = FirstReview records with non-pending action
            first_reviews = FirstReview.objects.filter(
                job=job,
                is_deleted=False
            ).exclude(action="pending")
            reviewed_segments = first_reviews.count()

        elif role == "translator":
            # Total = Translation records if they exist, otherwise FirstReview with accept/edit
            all_translations = Translation.objects.filter(
                job=job,
                is_deleted=False
            )
            total_segments = all_translations.count()

            if total_segments == 0:
                # Translation records not created yet, count source FirstReview records
                total_segments = FirstReview.objects.filter(
                    job=job,
                    is_deleted=False,
                    action__in=["accept", "edit"]
                ).count()
                reviewed_segments = 0
            else:
                # Reviewed = Translation records with non-pending action
                reviewed_segments = all_translations.exclude(action="pending").count()

        elif role == "reviewer_2":
            # Total = Reviewer2 records eligible for R2's queue (i.e.,
            # excluding locked-everywhere segments where R2 has nothing
            # actionable). Mirrors the list endpoint's filter.
            from apps.lqa.views import _locked_everywhere_segment_orders
            locked_orders = _locked_everywhere_segment_orders(job)
            all_reviewer2s = Reviewer2.objects.filter(
                job=job,
                is_deleted=False,
            ).exclude(segment_order__in=locked_orders)
            total_segments = all_reviewer2s.count()

            if total_segments == 0:
                # Reviewer2 records not created yet, count Translation records
                # where translator rejected (also excluding locked-everywhere).
                total_segments = Translation.objects.filter(
                    job=job,
                    is_deleted=False,
                    action="reject"
                ).exclude(segment_order__in=locked_orders).count()
                reviewed_segments = 0
            else:
                # Reviewed = Reviewer2 records with non-pending action
                reviewed_segments = all_reviewer2s.exclude(action="pending").count()

        elif role == "arbitrator":
            # Total = Arbitrator records if they exist, otherwise Reviewer2 with disputes
            all_arbitrators = Arbitrator.objects.filter(job=job, is_deleted=False)
            total_segments = all_arbitrators.count()

            if total_segments == 0:
                # Arbitrator records not created yet, count Reviewer2 records
                # eligible for arbitrator (edit, or reject with a fresh
                # per-error reject — pure-inherited R2-rejects don't escalate).
                from apps.lqa.views import _reviewer2_eligible_for_arbitrator
                total_segments = sum(
                    1 for r in Reviewer2.objects.filter(
                        job=job,
                        is_deleted=False,
                        action__in=["edit", "reject"]
                    ).select_related('translation', 'translation__first_review')
                    if _reviewer2_eligible_for_arbitrator(r)
                )
                reviewed_segments = 0
            else:
                # Reviewed = Arbitrator records with non-pending action
                reviewed_segments = all_arbitrators.exclude(action="pending").count()

        # Calculate percentage
        percentage = round((reviewed_segments / total_segments * 100), 2) if total_segments > 0 else 0.0

        return {
            "reviewed": reviewed_segments,
            "total": total_segments,
            "percentage": percentage,
        }

    def _get_next_segment(self, job, role):
        """Get the next segment order to be reviewed for the given role"""
        from django.db.models import Q

        try:
            if role == "reviewer_1":
                # Find the first AI result with errors that doesn't have a FirstReview
                # or has a FirstReview with action="pending"
                ai_results_with_errors = AIProcessingResult.objects.filter(
                    job=job,
                    is_deleted=False
                ).filter(
                    Q(error_1_category__isnull=False) & ~Q(error_1_category="") |
                    Q(error_2_category__isnull=False) & ~Q(error_2_category="") |
                    Q(error_3_category__isnull=False) & ~Q(error_3_category="")
                ).order_by("segment_order")

                for ai_result in ai_results_with_errors:
                    # Check if FirstReview exists for this segment
                    first_review = FirstReview.objects.filter(
                        job=job,
                        segment_order=ai_result.segment_order,
                        is_deleted=False
                    ).first()

                    if not first_review or first_review.action == "pending":
                        return ai_result.segment_order

            elif role == "translator":
                # Find the first Translation with action="pending" or
                # FirstReview with accept/edit that doesn't have a Translation yet
                translations = Translation.objects.filter(
                    job=job,
                    is_deleted=False
                ).order_by("segment_order")

                # If translations exist, find first pending one
                pending_translation = translations.filter(action="pending").first()
                if pending_translation:
                    return pending_translation.segment_order

                # Otherwise, find FirstReview records that need translation but don't have Translation yet
                first_reviews = FirstReview.objects.filter(
                    job=job,
                    is_deleted=False,
                    action__in=["accept", "edit"]
                ).order_by("segment_order")

                for first_review in first_reviews:
                    # Check if Translation exists for this segment
                    translation_exists = Translation.objects.filter(
                        job=job,
                        segment_order=first_review.segment_order,
                        is_deleted=False
                    ).exists()

                    if not translation_exists:
                        return first_review.segment_order

            elif role == "reviewer_2":
                # Find the first Reviewer2 with action="pending" or
                # Translation with action="reject" that doesn't have Reviewer2 yet
                reviewer2_records = Reviewer2.objects.filter(
                    job=job,
                    is_deleted=False
                ).order_by("segment_order")

                # If Reviewer2 records exist, find first pending one
                pending_reviewer2 = reviewer2_records.filter(action="pending").first()
                if pending_reviewer2:
                    return pending_reviewer2.segment_order

                # Otherwise, find Translation records rejected that need Reviewer2
                rejected_translations = Translation.objects.filter(
                    job=job,
                    is_deleted=False,
                    action="reject"
                ).order_by("segment_order")

                for translation in rejected_translations:
                    # Check if Reviewer2 exists for this segment
                    reviewer2_exists = Reviewer2.objects.filter(
                        job=job,
                        segment_order=translation.segment_order,
                        is_deleted=False
                    ).exists()

                    if not reviewer2_exists:
                        return translation.segment_order

            elif role == "arbitrator":
                # Find the first Arbitrator with action="pending" or
                # Reviewer2 with edit/reject that doesn't have Arbitrator yet
                arbitrator_records = Arbitrator.objects.filter(
                    job=job,
                    is_deleted=False
                ).order_by("segment_order")

                # If Arbitrator records exist, find first pending one
                pending_arbitrator = arbitrator_records.filter(action="pending").first()
                if pending_arbitrator:
                    return pending_arbitrator.segment_order

                # Otherwise, find Reviewer2 records that need Arbitrator
                # (R2-edit, or R2-reject with a fresh per-error reject).
                from apps.lqa.views import _reviewer2_eligible_for_arbitrator
                disputed_reviews = [
                    r for r in Reviewer2.objects.filter(
                        job=job,
                        is_deleted=False,
                        action__in=["edit", "reject"]
                    ).select_related('translation', 'translation__first_review').order_by("segment_order")
                    if _reviewer2_eligible_for_arbitrator(r)
                ]

                for reviewer2 in disputed_reviews:
                    # Check if Arbitrator exists for this segment
                    arbitrator_exists = Arbitrator.objects.filter(
                        job=job,
                        segment_order=reviewer2.segment_order,
                        is_deleted=False
                    ).exists()

                    if not arbitrator_exists:
                        return reviewer2.segment_order

        except Exception as e:
            logger.error(f"Error finding next segment for job {job.id} role {role}: {str(e)}", exc_info=True)

        return None  # No next segment found


class LinguistCompletedTasksAPIView(APIView):
    """
    API endpoint for vendor dashboard to view all completed tasks by the authenticated linguist
    
    Returns all jobs where the authenticated linguist has completed their assigned work,
    formatted for the vendor dashboard UI with Project, Languages, Stage, and Completed on.
    
    Only accessible to users with the linguist role.
    """
    
    permission_classes = [IsAuthenticated, IsLinguistPermission]
    pagination_class = CompletedTasksPagination
    
    @swagger_auto_schema(
        operation_summary="Get completed tasks for authenticated linguist",
        operation_description="""
        Returns all completed jobs/tasks for the authenticated linguist user.
        This endpoint is designed for vendor dashboard use.
        
        **Authentication Required:** Access token must be provided in the request header.
        **Access:** Only users with the 'linguist' role can access this endpoint.
        
        **Response includes:**
        - Project name
        - Language pair (source → target)
        - Stage (Reviewer Validation, Translator Response, Reviewer Reconciliation, etc.)
        - Completed date
        - Job details
        
        **Query Parameters:**
        - `search`: Search across all fields (project, job name, languages, stage)
        - `stage`: Filter by stage role (reviewer_1, translator, reviewer_2, arbitrator)
        - `page`: Page number for pagination
        - `page_size`: Number of results per page (max 50)
        """,
        tags=["Vendor Dashboard"],
        manual_parameters=[
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Search across all fields: project, job name, languages, source language, target language, stage. Case-insensitive.",
                type=openapi.TYPE_STRING,
                required=False,
                example="French",
            ),
            openapi.Parameter(
                "stage",
                openapi.IN_QUERY,
                description="Filter by stage role: reviewer_1, translator, reviewer_2, or arbitrator",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["reviewer_1", "translator", "reviewer_2", "arbitrator"],
                example="reviewer_1",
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
                description="Number of results per page (max 50)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=10,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Completed tasks retrieved successfully",
                examples={
                    "application/json": {
                        "count": 25,
                        "next": "http://localhost:8000/api/vendors/completed-tasks/?page=2",
                        "previous": None,
                        "results": [
                            {
                                "job_id": 102,
                                "project": "Shimadzu nexera LC system guide",
                                "languages": "EN → IT",
                                "stage": "Reviewer Validation",
                                "completed_on": "2025-12-29",
                                "job_name": "Agilent",
                                "source_language": "en-US",
                                "target_language": "it",
                                "completed_role": "reviewer_1",
                            }
                        ],
                    }
                },
            ),
            403: "Forbidden - User is not a linguist",
        },
    )
    def get(self, request):
        """Get completed tasks for the authenticated linguist"""
        try:
            # Get the linguist user from the authenticated request
            linguist = request.user
            
            # Double-check that user is a linguist (permission should handle this, but extra safety)
            if linguist.role != ROLE_CHOICES.LINGUISTIC:
                return Response(
                    {"error": "This endpoint is only accessible to users with the linguist role"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get query parameters
            search_query = request.query_params.get("search", "").strip()
            stage_filter = request.query_params.get("stage", "").strip()
            
            # Find all jobs where linguist has completed their assigned work
            completed_jobs_data = []
            
            # Check jobs where linguist was reviewer and completed first review
            first_reviewer_jobs = Job.objects.filter(
                reviewer=linguist, reviewer_1_status="completed", is_deleted=False
            ).select_related("project", "source_language", "target_language")

            for job in first_reviewer_jobs:
                job_data = self._build_completed_job_data(job, linguist, "reviewer_1")
                if job_data:
                    completed_jobs_data.append(job_data)

            # Check jobs where linguist was translator and completed translation
            translator_jobs = Job.objects.filter(
                translator=linguist, translator_status="completed", is_deleted=False
            ).select_related("project", "source_language", "target_language")

            for job in translator_jobs:
                job_data = self._build_completed_job_data(job, linguist, "translator")
                if job_data:
                    completed_jobs_data.append(job_data)

            # Check jobs where linguist was reviewer2 and completed review2
            reviewer2_jobs = Job.objects.filter(
                reviewer=linguist,
                reviewer_2_status="completed",
                is_deleted=False,
            ).select_related("project", "source_language", "target_language")

            for job in reviewer2_jobs:
                job_data = self._build_completed_job_data(job, linguist, "reviewer_2")
                if job_data:
                    completed_jobs_data.append(job_data)

            # Check jobs where linguist was arbitrator and completed arbitration
            arbitrator_jobs = Job.objects.filter(
                arbitrator=linguist, arbitrator_status="completed", is_deleted=False
            ).select_related("project", "source_language", "target_language")

            for job in arbitrator_jobs:
                job_data = self._build_completed_job_data(job, linguist, "arbitrator")
                if job_data:
                    completed_jobs_data.append(job_data)
            
            # Remove duplicates and combine roles for same job
            unique_jobs = {}
            for job_data in completed_jobs_data:
                job_id = job_data["job_id"]
                if job_id not in unique_jobs:
                    unique_jobs[job_id] = job_data
                else:
                    # If same job appears multiple times, show the most recent completed role
                    existing = unique_jobs[job_id]
                    current_completed_on = job_data.get("completed_on", "")
                    existing_completed_on = existing.get("completed_on", "")
                    
                    # Keep the most recently completed role
                    if current_completed_on and (
                        not existing_completed_on or current_completed_on > existing_completed_on
                    ):
                        unique_jobs[job_id] = job_data
            
            # Convert to list
            completed_jobs_list = list(unique_jobs.values())

            # Apply search filter - search across ALL fields
            if search_query:
                search_lower = search_query.lower()
                completed_jobs_list = [
                    job for job in completed_jobs_list
                    if (
                        search_lower in str(job.get("project", "")).lower()
                        or search_lower in str(job.get("job_name", "")).lower()
                        or search_lower in str(job.get("languages", "")).lower()
                        or search_lower in str(job.get("source_language", "")).lower()
                        or search_lower in str(job.get("target_language", "")).lower()
                        or search_lower in str(job.get("stage", "")).lower()
                        or search_lower in str(job.get("completed_role", "")).lower()
                        or search_lower in str(job.get("completed_on", "")).lower()
                    )
                ]

            # Apply stage filter - filter by role name (reviewer_1, translator, reviewer_2, arbitrator)
            if stage_filter:
                stage_filter_lower = stage_filter.lower()
                completed_jobs_list = [
                    job for job in completed_jobs_list
                    if stage_filter_lower == job.get("completed_role", "").lower()
                ]
            
            # Sort by completed_on date (most recent first)
            completed_jobs_list.sort(
                key=lambda x: x.get("completed_on", ""), reverse=True
            )
            
            # Apply pagination
            paginator = self.pagination_class()
            paginated_jobs = paginator.paginate_queryset(completed_jobs_list, request)
            
            return paginator.get_paginated_response(paginated_jobs)
            
        except ValueError as e:
            logger.warning(f"Invalid request parameter: {str(e)}")
            return Response(
                {"error": f"Invalid request: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.error(f"Unexpected error retrieving completed tasks for linguist {linguist.id}: {str(e)}", exc_info=True)
            return Response(
                {"error": "An unexpected error occurred while retrieving completed tasks"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
    
    def _build_completed_job_data(self, job, linguist, role):
        """Build completed job data for vendor dashboard format"""

        # Map completed role to stage label (matching UI)
        def _stage_from_role(r):
            mapping = {
                "reviewer_1": "Reviewer Validation",
                "translator": "Translator Response",
                "reviewer_2": "Reviewer Reconciliation",
                "arbitrator": "Arbitrator",
            }
            return mapping.get(r, r.title())
        
        # Get project name
        project_name = (
            getattr(job.project, "project_name", None)
            if hasattr(job, "project") and job.project
            else None
        )
        
        if not project_name:
            return None
        
        # Get language codes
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
        
        # Format languages as "EN → IT"
        languages = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
        
        # Get completion date
        completed_on = self._get_completion_date(job, role)
        
        # Build job data
        job_data = {
            "job_id": job.id,
            "project": project_name,
            "job_name": getattr(job, "name", f"Job {job.id}"),
            "languages": languages,
            "source_language": source_lang,
            "target_language": target_lang,
            "stage": _stage_from_role(role),
            "completed_role": role,
            "completed_on": completed_on,
        }
        
        return job_data
    
    def _get_completion_date(self, job, role):
        """Get completion date for a specific role"""
        from django.utils import timezone

        if role == "reviewer_1":
            latest_review = FirstReview.objects.filter(job=job).order_by("-reviewed_at").first()
            if latest_review and latest_review.reviewed_at:
                return latest_review.reviewed_at.date().isoformat()

        elif role == "translator":
            latest_translation = Translation.objects.filter(job=job).order_by("-updated_at").first()
            if latest_translation and latest_translation.updated_at:
                return latest_translation.updated_at.date().isoformat()

        elif role == "reviewer_2":
            latest_reviewer2 = Reviewer2.objects.filter(job=job).order_by("-updated_at").first()
            if latest_reviewer2 and latest_reviewer2.updated_at:
                return latest_reviewer2.updated_at.date().isoformat()

        elif role == "arbitrator":
            latest_arbitrator = Arbitrator.objects.filter(job=job).order_by("-updated_at").first()
            if latest_arbitrator and latest_arbitrator.updated_at:
                return latest_arbitrator.updated_at.date().isoformat()

        # Fallback to job updated_at
        if hasattr(job, "updated_at") and job.updated_at:
            return job.updated_at.date().isoformat()
        
        return None


class CompletedJobDetailAPIView(APIView):
    """
    API endpoint for vendor dashboard to view detailed information about a completed job
    
    Returns job details including summary statistics and list of segments with their status and error counts.
    """
    
    permission_classes = [IsAuthenticated, IsLinguistPermission]
    
    @swagger_auto_schema(
        operation_summary="Get completed job detail with full segment information",
        operation_description="""
        Returns detailed information about a completed job including:
        - Job header (title, language pair, status)
        - Summary statistics (segments reviewed, error counts by severity)
        - Paginated list of segments with complete details (source text, target text, updated target text, and all error details)

        **Pagination:**
        - Default page size: 50 segments
        - Maximum page size: 100 segments
        - Segments are ordered by segment_order

        **Authentication Required:** Access token must be provided.
        **Access:** Only users with the 'linguist' role can access this endpoint.
        """,
        tags=["Vendor Dashboard"],
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the completed job",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination (1-based)",
                type=openapi.TYPE_INTEGER,
                required=False,
                default=1,
                example=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of segments per page (max 100)",
                type=openapi.TYPE_INTEGER,
                required=False,
                default=50,
                example=50,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Job detail retrieved successfully with full segment information",
                examples={
                    "application/json": {
                        "job_id": 102,
                        "job_name": "HPLC System User Manual",
                        "project_name": "Shimadzu nexera LC system guide",
                        "languages": "EN → ES",
                        "source_language": "en-US",
                        "target_language": "es",
                        "status": "Completed",
                        "summary_statistics": {
                            "segments_reviewed": 94,
                            "final_errors": 12,
                            "critical_errors": 1,
                            "major_errors": 4,
                            "minor_errors": 1,
                        },
                        "pagination": {
                            "current_page": 1,
                            "total_pages": 2,
                            "total_segments": 94,
                            "page_size": 50,
                            "has_next": True,
                            "has_previous": False,
                            "next_page": 2,
                            "previous_page": None,
                        },
                        "segments": [
                            {
                                "segment_id": "12",
                                "segment_order": 12,
                                "status": "Upheld",
                                "source_text": "The system must be calibrated before initial use to ensure accurate measurements.",
                                "target_text": "Le système doit être calibré avant la première utilisation pour assurer des mesures précises.",
                                "updated_target_text": "Le système doit être étalonné avant la première utilisation afin de garantir des mesures précises.",
                                "error_counts": {
                                    "critical": 0,
                                    "major": 1,
                                    "minor": 1,
                                },
                                "errors": [
                                    {
                                        "error_number": 1,
                                        "category": "Terminology / Incorrect term",
                                        "severity": "Major",
                                        "rationale": "In technical and metrology contexts, 'étalonner' is the correct standardized term...",
                                        "comment": "The term 'calibré' is used instead of the preferred technical term 'étalonné'..."
                                    }
                                ],
                            }
                        ],
                    }
                },
            ),
            403: "Forbidden - User is not a linguist or job not completed",
            404: "Job not found",
        },
    )
    def get(self, request, job_id):
        """Get completed job detail"""
        try:
            linguist = request.user
            
            # Verify user is linguist
            if linguist.role != ROLE_CHOICES.LINGUISTIC:
                return Response(
                    {"error": "This endpoint is only accessible to users with the linguist role"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get the job and verify it exists
            try:
                job = Job.objects.get(id=job_id, is_deleted=False)
            except Job.DoesNotExist:
                return Response(
                    {"error": f"Job with ID {job_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            
            # Verify user was assigned to this job in some capacity
            user_assigned = (
                job.reviewer == linguist
                or job.translator == linguist
                or job.arbitrator == linguist
            )
            
            if not user_assigned:
                return Response(
                    {"error": "You do not have access to this job"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get project info
            project_name = (
                getattr(job.project, "project_name", None)
                if hasattr(job, "project") and job.project
                else None
            )
            
            # Get language codes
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
            
            languages = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
            
            # Get segments for this job
            segments = LQASegment.objects.filter(job=job).order_by("segment_order")
            
            # Log for debugging
            logger.info(f"Found {segments.count()} LQASegment records for job {job_id}")
            
            # Build segment list with status and error counts
            segments_data = []
            error_stats = {"critical": 0, "major": 0, "minor": 0, "total": 0}
            segments_reviewed_count = 0
            
            # If no LQASegment records, try to build from review records directly
            if not segments.exists():
                logger.info(f"No LQASegment records found for job {job_id}, calculating from review records")
                segments_data, error_stats, segments_reviewed_count = self._calculate_from_reviews(job, linguist)
            else:
                # Use original logic with LQASegment records
                for segment in segments:
                    segment_data = self._get_segment_summary(segment, linguist)
                    
                    # Include segment even if no review data (for segments list)
                    if segment_data:
                        segments_data.append(segment_data)
                        segments_reviewed_count += 1
                        # Accumulate error counts
                        counts = segment_data.get("error_counts", {})
                        error_stats["critical"] += counts.get("critical", 0)
                        error_stats["major"] += counts.get("major", 0)
                        error_stats["minor"] += counts.get("minor", 0)
                        error_stats["total"] += counts.get("critical", 0) + counts.get("major", 0) + counts.get("minor", 0)
                    else:
                        # Include segment without review data (might be pending or not reviewed yet)
                        segments_data.append({
                            "segment_id": segment.segment_id,
                            "segment_order": segment.segment_order,
                            "status": "Pending",
                            "source_text": segment.source_text,
                            "target_text": segment.target_text,
                            "updated_target_text": segment.target_text,  # No updates yet
                            "error_counts": {"critical": 0, "major": 0, "minor": 0},
                            "errors": [],  # No errors yet
                        })
            
            # Get pagination parameters
            try:
                page = int(request.query_params.get("page", 1))
                page_size = int(request.query_params.get("page_size", 50))
            except (ValueError, TypeError):
                page = 1
                page_size = 50

            # Validate page_size
            if page_size > 100:
                page_size = 100
            elif page_size < 1:
                page_size = 50

            # Apply pagination to segments
            from django.core.paginator import Paginator
            paginator = Paginator(segments_data, page_size)

            # Get the requested page
            try:
                page_obj = paginator.page(page)
            except:
                # If page is out of range, return the last page
                if paginator.num_pages > 0:
                    page_obj = paginator.page(paginator.num_pages)
                else:
                    page_obj = paginator.page(1)

            # Build pagination metadata
            pagination_data = {
                "current_page": page_obj.number,
                "total_pages": paginator.num_pages,
                "total_segments": paginator.count,
                "page_size": page_size,
                "has_next": page_obj.has_next(),
                "has_previous": page_obj.has_previous(),
                "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
                "previous_page": page_obj.previous_page_number() if page_obj.has_previous() else None,
            }

            # Build response
            response_data = {
                "job_id": job.id,
                "job_name": getattr(job, "name", f"Job {job.id}"),
                "project_name": project_name,
                "languages": languages,
                "source_language": source_lang,
                "target_language": target_lang,
                "status": "Completed",
                "summary_statistics": {
                    "segments_reviewed": segments_reviewed_count,
                    "final_errors": error_stats["total"],
                    "critical_errors": error_stats["critical"],
                    "major_errors": error_stats["major"],
                    "minor_errors": error_stats["minor"],
                },
                "pagination": pagination_data,
                "segments": list(page_obj.object_list),
            }

            return Response(response_data, status=status.HTTP_200_OK)
            
        except Job.DoesNotExist:
            return Response(
                {"error": f"Job with ID {job_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ValueError as e:
            logger.warning(f"Invalid request parameter for job {job_id}: {str(e)}")
            return Response(
                {"error": f"Invalid request: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.error(f"Unexpected error retrieving job detail for job {job_id}: {str(e)}", exc_info=True)
            return Response(
                {"error": "An unexpected error occurred while retrieving job details"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
    
    def _get_segment_summary(self, segment, linguist):
        """Get complete detail data for a segment with full history from all stages"""
        segment_order = segment.segment_order
        job = segment.job

        # Get all review stages for this segment
        first_review = FirstReview.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).first()

        translation = Translation.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).first()

        reviewer2 = Reviewer2.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).first()

        arbitrator = Arbitrator.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).first()

        # If no review data at all, return None
        if not first_review:
            return None

        # Determine final status from the last completed stage
        status = "Pending"
        final_target = segment.target_text

        if arbitrator and arbitrator.action != "pending":
            status = "Upheld" if arbitrator.action == "accept" else "Reviewed"
            final_target = arbitrator.arbitrator_edited_target or final_target
        elif reviewer2 and reviewer2.action != "pending":
            status = "Upheld" if reviewer2.action == "accept" else "Reviewed"
            final_target = reviewer2.reviewer2_edited_target or final_target
        elif translation and translation.action != "pending":
            status = "Upheld" if translation.action == "accept" else "Reviewed"
            final_target = translation.edited_target or final_target
        elif first_review and first_review.action != "pending":
            status = "Upheld" if first_review.action == "accept" else "Reviewed"
            final_target = first_review.edited_target or final_target

        # Build complete error history for each error (1-3) with ALL stage data
        errors = []
        error_counts = {"critical": 0, "major": 0, "minor": 0}

        for i in range(1, 4):
            # Get the final category/severity by cascading through stages
            # (Arbitrator → Reviewer2 → Translation → FirstReview → AI)
            category = None
            severity = None
            ai_rationale = None

            # Use get_final_error methods which cascade through the review chain
            if arbitrator:
                category = getattr(arbitrator, f'get_final_error_{i}_category', lambda: None)()
                severity = getattr(arbitrator, f'get_final_error_{i}_severity', lambda: None)()
            elif reviewer2:
                category = getattr(reviewer2, f'get_final_error_{i}_category', lambda: None)()
                severity = getattr(reviewer2, f'get_final_error_{i}_severity', lambda: None)()
            elif translation:
                category = getattr(translation, f'get_final_error_{i}_category', lambda: None)()
                severity = getattr(translation, f'get_final_error_{i}_severity', lambda: None)()
            elif first_review:
                category = getattr(first_review, f'get_final_error_{i}_category', lambda: None)()
                severity = getattr(first_review, f'get_final_error_{i}_severity', lambda: None)()

            # Fall back to AI processing result if still nothing
            if first_review and first_review.ai_processing_result:
                ai_result = first_review.ai_processing_result
                if not category or not str(category).strip():
                    category = getattr(ai_result, f'error_{i}_category', None)
                if not severity or not str(severity).strip():
                    severity = getattr(ai_result, f'error_{i}_severity', None)

            # Resolve rationale — prioritise later-stage edits over AI original
            # Arbitrator → Reviewer2 → FirstReview → AI
            ai_rationale = None
            if arbitrator:
                ai_rationale = getattr(arbitrator, 'arbitrator_rationale', None)
            if (not ai_rationale or not str(ai_rationale).strip()) and reviewer2:
                ai_rationale = getattr(reviewer2, 'reviewer2_rationale', None)
            if (not ai_rationale or not str(ai_rationale).strip()) and first_review:
                ai_rationale = getattr(first_review, f'rationale_{i}', None)
            if (not ai_rationale or not str(ai_rationale).strip()) and first_review and first_review.ai_processing_result:
                ai_rationale = getattr(first_review.ai_processing_result, f'rationale_{i}', None)

            # If no error at this position, skip
            if not category or not str(category).strip():
                continue

            # Count by severity
            if severity:
                severity_lower = str(severity).lower()
                if severity_lower == "critical":
                    error_counts["critical"] += 1
                elif severity_lower == "major":
                    error_counts["major"] += 1
                elif severity_lower == "minor":
                    error_counts["minor"] += 1

            # Build COMPLETE error data with ALL stage history
            error_data = {
                "error_number": i,
                "category": str(category).strip(),
                "severity": str(severity).strip() if severity else "",

                # AI rationale for this error
                "rationale": ai_rationale or "",

                # First Review data for this error
                "first_review_action": getattr(first_review, f'action_{i}', None) if first_review else None,
                "first_review_rationale": getattr(first_review, f'rationale_{i}', None) if first_review else None,

                # Translator data for this error
                "translator_action": getattr(translation, f'action_{i}', None) if translation else None,
                "translator_comment": getattr(translation, f'comment_{i}', None) if translation else None,

                # Reviewer2 data for this error
                "reviewer2_action": getattr(reviewer2, f'action_{i}', None) if reviewer2 else None,
                "reviewer2_comment": getattr(reviewer2, f'comment_{i}', None) if reviewer2 else None,

                # Arbitrator data for this error
                "arbitrator_action": getattr(arbitrator, f'action_{i}', None) if arbitrator else None,
                "arbitrator_comment": (getattr(arbitrator, f'comment_{i}', None) or "") if arbitrator else None,
            }

            errors.append(error_data)

        return {
            "segment_id": segment.segment_id,
            "segment_order": segment.segment_order,
            "status": status,
            "source_text": segment.source_text,
            "target_text": segment.target_text,
            "updated_target_text": final_target,
            "error_counts": error_counts,
            "errors": errors,
        }
    
    def _get_final_review_detail_for_segment(self, segment, linguist):
        """Get detailed final review data for a segment (used for full segment details)"""
        segment_order = segment.segment_order
        job = segment.job
        
        # Check Arbitrator first (final stage) - exclude pending
        arbitrator = Arbitrator.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if arbitrator:
            return self._get_arbitrator_detail(arbitrator, segment)
        
        # Check Reviewer2 - exclude pending
        reviewer2 = Reviewer2.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if reviewer2:
            return self._get_reviewer2_detail(reviewer2, segment)
        
        # Check Translation - exclude pending
        translation = Translation.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if translation:
            return self._get_translation_detail(translation, segment)
        
        # Check FirstReview - exclude pending
        first_review = FirstReview.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if first_review:
            return self._get_first_review_detail(first_review, segment)
        
        return None
    
    def _get_arbitrator_detail(self, arbitrator, segment):
        """Get detailed arbitrator review data with full error information"""
        errors = []

        # Get errors with full details
        for i in range(1, 4):
            category = getattr(arbitrator, f'arbitrator_error_{i}_category', None) or \
                      (arbitrator.reviewer2_review and getattr(arbitrator.reviewer2_review, f'reviewer2_error_{i}_category', None))
            severity = getattr(arbitrator, f'arbitrator_error_{i}_severity', None) or \
                      (arbitrator.reviewer2_review and getattr(arbitrator.reviewer2_review, f'reviewer2_error_{i}_severity', None))

            if category and str(category).strip():
                # Resolve rationale — prioritise later-stage edits: Arb → R2 → FR → AI
                rationale = ""
                arb_rat = getattr(arbitrator, 'arbitrator_rationale', None)
                if arb_rat and str(arb_rat).strip():
                    rationale = str(arb_rat).strip()
                elif arbitrator.reviewer2_review:
                    r2_rat = getattr(arbitrator.reviewer2_review, 'reviewer2_rationale', None)
                    if r2_rat and str(r2_rat).strip():
                        rationale = str(r2_rat).strip()
                    elif arbitrator.reviewer2_review.translation and arbitrator.reviewer2_review.translation.first_review:
                        fr = arbitrator.reviewer2_review.translation.first_review
                        fr_rat = getattr(fr, f'rationale_{i}', None)
                        if fr_rat and str(fr_rat).strip():
                            rationale = str(fr_rat).strip()
                        elif fr.ai_processing_result:
                            rationale = getattr(fr.ai_processing_result, f'rationale_{i}', '') or ""

                # Get per-error comment from Arbitrator model
                comment = getattr(arbitrator, f'comment_{i}', '') or ""

                errors.append({
                    "error_number": i,
                    "category": str(category).strip(),
                    "severity": str(severity).strip() if severity else "",
                    "rationale": rationale,
                    "comment": comment,
                })

        # Get final target text
        final_target = arbitrator.arbitrator_final_target or \
                      (arbitrator.reviewer2_review and arbitrator.reviewer2_review.reviewer2_final_target) or \
                      segment.target_text

        return {
            "action": arbitrator.action,
            "errors": errors,
            "final_target_text": final_target,
        }
    
    def _get_reviewer2_detail(self, reviewer2, segment):
        """Get detailed reviewer2 review data with full error information"""
        errors = []

        for i in range(1, 4):
            category = getattr(reviewer2, f'reviewer2_error_{i}_category', None) or \
                      (reviewer2.translation and getattr(reviewer2.translation, f'translation_error_{i}_category', None))
            severity = getattr(reviewer2, f'reviewer2_error_{i}_severity', None) or \
                      (reviewer2.translation and getattr(reviewer2.translation, f'translation_error_{i}_severity', None))

            if category and str(category).strip():
                # Resolve rationale — prioritise later-stage edits: R2 → FR → AI
                rationale = ""
                r2_rat = getattr(reviewer2, 'reviewer2_rationale', None)
                if r2_rat and str(r2_rat).strip():
                    rationale = str(r2_rat).strip()
                elif reviewer2.translation and reviewer2.translation.first_review:
                    fr = reviewer2.translation.first_review
                    fr_rat = getattr(fr, f'rationale_{i}', None)
                    if fr_rat and str(fr_rat).strip():
                        rationale = str(fr_rat).strip()
                    elif fr.ai_processing_result:
                        rationale = getattr(fr.ai_processing_result, f'rationale_{i}', '') or ""

                # Get per-error comment from Reviewer2 model
                comment = getattr(reviewer2, f'comment_{i}', '') or ""

                errors.append({
                    "error_number": i,
                    "category": str(category).strip(),
                    "severity": str(severity).strip() if severity else "",
                    "rationale": rationale,
                    "comment": comment,
                })

        final_target = reviewer2.reviewer2_final_target or \
                      (reviewer2.translation and reviewer2.translation.translation_final_target) or \
                      segment.target_text

        return {
            "action": reviewer2.action,
            "errors": errors,
            "final_target_text": final_target,
        }
    
    def _get_translation_detail(self, translation, segment):
        """Get detailed translation review data with full error information"""
        errors = []

        for i in range(1, 4):
            category = getattr(translation, f'translation_error_{i}_category', None) or \
                      (translation.first_review and getattr(translation.first_review, f'error_{i}_category', None))
            severity = getattr(translation, f'translation_error_{i}_severity', None) or \
                      (translation.first_review and getattr(translation.first_review, f'error_{i}_severity', None))

            if category and str(category).strip():
                # Resolve rationale — prioritise later-stage edits: FR → AI
                rationale = ""
                if translation.first_review:
                    fr_rat = getattr(translation.first_review, f'rationale_{i}', None)
                    if fr_rat and str(fr_rat).strip():
                        rationale = str(fr_rat).strip()
                    elif translation.first_review.ai_processing_result:
                        rationale = getattr(translation.first_review.ai_processing_result, f'rationale_{i}', '') or ""

                # Get per-error comment from Translation model
                comment = getattr(translation, f'comment_{i}', '') or ""

                errors.append({
                    "error_number": i,
                    "category": str(category).strip(),
                    "severity": str(severity).strip() if severity else "",
                    "rationale": rationale,
                    "comment": comment,
                })

        final_target = translation.translation_final_target or \
                      (translation.first_review and translation.first_review.final_target_text) or \
                      segment.target_text

        return {
            "action": translation.action,
            "errors": errors,
            "final_target_text": final_target,
        }
    
    def _get_first_review_detail(self, first_review, segment):
        """Get detailed first review data with full error information"""
        errors = []

        for i in range(1, 4):
            category = getattr(first_review, f'error_{i}_category', None)
            severity = getattr(first_review, f'error_{i}_severity', None)

            if category and str(category).strip():
                # Get per-error rationale from AIProcessingResult
                rationale = ""
                if first_review.ai_processing_result:
                    rationale = getattr(first_review.ai_processing_result, f'rationale_{i}', '') or ""

                # FirstReview doesn't have per-error comments, so use general rationale as fallback
                comment = getattr(first_review, 'rationale', '') or ""

                errors.append({
                    "error_number": i,
                    "category": str(category).strip(),
                    "severity": str(severity).strip() if severity else "",
                    "rationale": rationale,
                    "comment": comment,
                })

        final_target = first_review.final_target_text or segment.target_text

        return {
            "action": first_review.action,
            "errors": errors,
            "final_target_text": final_target,
        }

    def _get_final_review_for_segment(self, segment, linguist):
        """Get the final review stage for a segment"""
        segment_order = segment.segment_order
        
        # Check Arbitrator first (final stage) - exclude pending
        arbitrator = Arbitrator.objects.filter(
            job=segment.job, 
            segment_order=segment_order, 
            is_deleted=False
        ).exclude(action="pending").first()
        
        if arbitrator:
            return self._get_arbitrator_data(arbitrator)
        
        # Check Reviewer2 - exclude pending
        reviewer2 = Reviewer2.objects.filter(
            job=segment.job, 
            segment_order=segment_order, 
            is_deleted=False
        ).exclude(action="pending").first()
        
        if reviewer2:
            return self._get_reviewer2_data(reviewer2)
        
        # Check Translation - exclude pending
        translation = Translation.objects.filter(
            job=segment.job, 
            segment_order=segment_order, 
            is_deleted=False
        ).exclude(action="pending").first()
        
        if translation:
            return self._get_translation_data(translation)
        
        # Check FirstReview - exclude pending
        first_review = FirstReview.objects.filter(
            job=segment.job, 
            segment_order=segment_order, 
            is_deleted=False
        ).exclude(action="pending").first()
        
        if first_review:
            return self._get_first_review_data(first_review)
        
        return None
    
    def _get_arbitrator_data(self, arbitrator):
        """Get arbitrator review data with complete history from all stages"""
        errors = []

        # Get related objects
        reviewer2 = arbitrator.reviewer2_review if hasattr(arbitrator, 'reviewer2_review') else None
        translation = reviewer2.translation if reviewer2 and hasattr(reviewer2, 'translation') else None
        first_review = translation.first_review if translation and hasattr(translation, 'first_review') else None

        # Get errors from arbitrator or fallback
        for i in range(1, 4):
            try:
                method_category = getattr(arbitrator, f'get_final_error_{i}_category', None)
                method_severity = getattr(arbitrator, f'get_final_error_{i}_severity', None)

                if method_category:
                    category = method_category()
                else:
                    category = getattr(arbitrator, f'arbitrator_error_{i}_category', None)
                    if not category and reviewer2:
                        reviewer2_method = getattr(reviewer2, f'get_final_error_{i}_category', None)
                        if reviewer2_method:
                            category = reviewer2_method()

                if method_severity:
                    severity = method_severity()
                else:
                    severity = getattr(arbitrator, f'arbitrator_error_{i}_severity', None)
                    if not severity and reviewer2:
                        reviewer2_method = getattr(reviewer2, f'get_final_error_{i}_severity', None)
                        if reviewer2_method:
                            severity = reviewer2_method()

                # Only add if category is not empty/None
                if category and str(category).strip():
                    # Resolve rationale: Arbitrator → Reviewer2 → FirstReview → AI
                    ai_rationale = ""
                    arb_rat = getattr(arbitrator, 'arbitrator_rationale', None)
                    r2_rat = getattr(reviewer2, 'reviewer2_rationale', None) if reviewer2 else None
                    fr_rat = getattr(first_review, f'rationale_{i}', None) if first_review else None
                    ai_rat = getattr(first_review.ai_processing_result, f'rationale_{i}', None) if first_review and hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result else None

                    if arb_rat and str(arb_rat).strip():
                        ai_rationale = str(arb_rat).strip()
                    elif r2_rat and str(r2_rat).strip():
                        ai_rationale = str(r2_rat).strip()
                    elif fr_rat and str(fr_rat).strip():
                        ai_rationale = str(fr_rat).strip()
                    elif ai_rat and str(ai_rat).strip():
                        ai_rationale = str(ai_rat).strip()

                    # Build complete error data with ALL stage history
                    error_data = {
                        "error_number": i,
                        "category": str(category).strip(),
                        "severity": str(severity).strip() if severity else "",

                        "rationale": ai_rationale,

                        # First Review data for this error
                        "first_review_action": getattr(first_review, f'action_{i}', None) if first_review else None,
                        "first_review_rationale": getattr(first_review, f'rationale_{i}', None) if first_review else None,

                        # Translator data for this error
                        "translator_action": getattr(translation, f'action_{i}', None) if translation else None,
                        "translator_comment": getattr(translation, f'comment_{i}', None) if translation else None,

                        # Reviewer2 data for this error
                        "reviewer2_action": getattr(reviewer2, f'action_{i}', None) if reviewer2 else None,
                        "reviewer2_comment": getattr(reviewer2, f'comment_{i}', None) if reviewer2 else None,

                        # Arbitrator data for this error
                        "arbitrator_action": getattr(arbitrator, f'action_{i}', None),
                        "arbitrator_comment": getattr(arbitrator, f'comment_{i}', None) or "",
                    }

                    errors.append(error_data)
            except Exception as e:
                logger.warning(f"Error extracting error {i} from arbitrator: {str(e)}")
                continue

        return {
            "action": arbitrator.action,
            "errors": errors,
            "stage": "arbitrator",
        }
    
    def _get_reviewer2_data(self, reviewer2):
        """Get reviewer2 review data with complete history from all stages"""
        errors = []

        # Get related objects
        translation = reviewer2.translation if hasattr(reviewer2, 'translation') else None
        first_review = translation.first_review if translation and hasattr(translation, 'first_review') else None

        for i in range(1, 4):
            try:
                method_category = getattr(reviewer2, f'get_final_error_{i}_category', None)
                method_severity = getattr(reviewer2, f'get_final_error_{i}_severity', None)

                if method_category:
                    category = method_category()
                else:
                    category = getattr(reviewer2, f'reviewer2_error_{i}_category', None)
                    if not category and translation:
                        trans_method = getattr(translation, f'get_final_error_{i}_category', None)
                        if trans_method:
                            category = trans_method()

                if method_severity:
                    severity = method_severity()
                else:
                    severity = getattr(reviewer2, f'reviewer2_error_{i}_severity', None)
                    if not severity and translation:
                        trans_method = getattr(translation, f'get_final_error_{i}_severity', None)
                        if trans_method:
                            severity = trans_method()

                # Only add if category is not empty/None
                if category and str(category).strip():
                    # Resolve rationale: Reviewer2 → FirstReview → AI
                    ai_rationale = ""
                    r2_rat = getattr(reviewer2, 'reviewer2_rationale', None)
                    fr_rat = getattr(first_review, f'rationale_{i}', None) if first_review else None
                    ai_rat = getattr(first_review.ai_processing_result, f'rationale_{i}', None) if first_review and hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result else None

                    if r2_rat and str(r2_rat).strip():
                        ai_rationale = str(r2_rat).strip()
                    elif fr_rat and str(fr_rat).strip():
                        ai_rationale = str(fr_rat).strip()
                    elif ai_rat and str(ai_rat).strip():
                        ai_rationale = str(ai_rat).strip()

                    # Build complete error data with ALL stage history
                    error_data = {
                        "error_number": i,
                        "category": str(category).strip(),
                        "severity": str(severity).strip() if severity else "",

                        "rationale": ai_rationale,

                        # First Review data for this error
                        "first_review_action": getattr(first_review, f'action_{i}', None) if first_review else None,
                        "first_review_rationale": getattr(first_review, f'rationale_{i}', None) if first_review else None,

                        # Translator data for this error
                        "translator_action": getattr(translation, f'action_{i}', None) if translation else None,
                        "translator_comment": getattr(translation, f'comment_{i}', None) if translation else None,

                        # Reviewer2 data for this error
                        "reviewer2_action": getattr(reviewer2, f'action_{i}', None),
                        "reviewer2_comment": getattr(reviewer2, f'comment_{i}', None),

                        # Arbitrator data (not available at this stage)
                        "arbitrator_action": None,
                        "arbitrator_comment": None,
                    }

                    errors.append(error_data)
            except Exception as e:
                logger.warning(f"Error extracting error {i} from reviewer2: {str(e)}")
                continue

        return {
            "action": reviewer2.action,
            "errors": errors,
            "stage": "reviewer2",
        }
    
    def _get_translation_data(self, translation):
        """Get translation data with complete history from all stages"""
        errors = []

        # Get related objects
        first_review = translation.first_review if hasattr(translation, 'first_review') else None

        # Translation doesn't modify errors, gets from first review
        if first_review:
            for i in range(1, 4):
                try:
                    method_category = getattr(first_review, f'get_final_error_{i}_category', None)
                    method_severity = getattr(first_review, f'get_final_error_{i}_severity', None)

                    if method_category:
                        category = method_category()
                    else:
                        category = getattr(first_review, f'error_{i}_category', None)
                        if not category and hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result:
                            category = getattr(first_review.ai_processing_result, f'error_{i}_category', None)

                    if method_severity:
                        severity = method_severity()
                    else:
                        severity = getattr(first_review, f'error_{i}_severity', None)
                        if not severity and hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result:
                            severity = getattr(first_review.ai_processing_result, f'error_{i}_severity', None)

                    # Only add if category is not empty/None
                    if category and str(category).strip():
                        # Resolve rationale: FirstReview → AI
                        ai_rationale = ""
                        fr_rat = getattr(first_review, f'rationale_{i}', None)
                        ai_rat = getattr(first_review.ai_processing_result, f'rationale_{i}', None) if hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result else None

                        if fr_rat and str(fr_rat).strip():
                            ai_rationale = str(fr_rat).strip()
                        elif ai_rat and str(ai_rat).strip():
                            ai_rationale = str(ai_rat).strip()

                        # Build complete error data with ALL stage history
                        error_data = {
                            "error_number": i,
                            "category": str(category).strip(),
                            "severity": str(severity).strip() if severity else "",

                            "rationale": ai_rationale,

                            # First Review data for this error
                            "first_review_action": getattr(first_review, f'action_{i}', None),
                            "first_review_rationale": getattr(first_review, f'rationale_{i}', None),

                            # Translator data for this error
                            "translator_action": getattr(translation, f'action_{i}', None),
                            "translator_comment": getattr(translation, f'comment_{i}', None),

                            # Reviewer2 data (not available at this stage)
                            "reviewer2_action": None,
                            "reviewer2_comment": None,

                            # Arbitrator data (not available at this stage)
                            "arbitrator_action": None,
                            "arbitrator_comment": None,
                        }

                        errors.append(error_data)
                except Exception as e:
                    logger.warning(f"Error extracting error {i} from translation: {str(e)}")
                    continue

        return {
            "action": translation.action,
            "errors": errors,
            "stage": "translator",
        }
    
    def _get_first_review_data(self, first_review):
        """Get first review data with complete history from all stages"""
        errors = []

        for i in range(1, 4):
            try:
                # Try to get errors from first review or AI processing result
                category = getattr(first_review, f'error_{i}_category', None)
                if not category and hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result:
                    category = getattr(first_review.ai_processing_result, f'error_{i}_category', None)

                severity = getattr(first_review, f'error_{i}_severity', None)
                if not severity and hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result:
                    severity = getattr(first_review.ai_processing_result, f'error_{i}_severity', None)

                # Only add if category is not empty/None
                if category and str(category).strip():
                    # Resolve rationale: FirstReview edited → AI original
                    ai_rationale = ""
                    fr_rat = getattr(first_review, f'rationale_{i}', None)
                    ai_rat = getattr(first_review.ai_processing_result, f'rationale_{i}', None) if hasattr(first_review, 'ai_processing_result') and first_review.ai_processing_result else None

                    if fr_rat and str(fr_rat).strip():
                        ai_rationale = str(fr_rat).strip()
                    elif ai_rat and str(ai_rat).strip():
                        ai_rationale = str(ai_rat).strip()

                    # Build complete error data with ALL stage history
                    error_data = {
                        "error_number": i,
                        "category": str(category).strip(),
                        "severity": str(severity).strip() if severity else "",

                        "rationale": ai_rationale,

                        # First Review data for this error
                        "first_review_action": getattr(first_review, f'action_{i}', None),
                        "first_review_rationale": getattr(first_review, f'rationale_{i}', None),

                        # Translator data (not available at this stage)
                        "translator_action": None,
                        "translator_comment": None,

                        # Reviewer2 data (not available at this stage)
                        "reviewer2_action": None,
                        "reviewer2_comment": None,

                        # Arbitrator data (not available at this stage)
                        "arbitrator_action": None,
                        "arbitrator_comment": None,
                    }

                    errors.append(error_data)
            except Exception as e:
                logger.warning(f"Error extracting error {i} from first review: {str(e)}")
                continue

        return {
            "action": first_review.action,
            "errors": errors,
            "stage": "first_reviewer",
        }
    
    def _calculate_from_reviews(self, job, linguist):
        """
        Calculate statistics directly from review records when LQASegment records don't exist.
        Returns: (segments_data, error_stats, segments_reviewed_count)
        """
        segments_data = []
        error_stats = {"critical": 0, "major": 0, "minor": 0, "total": 0}
        segments_reviewed_count = 0
        
        # Collect all unique segment_orders from all review stages
        segment_orders = set()
        
        # Get all review records for this job with any non-pending individual error actions
        arbitrators = Arbitrator.objects.filter(job=job, is_deleted=False).filter(
            Q(action_1__in=["accept", "reject"]) |
            Q(action_2__in=["accept", "reject"]) |
            Q(action_3__in=["accept", "reject"])
        )
        reviewer2s = Reviewer2.objects.filter(job=job, is_deleted=False).filter(
            Q(action_1__in=["accept", "reject"]) |
            Q(action_2__in=["accept", "reject"]) |
            Q(action_3__in=["accept", "reject"])
        )
        translations = Translation.objects.filter(job=job, is_deleted=False).filter(
            Q(action_1__in=["accept", "reject"]) |
            Q(action_2__in=["accept", "reject"]) |
            Q(action_3__in=["accept", "reject"])
        )
        first_reviews = FirstReview.objects.filter(job=job, is_deleted=False).filter(
            Q(action_1__in=["accept", "reject"]) |
            Q(action_2__in=["accept", "reject"]) |
            Q(action_3__in=["accept", "reject"])
        )
        
        # Collect segment orders
        for review in arbitrators:
            segment_orders.add(review.segment_order)
        for review in reviewer2s:
            segment_orders.add(review.segment_order)
        for review in translations:
            segment_orders.add(review.segment_order)
        for review in first_reviews:
            segment_orders.add(review.segment_order)
        
        logger.info(f"Found {len(segment_orders)} unique segments from review records for job {job.id}")
        
        # For each segment, get the final review stage
        for segment_order in sorted(segment_orders):
            # Check Arbitrator first (final stage)
            # Include arbitrator if ANY individual error action is not pending
            arbitrator = Arbitrator.objects.filter(
                job=job,
                segment_order=segment_order,
                is_deleted=False
            ).filter(
                Q(action_1__in=["accept", "reject"]) |
                Q(action_2__in=["accept", "reject"]) |
                Q(action_3__in=["accept", "reject"])
            ).select_related(
                'reviewer2_review',
                'reviewer2_review__translation',
                'reviewer2_review__translation__first_review',
                'reviewer2_review__translation__first_review__ai_processing_result'
            ).first()

            if arbitrator:
                review_data = self._get_arbitrator_data(arbitrator)
            else:
                # Check Reviewer2
                # Include reviewer2 if ANY individual error action is not pending
                reviewer2 = Reviewer2.objects.filter(
                    job=job,
                    segment_order=segment_order,
                    is_deleted=False
                ).filter(
                    Q(action_1__in=["accept", "reject"]) |
                    Q(action_2__in=["accept", "reject"]) |
                    Q(action_3__in=["accept", "reject"])
                ).select_related(
                    'translation',
                    'translation__first_review',
                    'translation__first_review__ai_processing_result'
                ).first()
                
                if reviewer2:
                    review_data = self._get_reviewer2_data(reviewer2)
                else:
                    # Check Translation
                    # Include translation if ANY individual error action is not pending
                    translation = Translation.objects.filter(
                        job=job,
                        segment_order=segment_order,
                        is_deleted=False
                    ).filter(
                        Q(action_1__in=["accept", "reject"]) |
                        Q(action_2__in=["accept", "reject"]) |
                        Q(action_3__in=["accept", "reject"])
                    ).select_related(
                        'first_review',
                        'first_review__ai_processing_result'
                    ).first()

                    if translation:
                        review_data = self._get_translation_data(translation)
                    else:
                        # Check FirstReview
                        # Include first_review if ANY individual error action is not pending
                        first_review = FirstReview.objects.filter(
                            job=job,
                            segment_order=segment_order,
                            is_deleted=False
                        ).filter(
                            Q(action_1__in=["accept", "reject"]) |
                            Q(action_2__in=["accept", "reject"]) |
                            Q(action_3__in=["accept", "reject"])
                        ).select_related('ai_processing_result').first()

                        if first_review:
                            review_data = self._get_first_review_data(first_review)
                        else:
                            review_data = None
            
            if review_data:
                # Count errors
                errors = review_data.get("errors", [])
                error_counts = {"critical": 0, "major": 0, "minor": 0}
                
                for error in errors:
                    severity = error.get("severity", "").lower()
                    if severity == "critical":
                        error_counts["critical"] += 1
                    elif severity == "major":
                        error_counts["major"] += 1
                    elif severity == "minor":
                        error_counts["minor"] += 1
                
                # Determine status
                status_text = "Upheld" if review_data.get("action") in ["accept"] else "Reviewed"
                
                # Get full segment text from AI processing result or FirstReview
                source_text = f"Segment {segment_order}"
                target_text = ""
                updated_target_text = ""
                
                try:
                    # Try to get from first review's AI processing result
                    first_review = FirstReview.objects.filter(
                        job=job, 
                        segment_order=segment_order, 
                        is_deleted=False
                    ).select_related('ai_processing_result').first()
                    
                    if first_review:
                        if first_review.ai_processing_result:
                            source_text = getattr(first_review.ai_processing_result, 'original_source', source_text) or source_text
                            target_text = getattr(first_review.ai_processing_result, 'original_target', '') or ""
                        
                        # Get final target text from review
                        updated_target_text = getattr(first_review, 'final_target_text', target_text) or target_text
                except Exception as e:
                    logger.warning(f"Could not get full segment text for segment {segment_order}: {str(e)}")
                
                # Get detailed error information from review_data (already has complete structure)
                detailed_errors = errors
                
                segments_data.append({
                    "segment_id": str(segment_order),
                    "segment_order": segment_order,
                    "status": status_text,
                    "source_text": source_text,
                    "target_text": target_text,
                    "updated_target_text": updated_target_text,
                    "error_counts": error_counts,
                    "errors": detailed_errors,
                })
                
                segments_reviewed_count += 1
                
                # Accumulate total error stats
                error_stats["critical"] += error_counts["critical"]
                error_stats["major"] += error_counts["major"]
                error_stats["minor"] += error_counts["minor"]
                error_stats["total"] += error_counts["critical"] + error_counts["major"] + error_counts["minor"]
        
        logger.info(f"Calculated statistics from reviews: {segments_reviewed_count} segments, {error_stats['total']} total errors")
        
        return segments_data, error_stats, segments_reviewed_count



class SegmentDetailAPIView(APIView):
    """
    API endpoint for vendor dashboard to view detailed information about a specific segment
    
    Returns segment details including source text, target text, updated target text, and error details.
    """
    
    permission_classes = [IsAuthenticated, IsLinguistPermission]
    
    @swagger_auto_schema(
        operation_summary="Get segment detail",
        operation_description="""
        Returns detailed information about a specific segment including:
        - Source text
        - Target text (original)
        - Updated target text (final)
        - Error details with category, severity, rationale, and comments
        
        **Authentication Required:** Access token must be provided.
        **Access:** Only users with the 'linguist' role can access this endpoint.
        """,
        tags=["Vendor Dashboard"],
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "segment_order",
                openapi.IN_PATH,
                description="Order number of the segment",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Segment detail retrieved successfully",
                examples={
                    "application/json": {
                        "segment_id": "12",
                        "segment_order": 12,
                        "status": "Upheld",
                        "source_text": "The system must be calibrated before initial use to ensure accurate measurements.",
                        "target_text": "Le système doit être calibré avant la première utilisation pour assurer des mesures précises.",
                        "updated_target_text": "Le système doit être étalonné avant la première utilisation afin de garantir des mesures précises.",
                        "errors": [
                            {
                                "error_number": 1,
                                "category": "Terminology / Incorrect term",
                                "severity": "Major",
                                "rationale": "In technical and metrology contexts, 'étalonner' is the correct standardized term in French...",
                                "comment": "The term 'calibré' is used instead of the preferred technical term 'étalonné'...",
                            }
                        ],
                    }
                },
            ),
            403: "Forbidden - User is not a linguist or no access",
            404: "Segment not found",
        },
    )
    def get(self, request, job_id, segment_order):
        """Get segment detail"""
        try:
            linguist = request.user
            
            # Verify user is linguist
            if linguist.role != ROLE_CHOICES.LINGUISTIC:
                return Response(
                    {"error": "This endpoint is only accessible to users with the linguist role"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get the job and verify it exists
            try:
                job = Job.objects.get(id=job_id, is_deleted=False)
            except Job.DoesNotExist:
                return Response(
                    {"error": f"Job with ID {job_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            
            user_assigned = (
                job.reviewer == linguist
                or job.translator == linguist
                or job.arbitrator == linguist
            )
            
            if not user_assigned:
                return Response(
                    {"error": "You do not have access to this job"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Try to get the segment from LQASegment table first
            segment = LQASegment.objects.filter(
                job=job, segment_order=segment_order
            ).first()
            
            # If segment doesn't exist in LQASegment, get data from review records
            if not segment:
                # Try to get segment data from AIProcessingResult or review records
                segment_data = self._get_segment_data_from_reviews(job, segment_order)
                
                if not segment_data:
                    return Response(
                        {"error": f"Segment {segment_order} not found in job {job_id}"},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                
                # Get final review data
                final_review_data = self._get_final_review_detail_from_order(job, segment_order, linguist)
                
                if not final_review_data:
                    return Response(
                        {"error": "No review data found for this segment"},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                
                # Build response from review data
                response_data = {
                    "segment_id": str(segment_order),
                    "segment_order": segment_order,
                    "status": "Upheld" if final_review_data.get("action") in ["accept"] else "Pending",
                    "source_text": segment_data.get("source_text", ""),
                    "target_text": segment_data.get("target_text", ""),
                    "updated_target_text": final_review_data.get("final_target_text", segment_data.get("target_text", "")),
                    "errors": final_review_data.get("errors", []),
                }
                
                return Response(response_data, status=status.HTTP_200_OK)
            
            # Segment exists in LQASegment table - use it
            # Get final review data
            final_review_data = self._get_final_review_detail(segment, linguist)
            
            if not final_review_data:
                return Response(
                    {"error": "No review data found for this segment"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            
            # Build response
            response_data = {
                "segment_id": segment.segment_id,
                "segment_order": segment.segment_order,
                "status": "Upheld" if final_review_data.get("action") in ["accept"] else "Pending",
                "source_text": segment.source_text,
                "target_text": segment.target_text,
                "updated_target_text": final_review_data.get("final_target_text", segment.target_text),
                "errors": final_review_data.get("errors", []),
            }
            
            return Response(response_data, status=status.HTTP_200_OK)
            
        except Job.DoesNotExist:
            return Response(
                {"error": f"Job with ID {job_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ValueError as e:
            logger.warning(f"Invalid request parameter for segment {segment_order} in job {job_id}: {str(e)}")
            return Response(
                {"error": f"Invalid request: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.error(f"Unexpected error retrieving segment detail for segment {segment_order} in job {job_id}: {str(e)}", exc_info=True)
            return Response(
                {"error": "An unexpected error occurred while retrieving segment details"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
    
    def _get_final_review_detail(self, segment, linguist):
        """Get detailed final review data for a segment"""
        return self._get_final_review_detail_from_order(segment.job, segment.segment_order, linguist)
    
    def _get_final_review_detail_from_order(self, job, segment_order, linguist):
        """Get detailed final review data for a segment by segment_order"""
        # Check Arbitrator first (final stage) - exclude pending
        arbitrator = Arbitrator.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if arbitrator:
            return self._get_arbitrator_detail(arbitrator)
        
        # Check Reviewer2 - exclude pending
        reviewer2 = Reviewer2.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if reviewer2:
            return self._get_reviewer2_detail(reviewer2)
        
        # Check Translation - exclude pending
        translation = Translation.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if translation:
            return self._get_translation_detail(translation)
        
        # Check FirstReview - exclude pending
        first_review = FirstReview.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).exclude(action="pending").first()
        
        if first_review:
            return self._get_first_review_detail(first_review)
        
        return None
    
    def _get_segment_data_from_reviews(self, job, segment_order):
        """Get segment source/target text from review records or AIProcessingResult"""
        # Try to get from AIProcessingResult first (most reliable source)
        ai_result = AIProcessingResult.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).first()
        
        if ai_result:
            return {
                "source_text": ai_result.original_source or "",
                "target_text": ai_result.original_target or "",
            }
        
        # Try to get from FirstReview
        first_review = FirstReview.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).select_related("ai_processing_result").first()
        
        if first_review and first_review.ai_processing_result:
            return {
                "source_text": first_review.ai_processing_result.original_source or "",
                "target_text": first_review.ai_processing_result.original_target or "",
            }
        
        # Try to get from LQASegment as fallback
        segment = LQASegment.objects.filter(
            job=job, segment_order=segment_order
        ).first()
        
        if segment:
            return {
                "source_text": segment.source_text or "",
                "target_text": segment.target_text or "",
            }
        
        return None
    
    def _get_arbitrator_detail(self, arbitrator):
        """Get detailed arbitrator review data"""
        errors = []
        
        # Get rationale and comment
        rationale = arbitrator.arbitrator_rationale
        if not rationale and arbitrator.reviewer2_review:
            rationale = arbitrator.reviewer2_review.reviewer2_rationale
        if not rationale and arbitrator.reviewer2_review and arbitrator.reviewer2_review.translation:
            if arbitrator.reviewer2_review.translation.first_review:
                rationale = arbitrator.reviewer2_review.translation.first_review.rationale
        
        comment = arbitrator.comments
        
        # Get errors
        for i in range(1, 4):
            method_category = getattr(arbitrator, f'get_final_error_{i}_category', None)
            method_severity = getattr(arbitrator, f'get_final_error_{i}_severity', None)
            
            if method_category:
                category = method_category()
            else:
                category = getattr(arbitrator, f'arbitrator_error_{i}_category', None)
                if not category and arbitrator.reviewer2_review:
                    reviewer2_method = getattr(arbitrator.reviewer2_review, f'get_final_error_{i}_category', None)
                    if reviewer2_method:
                        category = reviewer2_method()
            
            if method_severity:
                severity = method_severity()
            else:
                severity = getattr(arbitrator, f'arbitrator_error_{i}_severity', None)
                if not severity and arbitrator.reviewer2_review:
                    reviewer2_method = getattr(arbitrator.reviewer2_review, f'get_final_error_{i}_severity', None)
                    if reviewer2_method:
                        severity = reviewer2_method()
            
            if category:
                errors.append({
                    "error_number": i,
                    "category": category,
                    "severity": severity or "",
                    "rationale": rationale or "",
                    "comment": comment or "",
                })
        
        final_target_method = getattr(arbitrator, 'get_final_target_text', None)
        final_target = final_target_method() if final_target_method else arbitrator.arbitrator_edited_target
        
        return {
            "action": arbitrator.action,
            "final_target_text": final_target,
            "errors": errors,
        }
    
    def _get_reviewer2_detail(self, reviewer2):
        """Get detailed reviewer2 review data"""
        errors = []
        
        rationale = reviewer2.reviewer2_rationale
        comment = reviewer2.comments
        
        for i in range(1, 4):
            method_category = getattr(reviewer2, f'get_final_error_{i}_category', None)
            method_severity = getattr(reviewer2, f'get_final_error_{i}_severity', None)
            
            if method_category:
                category = method_category()
            else:
                category = getattr(reviewer2, f'reviewer2_error_{i}_category', None)
                if not category and reviewer2.translation:
                    trans_method = getattr(reviewer2.translation, f'get_final_error_{i}_category', None)
                    if trans_method:
                        category = trans_method()
            
            if method_severity:
                severity = method_severity()
            else:
                severity = getattr(reviewer2, f'reviewer2_error_{i}_severity', None)
                if not severity and reviewer2.translation:
                    trans_method = getattr(reviewer2.translation, f'get_final_error_{i}_severity', None)
                    if trans_method:
                        severity = trans_method()
            
            if category:
                errors.append({
                    "error_number": i,
                    "category": category,
                    "severity": severity or "",
                    "rationale": rationale or "",
                    "comment": comment or "",
                })
        
        final_target_method = getattr(reviewer2, 'get_final_target_text', None)
        final_target = final_target_method() if final_target_method else reviewer2.reviewer2_edited_target
        
        return {
            "action": reviewer2.action,
            "final_target_text": final_target,
            "errors": errors,
        }
    
    def _get_translation_detail(self, translation):
        """Get detailed translation data"""
        errors = []
        
        comment = translation.comment
        
        if translation.first_review:
            rationale = translation.first_review.rationale
            
            for i in range(1, 4):
                method_category = getattr(translation.first_review, f'get_final_error_{i}_category', None)
                method_severity = getattr(translation.first_review, f'get_final_error_{i}_severity', None)
                
                if method_category:
                    category = method_category()
                else:
                    category = getattr(translation.first_review, f'error_{i}_category', None)
                    if not category and translation.first_review.ai_processing_result:
                        category = getattr(translation.first_review.ai_processing_result, f'error_{i}_category', None)
                
                if method_severity:
                    severity = method_severity()
                else:
                    severity = getattr(translation.first_review, f'error_{i}_severity', None)
                    if not severity and translation.first_review.ai_processing_result:
                        severity = getattr(translation.first_review.ai_processing_result, f'error_{i}_severity', None)
                
                if category:
                    errors.append({
                        "error_number": i,
                        "category": category,
                        "severity": severity or "",
                        "rationale": rationale or "",
                        "comment": comment or "",
                    })
        
        final_target_method = getattr(translation, 'get_final_target_text', None)
        final_target = final_target_method() if final_target_method else None
        
        return {
            "action": translation.action,
            "final_target_text": final_target,
            "errors": errors,
        }
    
    def _get_first_review_detail(self, first_review):
        """Get detailed first review data"""
        errors = []
        
        rationale = first_review.rationale
        
        for i in range(1, 4):
            method_category = getattr(first_review, f'get_final_error_{i}_category', None)
            method_severity = getattr(first_review, f'get_final_error_{i}_severity', None)
            
            if method_category:
                category = method_category()
            else:
                category = getattr(first_review, f'error_{i}_category', None)
                if not category and first_review.ai_processing_result:
                    category = getattr(first_review.ai_processing_result, f'error_{i}_category', None)
            
            if method_severity:
                severity = method_severity()
            else:
                severity = getattr(first_review, f'error_{i}_severity', None)
                if not severity and first_review.ai_processing_result:
                    severity = getattr(first_review.ai_processing_result, f'error_{i}_severity', None)
            
            if category:
                errors.append({
                    "error_number": i,
                    "category": category,
                    "severity": severity or "",
                    "rationale": rationale or "",
                    "comment": "",
                })
        
        final_target_method = getattr(first_review, 'get_final_target_text', None)
        final_target = final_target_method() if final_target_method else first_review.edited_target
        
        return {
            "action": first_review.action,
            "final_target_text": final_target,
            "errors": errors,
        }


class LinguistNotificationsAPIView(APIView):
    """
    API endpoint for vendor dashboard to view pending job notifications.
    
    Returns all pending job assignment notifications for the authenticated linguist.
    These are jobs that have been assigned to the linguist but not yet accepted/rejected.
    """
    
    permission_classes = [IsAuthenticated, IsLinguistPermission]
    
    @swagger_auto_schema(
        operation_summary="Get pending job notifications",
        operation_description="""
        Returns all pending job assignment notifications for the authenticated linguist.
        This endpoint is designed for the vendor dashboard "NEW JOBS" section.
        
        **Authentication Required:** Access token must be provided in the request header.
        **Access:** Only users with the 'linguist' role can access this endpoint.
        
        **Response includes:**
        - Notification ID
        - Job name and project
        - Language pair (source → target)
        - Stage (Reviewer Validation, Translator Response, etc.)
        - Segment count
        - Created date
        - Status
        """,
        tags=["Vendor Dashboard - Notifications"],
        responses={
            200: openapi.Response(
                description="Pending notifications retrieved successfully",
                examples={
                    "application/json": {
                        "results": [
                            {
                                "notification_id": 1,
                                "job_id": 102,
                                "job_name": "Agilent InfinityLab LC Solutions",
                                "project_name": "Shimadzu nexera LC system guide",
                                "languages": "EN → FR",
                                "source_language": "en-US",
                                "target_language": "fr",
                                "stage": "Reviewer Validation",
                                "assigned_role": "reviewer_1",
                                "segment_count": 42,
                                "status": "pending",
                                "created_at": "2025-12-29T10:30:00Z",
                            }
                        ],
                        "count": 1,
                    }
                },
            ),
            403: "Forbidden - User is not a linguist",
        },
    )
    def get(self, request):
        """Get pending job notifications for the authenticated linguist"""
        linguist = request.user
        
        try:
            # Verify user is linguist
            if linguist.role != ROLE_CHOICES.LINGUISTIC:
                return Response(
                    {"error": "This endpoint is only accessible to users with the linguist role"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get all pending notifications for this user
            notifications = JobNotification.objects.filter(
                user=linguist,
                status="pending",
                is_deleted=False
            ).select_related("job", "job__project", "job__source_language", "job__target_language").order_by("-created_at")
            
            # Build response data
            notifications_data = []
            
            for notification in notifications:
                job = notification.job
                
                # Get language codes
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
                
                # Format languages as "EN → FR"
                languages = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
                
                # Get project name
                project_name = (
                    getattr(job.project, "project_name", None)
                    if hasattr(job, "project") and job.project
                    else None
                )
                
                # Get segment count based on assigned role (only count segments eligible for this stage)
                from django.db.models import Q

                if notification.assigned_role == "reviewer_1":
                    # Count all AI Processing segments (matches /api/lqa/first-reviews/<job_id>/)
                    segment_count = AIProcessingResult.objects.filter(
                        job=job,
                        is_deleted=False,
                    ).count()

                elif notification.assigned_role == "translator":
                    # Count Translation records if they exist, otherwise FirstReview with accept/edit
                    segment_count = Translation.objects.filter(
                        job=job,
                        is_deleted=False
                    ).count()
                    if segment_count == 0:
                        # Translation records not created yet, count source FirstReview records
                        segment_count = FirstReview.objects.filter(
                            job=job,
                            is_deleted=False,
                            action__in=["accept", "edit"]
                        ).count()

                elif notification.assigned_role == "reviewer_2":
                    # Count Reviewer2 records eligible for R2's queue —
                    # i.e., excluding locked-everywhere segments where
                    # R2 has nothing actionable. Mirrors the list endpoint.
                    from apps.lqa.views import _locked_everywhere_segment_orders
                    locked_orders = _locked_everywhere_segment_orders(job)
                    segment_count = Reviewer2.objects.filter(
                        job=job,
                        is_deleted=False,
                    ).exclude(segment_order__in=locked_orders).count()
                    if segment_count == 0:
                        # Reviewer2 records not created yet, count Translation
                        # records where translator rejected (also excluding
                        # locked-everywhere).
                        segment_count = Translation.objects.filter(
                            job=job,
                            is_deleted=False,
                            action="reject"
                        ).exclude(segment_order__in=locked_orders).count()

                elif notification.assigned_role == "arbitrator":
                    # Count Arbitrator records if they exist, otherwise Reviewer2 with disputes
                    segment_count = Arbitrator.objects.filter(job=job, is_deleted=False).count()
                    if segment_count == 0:
                        # Arbitrator records not created yet, count Reviewer2
                        # records that escalate to arbitrator (edit, or
                        # reject with a fresh per-error reject).
                        from apps.lqa.views import _reviewer2_eligible_for_arbitrator
                        segment_count = sum(
                            1 for r in Reviewer2.objects.filter(
                                job=job,
                                is_deleted=False,
                                action__in=["edit", "reject"]
                            ).select_related('translation', 'translation__first_review')
                            if _reviewer2_eligible_for_arbitrator(r)
                        )

                else:
                    # Fallback for unknown roles
                    segment_count = 0
                
                # Map role to display name
                stage_display = {
                    "reviewer_1": "Reviewer Validation",
                    "translator": "Translator Response",
                    "reviewer_2": "Reviewer Reconciliation",
                    "arbitrator": "Arbitrator",
                }.get(notification.assigned_role, notification.assigned_role)
                
                notifications_data.append({
                    "notification_id": notification.id,
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "project_name": project_name,
                    "languages": languages,
                    "source_language": source_lang,
                    "target_language": target_lang,
                    "stage": stage_display,
                    "assigned_role": notification.assigned_role,
                    "segment_count": segment_count,
                    "status": notification.status,
                    "created_at": notification.created_at.isoformat() if notification.created_at else None,
                })
            
            return Response({
                "results": notifications_data,
                "count": len(notifications_data),
            }, status=status.HTTP_200_OK)
            
        except ValueError as e:
            logger.warning(f"Invalid request parameter: {str(e)}")
            return Response(
                {"error": f"Invalid request: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.error(f"Unexpected error retrieving notifications for linguist {linguist.id}: {str(e)}", exc_info=True)
            return Response(
                {"error": "An unexpected error occurred while retrieving notifications"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class JobNotificationActionAPIView(APIView):
    """
    API endpoint for linguists to accept or reject job notifications.
    
    When a linguist accepts a notification, the job stage status is updated to 'in-progress'.
    When rejected, the notification is marked as rejected and the PM can reassign.
    """
    
    permission_classes = [IsAuthenticated, IsLinguistPermission]
    
    @swagger_auto_schema(
        operation_summary="Accept or reject a job notification",
        operation_description="""
        Allows a linguist to accept or reject a pending job notification.
        
        **Authentication Required:** Access token must be provided in the request header.
        **Access:** Only users with the 'linguist' role can access this endpoint.
        
        **Actions:**
        - accept: Accept the job assignment, starts the job stage
        - reject: Reject the assignment, allows PM to reassign
        """,
        tags=["Vendor Dashboard - Notifications"],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["action"],
            properties={
                "action": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    enum=["accept", "reject"],
                    description="Action to take on the notification",
                ),
                "reason": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Optional reason for rejection",
                    nullable=True,
                ),
            },
            example={"action": "accept"},
        ),
        responses={
            200: openapi.Response(
                description="Action completed successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Job accepted successfully",
                        "notification_id": 1,
                        "job_id": 102,
                        "job_name": "Agilent InfinityLab LC Solutions",
                        "new_status": "accepted",
                    }
                },
            ),
            400: "Bad request - Invalid action or missing data",
            403: "Forbidden - User is not a linguist or doesn't have access",
            404: "Notification not found",
        },
    )
    def post(self, request, notification_id):
        """Accept or reject a job notification"""
        linguist = request.user
        
        try:
            # Verify user is linguist
            if linguist.role != ROLE_CHOICES.LINGUISTIC:
                return Response(
                    {"error": "This endpoint is only accessible to users with the linguist role"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get the notification
            try:
                notification = JobNotification.objects.get(
                    id=notification_id,
                    user=linguist,
                    is_deleted=False
                )
            except JobNotification.DoesNotExist:
                return Response(
                    {"error": f"Notification with ID {notification_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            
            # Check if notification is still pending
            if notification.status != "pending":
                return Response(
                    {"error": f"Notification has already been {notification.status}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Get the action from request
            action = request.data.get("action")
            if action not in ["accept", "reject"]:
                return Response(
                    {"error": "Invalid action. Must be 'accept' or 'reject'"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            job = notification.job
            
            if action == "accept":
                # Accept the notification
                notification.accept()
                
                # Update job stage status to in-progress based on assigned role
                role_to_status_field = {
                    "reviewer_1": "reviewer_1_status",
                    "translator": "translator_status",
                    "reviewer_2": "reviewer_2_status",
                    "arbitrator": "arbitrator_status",
                }
                
                status_field = role_to_status_field.get(notification.assigned_role)
                if status_field and hasattr(job, status_field):
                    setattr(job, status_field, "in-progress")
                    job.save(update_fields=[status_field, "updated_at"])
                    
                    logger.info(f"Job {job.id} stage {notification.assigned_role} status updated to in-progress by linguist {linguist.id}")
                else:
                    logger.warning(f"No status field found for role {notification.assigned_role} on job {job.id}")
                
                return Response({
                    "success": True,
                    "message": "Job accepted successfully",
                    "notification_id": notification.id,
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "assigned_role": notification.assigned_role,
                    "stage_status": getattr(job, status_field) if status_field else None,
                    "new_status": "accepted",
                }, status=status.HTTP_200_OK)
                
            else:  # action == "reject"
                reason = request.data.get("reason")
                notification.reject(reason=reason)
                
                # Optionally reset the stage status to pending for reassignment
                role_to_status_field = {
                    "reviewer_1": "reviewer_1_status",
                    "translator": "translator_status",
                    "reviewer_2": "reviewer_2_status",
                    "arbitrator": "arbitrator_status",
                }
                
                status_field = role_to_status_field.get(notification.assigned_role)
                if status_field and hasattr(job, status_field):
                    # Reset to pending so PM can reassign
                    setattr(job, status_field, "pending")
                    job.save(update_fields=[status_field, "updated_at"])
                
                # Optionally clear the assignment so PM can reassign
                role_to_user_field = {
                    "reviewer_1": "reviewer",
                    "translator": "translator",
                    "reviewer_2": "reviewer",  # Same as reviewer_1
                    "arbitrator": "arbitrator",
                }
                
                user_field = role_to_user_field.get(notification.assigned_role)
                if user_field and hasattr(job, user_field):
                    setattr(job, user_field, None)
                    job.save(update_fields=[user_field, "updated_at"])
                
                logger.info(f"Job {job.id} notification {notification_id} rejected by linguist {linguist.id}: {reason}")
                
                return Response({
                    "success": True,
                    "message": "Job rejected successfully",
                    "notification_id": notification.id,
                    "job_id": job.id,
                    "job_name": getattr(job, "name", f"Job {job.id}"),
                    "new_status": "rejected",
                    "reason": reason,
                }, status=status.HTTP_200_OK)
            
        except ValueError as e:
            logger.warning(f"Invalid request parameter for notification {notification_id}: {str(e)}")
            return Response(
                {"error": f"Invalid request: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.error(f"Unexpected error processing notification {notification_id}: {str(e)}", exc_info=True)
            return Response(
                {"error": "An unexpected error occurred while processing the notification"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class JobNotificationDetailAPIView(APIView):
    """
    API endpoint to view details of a specific job notification.
    
    Returns detailed information about a job notification including
    the job details, for the "View details" action.
    """
    
    permission_classes = [IsAuthenticated, IsLinguistPermission]
    
    @swagger_auto_schema(
        operation_summary="Get job notification details",
        operation_description="""
        Returns detailed information about a specific job notification.
        This endpoint powers the "View details" button in the notification.
        
        **Authentication Required:** Access token must be provided in the request header.
        **Access:** Only users with the 'linguist' role can access this endpoint.
        """,
        tags=["Vendor Dashboard - Notifications"],
        responses={
            200: openapi.Response(
                description="Notification details retrieved successfully",
                examples={
                    "application/json": {
                        "notification_id": 1,
                        "job_id": 102,
                        "job_name": "Agilent InfinityLab LC Solutions",
                        "project_name": "Shimadzu nexera LC system guide",
                        "project_description": "Technical documentation translation",
                        "languages": "EN → FR",
                        "source_language": "en-US",
                        "target_language": "fr",
                        "stage": "Reviewer Validation",
                        "assigned_role": "reviewer_1",
                        "segment_count": 42,
                        "word_count": 1250,
                        "status": "pending",
                        "created_at": "2025-12-29T10:30:00Z",
                        "job_details": {
                            "description": "Review technical documentation for accuracy",
                            "quality_framework": "MQM-DQF",
                            "due_date": None,
                        },
                    }
                },
            ),
            403: "Forbidden - User is not a linguist or doesn't have access",
            404: "Notification not found",
        },
    )
    def get(self, request, notification_id):
        """Get job notification details"""
        linguist = request.user
        
        try:
            # Verify user is linguist
            if linguist.role != ROLE_CHOICES.LINGUISTIC:
                return Response(
                    {"error": "This endpoint is only accessible to users with the linguist role"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            
            # Get the notification
            try:
                notification = JobNotification.objects.select_related(
                    "job", "job__project", "job__source_language", 
                    "job__target_language", "job__quality_framework"
                ).get(
                    id=notification_id,
                    user=linguist,
                    is_deleted=False
                )
            except JobNotification.DoesNotExist:
                return Response(
                    {"error": f"Notification with ID {notification_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            
            job = notification.job
            
            # Get language codes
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
            
            # Format languages as "EN → FR"
            languages = f"{source_lang.upper() if source_lang else 'N/A'} → {target_lang.upper() if target_lang else 'N/A'}"
            
            # Get project info
            project_name = None
            project_description = None
            if hasattr(job, "project") and job.project:
                project_name = getattr(job.project, "project_name", None)
                project_description = getattr(job.project, "description", None)
            
            # Get segment and word count
            segment_count = LQASegment.objects.filter(job=job).count()
            if segment_count == 0:
                segment_count = AIProcessingResult.objects.filter(job=job, is_deleted=False).count()
            
            word_count = getattr(job, "total_words_count", None) or 0
            
            # Get quality framework name
            quality_framework = None
            if hasattr(job, "quality_framework") and job.quality_framework:
                quality_framework = getattr(job.quality_framework, "name", None)
            
            # Map role to display name
            stage_display = {
                "reviewer_1": "Reviewer Validation",
                "translator": "Translator Response",
                "reviewer_2": "Reviewer Reconciliation",
                "arbitrator": "Arbitrator",
            }.get(notification.assigned_role, notification.assigned_role)
            
            # Mark notification as read
            notification.mark_as_read()
            
            response_data = {
                "notification_id": notification.id,
                "job_id": job.id,
                "job_name": getattr(job, "name", f"Job {job.id}"),
                "project_name": project_name,
                "project_description": project_description,
                "languages": languages,
                "source_language": source_lang,
                "target_language": target_lang,
                "stage": stage_display,
                "assigned_role": notification.assigned_role,
                "segment_count": segment_count,
                "word_count": word_count,
                "status": notification.status,
                "created_at": notification.created_at.isoformat() if notification.created_at else None,
                "job_details": {
                    "description": getattr(job, "description", None),
                    "quality_framework": quality_framework,
                    "due_date": None,  # Add due_date if field exists
                },
            }
            
            return Response(response_data, status=status.HTTP_200_OK)
            
        except ValueError as e:
            logger.warning(f"Invalid request parameter for notification {notification_id}: {str(e)}")
            return Response(
                {"error": f"Invalid request: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.error(f"Unexpected error retrieving notification {notification_id}: {str(e)}", exc_info=True)
            return Response(
                {"error": "An unexpected error occurred while retrieving notification details"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
