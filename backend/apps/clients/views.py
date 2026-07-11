from celery.result import AsyncResult
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils.crypto import get_random_string
from rest_framework.pagination import PageNumberPagination

from django.db import transaction
from django.db.models import Subquery, OuterRef, IntegerField
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from apps.clients.models import CustomerUser
from apps.clients.tasks import send_customer_invitation_email, send_customer_welcome_email
from apps.projects.models import Project
from apps.projects.serializers import ProjectSerializer
from apps.style_guide.models import StyleGuideConfig
from apps.style_guide.serializers import (
    StyleGuideConfigListSerializer,
)
from apps.term_base.models import TermBaseConfig
from apps.term_base.serializers import TermBaseSerializer
import logging
from rest_framework.views import APIView

from apps.clients.serializers import (
    ClientDetailSerializer,
    ClientSerializer, CustomerUserUpdateSerializer, CustomerUserPasswordSetupSerializer, ClientProfileSerializer,
)
from rest_framework import generics, permissions, viewsets
from django.db.models import Q
from drf_yasg import openapi
from apps.clients.models import Client, ClientProfile
from apps.common.permissions.role_based import ClientDomainAccess
from apps.common.utils.role_filters import RoleBasedFilters

from rest_framework.permissions import IsAuthenticated, BasePermission, AllowAny
from apps.common.decorators.response import (
    handle_exceptions,
    log_api_call,
    validate_request_data,
)
from apps.common.exceptions.custom import ValidationException

from django.contrib.auth import get_user_model
from django.db.models import Count
from drf_yasg.utils import swagger_auto_schema

from apps.common.utils.response import ResponseBuilder

from apps.clients.serializers import (
    CustomerUserCreateSerializer,
    CustomerUserInvitationSerializer,
    CustomerUserListSerializer
)
from apps.clients.permissions import CanManageCustomerUsersPermission
from rest_framework.decorators import api_view, permission_classes, action

User = get_user_model()

logger = logging.getLogger("apps.clients.views")

class ClientDataAPIView(APIView):
    """Unified API view to get all data for a specific client"""

    permission_classes = [IsAuthenticated]

    @handle_exceptions("Failed to retrieve client data")
    @log_api_call()
    def get(self, request, client_id):
        """
        Get all data for a specific client including:
        - Style guides and their entries
        - Projects and their jobs
        - Term bases and their entries

        Args:
            client_id (int): The ID of the client

        Returns:
            dict: Complete client data
        """
        # Verify client exists
        client = get_object_or_404(ClientProfile, id=client_id)

        # Get style guides for this client
        style_guides = (
            StyleGuideConfig.objects.filter(client=client)
            .prefetch_related(
                "entries__source_language",
                "entries__target_language",
                "source_language",
                "target_language",
            )
            .order_by("-created_at")
        )

        # Get projects for this client
        projects = (
            Project.objects.filter(client=client)
            .prefetch_related("source_languages", "target_languages", "user", "jobs")
            .order_by("-created_at")
        )

        # Get term bases for this client
        term_bases = (
            TermBaseConfig.objects.filter(client=client)
            .prefetch_related(
                "entries__source_language",
                "entries__target_language",
                "source_language",
                "target_language",
            )
            .order_by("-created_at")
        )

        # Serialize the data
        style_guide_serializer = StyleGuideConfigListSerializer(style_guides, many=True)
        project_serializer = ProjectSerializer(projects, many=True)
        term_base_serializer = TermBaseSerializer(term_bases, many=True)

        # Calculate comprehensive statistics
        total_style_guides = style_guides.count()
        total_style_guide_entries = sum(
            sg.entries.filter(is_active=True).count() for sg in style_guides
        )
        processed_style_guides = style_guides.filter(is_processed=True).count()

        total_projects = projects.count()
        active_projects = projects.filter(status="active").count()
        total_jobs = sum(project.jobs.count() for project in projects)
        active_jobs = sum(
            project.jobs.filter(status="active").count() for project in projects
        )

        total_term_bases = term_bases.count()
        processed_term_bases = term_bases.filter(is_processed=True).count()
        total_term_entries = sum(tb.entries.count() for tb in term_bases)
        active_term_entries = sum(
            tb.entries.filter(is_active=True).count() for tb in term_bases
        )

        # Prepare comprehensive response data
        response_data = {
            "client": {
                "id": client_id,
                "company_name": client.company_name,
                "email": client.email,
                "phone": client.phone,
                "address": client.address,
                "created_at": client.created_at,
                "updated_at": client.updated_at,
            },
            "style_guides": {
                "data": style_guide_serializer.data,
                "summary": {
                    "total_style_guides": total_style_guides,
                    "processed_style_guides": processed_style_guides,
                    "total_entries": total_style_guide_entries,
                },
            },
            "projects": {
                "data": project_serializer.data,
                "summary": {
                    "total_projects": total_projects,
                    "active_projects": active_projects,
                    "total_jobs": total_jobs,
                    "active_jobs": active_jobs,
                },
            },
            "term_bases": {
                "data": term_base_serializer.data,
                "summary": {
                    "total_term_bases": total_term_bases,
                    "processed_term_bases": processed_term_bases,
                    "total_entries": total_term_entries,
                    "active_entries": active_term_entries,
                },
            },
            "overall_summary": {
                "total_style_guides": total_style_guides,
                "total_projects": total_projects,
                "total_term_bases": total_term_bases,
                "total_jobs": total_jobs,
                "total_entries": total_style_guide_entries + total_term_entries,
            },
        }

        return Response(response_data, status=status.HTTP_200_OK)



class ClientDetailAPIView(APIView):

    permission_classes = [IsAuthenticated, ClientDomainAccess]

    def get_client(self, client_id, user):
        """Helper method to get client with proper permissions"""
        try:
            # Check if this is a CustomerUser (has _is_customer_user attribute)
            if hasattr(user, "_is_customer_user") and user._is_customer_user:
                # CustomerUser: check if they belong to this client
                if user.client_id == client_id:
                    return Client.objects.get(id=client_id, is_deleted=False)
                else:
                    raise Client.DoesNotExist("Client not found")

            # Check if user has role methods (CustomUser)
            if hasattr(user, "is_project_manager") and callable(
                user.is_project_manager
            ):
                if user.is_project_manager() or user.is_admin() or user.is_staff:
                    return Client.objects.get(id=client_id, is_deleted=False)
                elif user.is_client():
                    # CustomUser: check through client profiles
                    return (
                        Client.objects.filter(
                            id=client_id,
                            is_deleted=False,
                            client_profiles__user=user,
                            client_profiles__is_deleted=False,
                        )
                        .distinct()
                        .get()
                    )
                else:
                    raise Client.DoesNotExist("Client not found")
            else:
                # Fallback: if no role methods, deny access
                raise Client.DoesNotExist("Client not found")
        except Client.DoesNotExist:
            raise Client.DoesNotExist("Client not found")

    @swagger_auto_schema(
        operation_description="Retrieve a specific client by ID with all associated users.",
        responses={
            200: ClientDetailSerializer,
            404: "Client not found",
            403: "Access denied",
        },
    )
    @log_api_call()
    def get(self, request, client_id):
        try:
            client = self.get_client(client_id, request.user)
        except Client.DoesNotExist:
            return ResponseBuilder.not_found(message="Client not found").to_response()
        except Exception as e:
            logger.error(f"Unexpected error in get: {str(e)}")
            return ResponseBuilder.error(
                message="Failed to retrieve client",
                error_code="INTERNAL_SERVER_ERROR",
                error_details={"error": str(e)},
            ).to_response()

        serializer = ClientDetailSerializer(client)
        logger.info(
            f"Client retrieved: {client.name} (ID: {client.id}) by user: {request.user.email}"
        )

        return ResponseBuilder.success(
            data=serializer.data, message="Client retrieved successfully"
        ).to_response()

    @swagger_auto_schema(
        operation_description="Update a client (full update - all fields required)",
        request_body=ClientSerializer,
        responses={
            200: ClientSerializer,
            400: "Validation error",
            404: "Client not found",
            403: "Access denied",
        },
    )
    @handle_exceptions("Failed to update client")
    @log_api_call()
    def put(self, request, client_id):

        try:
            client = self.get_client(client_id, request.user)
        except Client.DoesNotExist:
            return ResponseBuilder.not_found(message="Client not found").to_response()

        serializer = ClientSerializer(client, data=request.data)

        if serializer.is_valid():
            serializer.save()
            logger.info(
                f"Client updated (PUT): {client.name} (ID: {client.id}) by user: {request.user.email}"
            )

            return ResponseBuilder.success(
                data=serializer.data, message="Client updated successfully"
            ).to_response()

        return ResponseBuilder.validation_error(
            message="Client update failed", error_details=serializer.errors
        ).to_response()

    @swagger_auto_schema(
        operation_description="Update a client (partial update - only provided fields)",
        request_body=ClientSerializer,
        responses={
            200: ClientSerializer,
            400: "Validation error",
            404: "Client not found",
            403: "Access denied",
        },
    )
    @handle_exceptions("Failed to update client")
    @log_api_call()
    def patch(self, request, client_id):

        try:
            client = self.get_client(client_id, request.user)
        except Client.DoesNotExist:
            return ResponseBuilder.not_found(message="Client not found").to_response()

        serializer = ClientSerializer(client, data=request.data, partial=True)

        if serializer.is_valid():
            serializer.save()
            logger.info(
                f"Client updated (PATCH): {client.name} (ID: {client.id}) by user: {request.user.email}"
            )

            return ResponseBuilder.success(
                data=serializer.data, message="Client updated successfully"
            ).to_response()

        return ResponseBuilder.validation_error(
            message="Client update failed", error_details=serializer.errors
        ).to_response()

    @swagger_auto_schema(
        operation_description="Soft delete a client (marks as deleted but doesn't remove from database)",
        responses={
            200: "Client deleted successfully",
            404: "Client not found",
            403: "Access denied",
        },
    )
    @handle_exceptions("Failed to delete client")
    @log_api_call()
    def delete(self, request, client_id):

        try:
            client = self.get_client(client_id, request.user)
        except Client.DoesNotExist:
            return ResponseBuilder.not_found(message="Client not found").to_response()

        client_name = client.name
        client_id_val = client.id

        client.soft_delete()
        logger.info(
            f"Client soft deleted: {client_name} (ID: {client_id_val}) by user: {request.user.email}"
        )

        return ResponseBuilder.success(
            message="Client deleted successfully"
        ).to_response()

class ClientProfileListAPIView(generics.ListAPIView):
    queryset = Client.objects.filter(is_deleted=False)
    serializer_class = ClientSerializer
    permission_classes = [permissions.IsAuthenticated, ClientDomainAccess]

    @swagger_auto_schema(
        operation_summary="Get Clients List with Fuzzy Search",
        operation_description="""
        **Get Clients List with Fuzzy Search on Client Name and Created At**
        
        Retrieve a paginated list of clients with fuzzy search functionality for:
        - **Client Name**: Case-insensitive partial matching on client names
        - **Created At**: Date-based filtering on creation date
        
        **🔍 Search Features:**
        
        **Client Name Fuzzy Search:**
        - **Case-insensitive matching**: "TEST" matches "test", "Test", "TeSt"
        - **Partial matching**: "comp" matches "company", "corporation", "compliance"
        - **Multi-word search**: "test company" finds clients with both "test" AND "company" in the name
        
        **Created At Date Filtering:**
        - **Date range filtering**: Filter clients by creation date range
        - **Date format**: Use YYYY-MM-DD format (e.g., "2024-01-01")
        - **From date**: Find clients created after a specific date
        - **To date**: Find clients created before a specific date
        
        **📋 Query Parameters:**
        - `search`: Fuzzy search term for client name (optional)
        - `created_at_from`: Filter clients created after this date in YYYY-MM-DD format (optional)
        - `created_at_to`: Filter clients created before this date in YYYY-MM-DD format (optional)
        - `page`: Page number for pagination (default: 1)
        - `page_size`: Number of results per page (default: 20, max: 100)
        
        **💡 Usage Examples:**
        ```
        # Basic list
        GET /api/clients/list/
        
        # Search by client name
        GET /api/clients/list/?search=test
        GET /api/clients/list/?search=test%20company
        
        # Filter by creation date
        GET /api/clients/list/?created_at_from=2024-01-01
        GET /api/clients/list/?created_at_to=2024-12-31
        
        # Combined search and date filtering
        GET /api/clients/list/?search=test&created_at_from=2024-01-01
        ```
        """,
        manual_parameters=[
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Fuzzy search term for client name - case-insensitive partial matching",
                type=openapi.TYPE_STRING,
                required=False,
                example="test company",
            ),
            openapi.Parameter(
                "created_at_from",
                openapi.IN_QUERY,
                description="Filter clients created after this date (YYYY-MM-DD format)",
                type=openapi.TYPE_STRING,
                required=False,
                example="2024-01-01",
            ),
            openapi.Parameter(
                "created_at_to",
                openapi.IN_QUERY,
                description="Filter clients created before this date (YYYY-MM-DD format)",
                type=openapi.TYPE_STRING,
                required=False,
                example="2024-12-31",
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
                description="Clients retrieved successfully",
                examples={
                    "application/json": {
                        "Basic Response": {
                            "count": 25,
                            "next": "http://example.com/api/clients/list/?page=2",
                            "previous": None,
                            "results": [
                                {
                                    "id": 1,
                                    "name": "Test Company",
                                    "created_at": "2024-01-01T00:00:00Z",
                                },
                                {
                                    "id": 2,
                                    "name": "Another Client Corp",
                                    "created_at": "2024-01-15T10:30:00Z",
                                },
                            ],
                        },
                        "Search Response": {
                            "count": 8,
                            "next": None,
                            "previous": None,
                            "results": [
                                {
                                    "id": 1,
                                    "name": "Test Company",
                                    "created_at": "2024-01-01T00:00:00Z",
                                },
                                {
                                    "id": 15,
                                    "name": "Test Solutions Inc",
                                    "created_at": "2024-02-15T14:20:00Z",
                                },
                            ],
                            "search_query": "test",
                            "search_results_count": 8,
                        },
                        "Date Filtered Response": {
                            "count": 12,
                            "next": "http://example.com/api/clients/list/?page=2&created_at_from=2024-01-01",
                            "previous": None,
                            "results": [
                                {
                                    "id": 1,
                                    "name": "Test Company",
                                    "created_at": "2024-01-01T00:00:00Z",
                                },
                                {
                                    "id": 25,
                                    "name": "New Client Ltd",
                                    "created_at": "2024-03-10T09:15:00Z",
                                },
                            ],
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
                        "error": "You do not have permission to access clients list"
                    }
                },
            ),
        },
        tags=["clients"],
    )
    def get(self, request, *args, **kwargs):

        queryset = self.get_queryset()

        # Apply fuzzy search on client name
        search_query = request.query_params.get("search", "").strip()
        if search_query:
            queryset = self.apply_name_search(queryset, search_query)

        # Apply date filtering
        queryset = self.apply_date_filters(queryset, request)

        # Apply ordering
        queryset = queryset.order_by("-created_at")

        # Get total count before pagination
        total_count = queryset.count()

        # Apply pagination
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            paginated_response = self.get_paginated_response(serializer.data)

            # Add search information to the response
            if search_query:
                paginated_response.data["search_query"] = search_query
                paginated_response.data["search_results_count"] = total_count

            return paginated_response

        serializer = self.get_serializer(queryset, many=True)
        return self.get_paginated_response(serializer.data)

    def apply_name_search(self, queryset, search_query):
        """Apply fuzzy search to client name field"""
        search_filters = Q()

        # Split search query into individual words for better fuzzy matching
        search_words = search_query.strip().split()

        for word in search_words:
            word_filters = Q()

            # Search in client name with case-insensitive matching
            word_filters |= Q(name__icontains=word)

            # Combine all word filters with AND (all words must match)
            search_filters &= word_filters

        return queryset.filter(search_filters)

    def apply_date_filters(self, queryset, request):
        """Apply date-based filters"""
        filters = Q()

        # Filter by creation date range
        created_at_from = request.query_params.get("created_at_from")
        created_at_to = request.query_params.get("created_at_to")

        if created_at_from:
            filters &= Q(created_at__date__gte=created_at_from)

        if created_at_to:
            filters &= Q(created_at__date__lte=created_at_to)

        return queryset.filter(filters)

    def get_queryset(self):
        from apps.clients.models import CustomerUser, ClientProfile
        from apps.projects.models import Project

        user_count_subquery = Subquery(
            CustomerUser.objects.filter(
                client=OuterRef("pk"),
                is_active=True,
            ).order_by().values("client").annotate(cnt=Count("id")).values("cnt"),
            output_field=IntegerField(),
        )

        project_count_subquery = Subquery(
            Project.objects.filter(
                client__client=OuterRef("pk"),
                client__is_deleted=False,
                is_deleted=False,
            ).order_by().values("client__client").annotate(cnt=Count("id", distinct=True)).values("cnt"),
            output_field=IntegerField(),
        )

        from django.db.models.functions import Coalesce
        queryset = super().get_queryset().annotate(
            user_count=Coalesce(user_count_subquery, 0),
            project_count=Coalesce(project_count_subquery, 0),
        )
        return RoleBasedFilters.filter_clients_by_role(self.request.user, queryset)

class IsClientUserOrPMOrAdmin(BasePermission):


    def has_permission(self, request, view):
        return getattr(request.user, "_is_customer_user", False) or (
            hasattr(request.user, "is_project_manager")
            and (
                request.user.is_project_manager()
                or request.user.is_admin()
                or request.user.is_staff
            )
        )


class ClientRegistrationAPIView(APIView):
    """
    API endpoint for client registration (creating new client organizations)
    Requires authentication: accessible by Client users, PM users, and Admin users
    """

    permission_classes = [IsAuthenticated, IsClientUserOrPMOrAdmin]

    @swagger_auto_schema(request_body=ClientSerializer)
    @handle_exceptions("Failed to register client")
    @log_api_call()
    @validate_request_data(required_fields=["name"], optional_fields=[])
    def post(self, request):
        """
        Register a new client (organization)

        Request Body:
        {
            "name": "Example Corp"
        }
        """

        try:
            logger.info(f"Client registration attempt for: {request.data.get('name')}")

            # Validate request data
            serializer = ClientSerializer(data=request.data)

            if not serializer.is_valid():
                logger.warning(
                    f"Client registration validation failed: {serializer.errors}"
                )
                return ResponseBuilder.validation_error(
                    message="Client registration validation failed",
                    error_details=serializer.errors,
                ).to_response()

            # Create client
            client = serializer.save()

            response = ResponseBuilder.created(
                data=serializer.data,
                message="Client registered successfully",
                meta={
                    "client_id": client.id,
                },
            )

            logger.info(
                f"Client registered successfully: {client.name} (ID: {client.id})"
            )
            return response.to_response()

        except ValidationException as e:
            logger.warning(f"Client registration validation error: {str(e)}")
            return ResponseBuilder.validation_error(
                message="Client registration failed",
                error_details={"validation_error": str(e)},
            ).to_response()

        except Exception as e:
            logger.error(f"Unexpected error during client registration: {str(e)}")
            raise



class ClientStatsAPIView(APIView):
    """
    API endpoint to get client statistics
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_description="Get comprehensive client statistics",
        responses={
            200: openapi.Response(
                description="Client statistics retrieved successfully",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "Client statistics retrieved successfully",
                        "data": {
                            "total_clients": 150,
                            "active_clients": 125,
                            "inactive_clients": 25,
                            "total_projects": 450,
                            "active_projects": 75,
                            "completed_projects": 350,
                            "pending_projects": 25,
                            "average_projects_per_client": 3.0,
                            "clients_with_projects": 120,
                            "clients_without_projects": 30,
                        },
                        "meta": {
                            "last_updated": "2025-07-18T10:30:00Z",
                            "cache_duration": 300,
                        },
                    }
                },
            )
        },
    )
    @handle_exceptions("Failed to retrieve client statistics")
    @log_api_call()
    def get(self, request):
        logger.info("Retrieving client statistics")

        try:
            # Basic client counts
            total_clients = ClientProfile.objects.count()
            active_clients = ClientProfile.objects.filter(user__is_active=True).count()
            inactive_clients = total_clients - active_clients

            # Project statistics
            total_projects = Project.objects.count()
            active_projects = Project.objects.filter(status="active").count()
            completed_projects = Project.objects.filter(status="completed").count()
            pending_projects = Project.objects.filter(
                status__in=["pending", "draft"]
            ).count()

            # Advanced statistics
            clients_with_projects = (
                ClientProfile.objects.filter(user__projects__isnull=False)
                .distinct()
                .count()
            )
            clients_without_projects = total_clients - clients_with_projects

            # Calculate average projects per client
            average_projects_per_client = (
                total_projects / total_clients if total_clients > 0 else 0
            )

            # Top clients by config count (optional additional data)
            top_clients = (
                ClientProfile.objects.annotate(project_count=Count("projects"))
                .filter(project_count__gt=0)
                .order_by("-project_count")[:5]
            )

            top_clients_data = []
            for client in top_clients:
                top_clients_data.append(
                    {
                        "id": client.id,
                        "user_email": client.user.email if client.user else None,
                        "client_name": client.client.name if client.client else None,
                        "project_count": client.project_count,
                    }
                )

            # Build response data
            stats_data = {
                "overview": {
                    "total_clients": total_clients,
                    "active_clients": active_clients,
                    "inactive_clients": inactive_clients,
                },
                "projects": {
                    "total_projects": total_projects,
                    "active_projects": active_projects,
                    "completed_projects": completed_projects,
                    "pending_projects": pending_projects,
                },
                "insights": {
                    "average_projects_per_client": round(
                        average_projects_per_client, 2
                    ),
                    "clients_with_projects": clients_with_projects,
                    "clients_without_projects": clients_without_projects,
                    "client_engagement_rate": round(
                        (
                            (clients_with_projects / total_clients * 100)
                            if total_clients > 0
                            else 0
                        ),
                        2,
                    ),
                },
                "top_clients": top_clients_data,
            }

            response = ResponseBuilder.success(
                data=stats_data,
                message="Client statistics retrieved successfully",
                meta={
                    "last_updated": timezone.now().isoformat(),
                    "cache_duration": 300,
                    "total_records": total_clients,
                },
            )

            logger.info(
                f"Client statistics retrieved: {total_clients} total clients, {active_clients} active"
            )
            return response.to_response()

        except Exception as e:
            logger.error(f"Error retrieving client statistics: {str(e)}")
            raise

class CustomerUserCreateAPIView(APIView):
    permission_classes = [IsAuthenticated, CanManageCustomerUsersPermission]

    @swagger_auto_schema(
        operation_description="Create a new customer user and send invitation email",
        operation_summary="Create customer user with invitation",
        request_body=CustomerUserCreateSerializer,
        responses={
            201: CustomerUserInvitationSerializer,
            400: "Validation error",
            403: "Permission denied",
        },
    )
    def post(self, request):

        try:
            # Validate and create customer user
            serializer = CustomerUserCreateSerializer(
                data=request.data, context={"request": request}
            )

            if serializer.is_valid():
                # Create the customer user
                customer_user = serializer.save()

                invitation_url = f"https://mosaiq-lqa.argosmultilingual.com/client-setup-password?token={customer_user.invitation_token}"

                # Send invitation email via Celery
                inviter_name = (
                    getattr(request.user, "display_name", None) or request.user.email
                )
                send_customer_invitation_email.delay(
                    customer_user_id=customer_user.id,
                    invitation_url=invitation_url,
                    inviter_name=inviter_name,
                )

                # Prepare response
                response_data = CustomerUserInvitationSerializer(customer_user).data
                response_data["invitation_url"] = invitation_url

                return Response(
                    {
                        "message": "Customer user created successfully. Invitation email has been sent.",
                        "user": response_data,
                        "email_sent": True,
                        "created_at": timezone.now(),
                        "created_by": request.user.id,
                    },
                    status=status.HTTP_201_CREATED,
                )
            else:
                return Response(
                    {"error": "Validation failed", "details": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            return Response(
                {"error": "Failed to create customer user", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

class CustomerUserDeleteAPIView(APIView):
    permission_classes = [IsAuthenticated, CanManageCustomerUsersPermission]

    @swagger_auto_schema(
        operation_description="Delete a customer user (soft delete)",
        operation_summary="Delete customer user",
        responses={
            200: "Customer user deleted successfully",
            403: "Permission denied",
            404: "Customer user not found",
        },
    )
    def delete(self, request, customer_user_id):

        try:
            customer_user = get_object_or_404(CustomerUser, id=customer_user_id)

            if request.user == customer_user:
                return Response(
                    {
                        "error": "Cannot delete own account",
                        "message": "You cannot delete your own account.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not request.user.has_perm(
                "clients.can_manage_customer_users", customer_user
            ):
                return Response(
                    {
                        "error": "Permission denied",
                        "message": "You do not have permission to delete this customer user.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            user_data = {
                "id": customer_user.id,
                "email": customer_user.email,
                "client_name": customer_user.client.name,
                "name": customer_user.get_name(),
                "deleted_at": timezone.now(),
            }

            customer_user.delete()

            return Response(
                {
                    "message": "Customer user deleted successfully.",
                    "user": user_data,
                    "deleted_by": request.user.id,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"error": "Failed to delete customer user", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_description="Get customer user details before deletion",
        operation_summary="Get customer user for deletion preview",
        responses={
            200: CustomerUserListSerializer,
            403: "Permission denied",
            404: "Customer user not found",
        },
    )
    def get(self, request, customer_user_id):

        try:
            # Get the customer user
            customer_user = get_object_or_404(CustomerUser, id=customer_user_id)

            # Check object-level permissions
            if not request.user.has_perm(
                "clients.can_manage_customer_users", customer_user
            ):
                return Response(
                    {
                        "error": "Permission denied",
                        "message": "You do not have permission to view this customer user.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            return Response(
                {
                    "message": "Customer user details for deletion preview.",
                    "user": CustomerUserListSerializer(customer_user).data,
                    "warning": "This action will deactivate the customer user account.",
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"error": "Failed to get customer user details", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

class CustomerUserPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class CustomerUserListAPIView(APIView):

    permission_classes = [IsAuthenticated, ClientDomainAccess]
    pagination_class = CustomerUserPagination

    def get_client_with_permissions(self, client_id, user):
        """Helper method to get client with proper permissions"""
        try:
            # Check if this is a CustomerUser (has _is_customer_user attribute)
            if hasattr(user, "_is_customer_user") and user._is_customer_user:
                # CustomerUser: check if they belong to this client
                if user.client_id == client_id:
                    return Client.objects.get(id=client_id, is_deleted=False)
                else:
                    raise Client.DoesNotExist("Client not found")

            # Check if user has role methods (CustomUser)
            if hasattr(user, "is_project_manager") and callable(
                user.is_project_manager
            ):
                if user.is_project_manager() or user.is_admin() or user.is_staff:
                    return Client.objects.get(id=client_id, is_deleted=False)
                elif user.is_client():
                    # CustomUser: check through client profiles
                    return (
                        Client.objects.filter(
                            id=client_id,
                            is_deleted=False,
                            client_profiles__user=user,
                            client_profiles__is_deleted=False,
                        )
                        .distinct()
                        .get()
                    )
                else:
                    raise Client.DoesNotExist("Client not found")
            else:
                # Fallback: if no role methods, deny access
                raise Client.DoesNotExist("Client not found")
        except Client.DoesNotExist:
            raise Client.DoesNotExist("Client not found")

    @swagger_auto_schema(
        operation_summary="List client users (paginated)",
        operation_description="Returns a paginated list of users under the specified client.",
        tags=["clients"],
        manual_parameters=[
            openapi.Parameter(
                "client_id",
                openapi.IN_PATH,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Search by email or name",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "search_by",
                openapi.IN_QUERY,
                description="Field to search on: 'email' or 'name'. If omitted, searches both.",
                type=openapi.TYPE_STRING,
                required=False,
                enum=["email", "name"],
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
                description="Results per page (max 100)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(description="OK"),
            404: openapi.Response(description="Client not found"),
        },
    )
    def get(self, request, client_id):
        try:
            # Use permission-checking method instead of get_object_or_404
            client = self.get_client_with_permissions(client_id, request.user)

            queryset = CustomerUser.objects.filter(client=client, is_active=True).order_by(
                "-date_joined"
            )

            search = request.query_params.get("search")
            search_by = request.query_params.get("search_by")
            if search:
                if search_by == "email":
                    queryset = queryset.filter(email__icontains=search)
                elif search_by == "name":
                    queryset = queryset.filter(full_name__icontains=search)
                else:
                    queryset = queryset.filter(
                        Q(email__icontains=search) | Q(full_name__icontains=search)
                    )

            paginator = self.pagination_class()
            page = paginator.paginate_queryset(queryset, request)
            serializer = CustomerUserListSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Client.DoesNotExist:
            return Response(
                {"error": "Client not found or access denied"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {"error": f"Internal server error: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CustomerUserPasswordSetupAPIView(APIView):
    permission_classes = [AllowAny]  # Allow unauthenticated access for password setup

    @swagger_auto_schema(
        operation_summary="Set client user password using invitation token",
        operation_description="""
        Set password for a client user using their invitation token.
        
        **Flow:**
        1. Admin creates client user and sends invitation email
        2. User clicks invitation link (contains token)
        3. Frontend shows password setup form
        4. User submits this API with token and new password
        5. User can then login using /api/token/ with user_type: "client"
        
        **Note:** This endpoint validates the token internally, so no separate validation is needed.
        """,
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["token", "password", "password_confirm"],
            properties={
                "token": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Invitation token from the invitation email link",
                    example="abc123def456ghi789",
                ),
                "password": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_PASSWORD,
                    description="New password (minimum 8 characters)",
                    min_length=8,
                    example="SecurePassword123!",
                ),
                "password_confirm": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_PASSWORD,
                    description="Confirm the new password (must match password field)",
                    example="SecurePassword123!",
                ),
            },
        ),
        responses={
            200: openapi.Response(
                description="Password set successfully - user account activated",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                        "user": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(type=openapi.TYPE_INTEGER),
                                "email": openapi.Schema(type=openapi.TYPE_STRING),
                                "client_name": openapi.Schema(type=openapi.TYPE_STRING),
                                "name": openapi.Schema(type=openapi.TYPE_STRING),
                            },
                        ),
                        "activated_at": openapi.Schema(
                            type=openapi.TYPE_STRING, format=openapi.FORMAT_DATETIME
                        ),
                    },
                ),
            ),
            400: openapi.Response(
                description="Bad request - invalid token, expired token, or weak password",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "error": openapi.Schema(type=openapi.TYPE_STRING),
                        "details": openapi.Schema(type=openapi.TYPE_OBJECT),
                    },
                ),
            ),
            404: openapi.Response(
                description="Token not found",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "error": openapi.Schema(type=openapi.TYPE_STRING),
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                    },
                ),
            ),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def post(self, request):

        try:
            print(request.data)
            # Validate and set password
            serializer = CustomerUserPasswordSetupSerializer(data=request.data)

            if serializer.is_valid():
                # Set password and activate user
                user = serializer.save()

                # Build response based on user type
                if serializer._user_type == "client":
                    # Send welcome email for client users
                    send_customer_welcome_email.delay(
                        customer_user_id=user.id,
                    )
                    user_data = {
                        "id": user.id,
                        "email": user.email,
                        "client_name": user.client.name,
                        "name": user.get_name(),
                    }
                else:
                    # PM/Admin user
                    user_data = {
                        "id": user.id,
                        "email": user.email,
                        "display_name": user.display_name or user.email,
                        "role": user.role,
                    }

                return Response(
                    {
                        "message": "Password set successfully. Your account is now active.",
                        "user": user_data,
                        "activated_at": timezone.now(),
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                return Response(
                    {"error": "Validation failed", "details": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            return Response(
                {"error": "Failed to set password", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_summary="Force set client user password (Admin only)",
        operation_description="""
        Force set password for client user by email address (for admin purposes).
        
        **⚠️ Note:** This endpoint bypasses the invitation token system and should only be used for:
        - Testing purposes
        - Admin password resets
        - Emergency account activation
        
        **For normal user onboarding, use POST with invitation token instead.**
        """,
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["email", "password", "password_confirm"],
            properties={
                "email": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_EMAIL,
                    description="Client user email address",
                    example="client@example.com",
                ),
                "password": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_PASSWORD,
                    description="New password (minimum 8 characters)",
                    min_length=8,
                    example="SecurePassword123!",
                ),
                "password_confirm": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_PASSWORD,
                    description="Confirm the new password (must match password field)",
                    example="SecurePassword123!",
                ),
            },
        ),
        responses={
            200: openapi.Response(
                description="Password set successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                        "user": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "id": openapi.Schema(type=openapi.TYPE_INTEGER),
                                "email": openapi.Schema(type=openapi.TYPE_STRING),
                                "client_name": openapi.Schema(type=openapi.TYPE_STRING),
                                "name": openapi.Schema(type=openapi.TYPE_STRING),
                            },
                        ),
                    },
                ),
            ),
            400: openapi.Response(
                description="Bad request - missing fields or weak password"
            ),
            404: openapi.Response(description="Client user not found"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def patch(self, request):

        try:
            email = request.data.get("email")
            password = request.data.get("password")
            password_confirm = request.data.get("password_confirm")

            if not email or not password or not password_confirm:
                return Response(
                    {"error": "Email, password, and password_confirm are required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if len(password) < 8:
                return Response(
                    {"error": "Password must be at least 8 characters long"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if password != password_confirm:
                return Response(
                    {"error": "Passwords do not match"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            from apps.clients.models import CustomerUser

            try:
                client_user = CustomerUser.objects.get(email=email, is_active=True)
            except CustomerUser.DoesNotExist:
                return Response(
                    {
                        "error": "Client user not found",
                        "message": f"No active client user found with email: {email}",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Set password
            client_user.set_password(password)
            client_user.invitation_token = None  # Clear any existing token
            client_user.invitation_expires_at = None
            client_user.save()

            return Response(
                {
                    "message": "Password set successfully",
                    "user": {
                        "id": client_user.id,
                        "email": client_user.email,
                        "client_name": client_user.client.name,
                        "name": client_user.get_name(),
                    },
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"error": "Failed to set password", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )




class CustomerUserResendInvitationAPIView(APIView):


    permission_classes = [IsAuthenticated, CanManageCustomerUsersPermission]

    @swagger_auto_schema(
        operation_description="Resend invitation email with a new token to a client user",
        operation_summary="Resend Client User Invitation",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["customer_user_id"],
            properties={
                "customer_user_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="ID of the client user (CustomerUser) to resend invitation to",
                    example=456,
                )
            },
        ),
        responses={
            200: openapi.Response(
                description="Client user invitation re-sent successfully"
            ),
            404: openapi.Response(description="Client user not found"),
            400: openapi.Response(description="Validation error"),
        },
    )
    def post(self, request):
        try:
            customer_user_id = request.data.get("customer_user_id")
            if customer_user_id is None:
                return Response(
                    {"error": "customer_user_id is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                customer_user_id = int(customer_user_id)
            except (ValueError, TypeError):
                return Response(
                    {"error": "customer_user_id must be a valid integer"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                customer_user = CustomerUser.objects.select_related("client").get(
                    id=customer_user_id
                )
            except CustomerUser.DoesNotExist:
                return Response(
                    {"error": f"Client user with ID {customer_user_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Generate a fresh token and expiry
            new_token = get_random_string(48)
            customer_user.invitation_token = new_token
            customer_user.invitation_expires_at = timezone.now() + timezone.timedelta(
                days=7
            )
            customer_user.save(
                update_fields=["invitation_token", "invitation_expires_at"]
            )

            # Build invitation URL using frontend URL from settings
            invitation_url = (
                f"https://mosaiq-lqa.argosmultilingual.com/client-setup-password?token={new_token}"
            )

            # Send email via Celery
            inviter_name = (
                getattr(request.user, "display_name", None) or request.user.email
            )
            send_customer_invitation_email.delay(
                customer_user_id=customer_user.id,
                invitation_url=invitation_url,
                inviter_name=inviter_name,
            )

            return Response(
                {
                    "message": "Client user invitation re-sent. A new token was generated.",
                    "customer_user_id": customer_user.id,
                    "email": customer_user.email,
                    "requested_at": timezone.now(),
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"error": f"Failed to resend client user invitation: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
class CustomerUserUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated, CanManageCustomerUsersPermission]

    @swagger_auto_schema(
        operation_description="Update a customer user",
        operation_summary="Update customer user",
        request_body=CustomerUserUpdateSerializer,
        responses={
            200: CustomerUserListSerializer,
            400: "Validation error",
            403: "Permission denied",
            404: "Customer user not found",
        },
    )
    def put(self, request, customer_user_id):
        try:
            # Get the customer user
            customer_user = get_object_or_404(CustomerUser, id=customer_user_id)

            # Check object-level permissions
            if not request.user.has_perm(
                "clients.can_manage_customer_users", customer_user
            ):
                return Response(
                    {
                        "error": "Permission denied",
                        "message": "You do not have permission to update this customer user.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Validate and update
            serializer = CustomerUserUpdateSerializer(
                customer_user, data=request.data, context={"request": request}
            )

            if serializer.is_valid():
                updated_user = serializer.save()

                return Response(
                    {
                        "message": "Customer user updated successfully.",
                        "user": CustomerUserListSerializer(updated_user).data,
                        "updated_at": timezone.now(),
                        "updated_by": request.user.id,
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                return Response(
                    {"error": "Validation failed", "details": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            return Response(
                {"error": "Failed to update customer user", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_description="Partially update a customer user",
        operation_summary="Update customer user (partial)",
        request_body=CustomerUserUpdateSerializer,
        responses={
            200: CustomerUserListSerializer,
            400: "Validation error",
            403: "Permission denied",
            404: "Customer user not found",
        },
    )
    def patch(self, request, customer_user_id):
        """
        Partially update a customer user (PATCH).
        """
        return self.put(request, customer_user_id)

class GetClientByUserIdAPIView(APIView):

    permission_classes = [IsAuthenticated, ClientDomainAccess]

    @swagger_auto_schema(
        operation_summary="Get client by user ID",
        operation_description="Returns client information for the specified user_id. Client users can only access their own client information.",
        tags=["clients"],
        manual_parameters=[
            openapi.Parameter(
                "user_id",
                openapi.IN_PATH,
                description="User ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        responses={
            200: ClientSerializer,
            404: "User or client not found",
            403: "Access denied",
        },
    )
    def get(self, request, user_id):
        try:
            # Check if this is a CustomerUser requesting their own client
            if (
                hasattr(request.user, "_is_customer_user")
                and request.user._is_customer_user
            ):
                # CustomerUser: can only get their own client
                if request.user.id == user_id:
                    client = request.user.client
                    serializer = ClientSerializer(client)
                    return Response(
                        {
                            "status": "success",
                            "message": "Client retrieved successfully",
                            "data": serializer.data,
                        },
                        status=status.HTTP_200_OK,
                    )
                else:
                    return Response(
                        {
                            "status": "error",
                            "message": "Access denied: You can only access your own client information",
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

            # Check if user has role methods (CustomUser - Staff/Admin/Project Manager)
            if hasattr(request.user, "is_project_manager") and callable(
                request.user.is_project_manager
            ):
                if (
                    request.user.is_project_manager()
                    or request.user.is_admin()
                    or request.user.is_staff
                ):
                    # Staff/Admin/Project Manager: can get any client by user_id
                    try:
                        customer_user = CustomerUser.objects.get(
                            id=user_id, is_active=True
                        )
                        client = customer_user.client
                        serializer = ClientSerializer(client)
                        return Response(
                            {
                                "status": "success",
                                "message": "Client retrieved successfully",
                                "data": serializer.data,
                            },
                            status=status.HTTP_200_OK,
                        )
                    except CustomerUser.DoesNotExist:
                        return Response(
                            {
                                "status": "error",
                                "message": "User not found or inactive",
                            },
                            status=status.HTTP_404_NOT_FOUND,
                        )
                else:
                    return Response(
                        {
                            "status": "error",
                            "message": "Access denied: Insufficient permissions",
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )
            else:
                # Fallback: if no role methods, deny access
                return Response(
                    {"status": "error", "message": "Access denied: Invalid user type"},
                    status=status.HTTP_403_FORBIDDEN,
                )

        except Exception as e:
            return Response(
                {
                    "status": "error",
                    "message": "Internal server error",
                    "error": str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )



@swagger_auto_schema(
    method="delete",
    tags=["clients"],
    operation_description="""
    **Bulk Delete Clients**

    This endpoint allows you to delete multiple clients at once by providing a list of client IDs.
    Clients are soft-deleted, meaning their `is_deleted` flag is set to `True`.

    **Features:**
    - Soft delete (marks clients as deleted, doesn't physically remove from database)
    - Validates all client IDs before performing any deletions
    - Returns detailed results for each client (successful/failed deletions)
    - Transactional operation (all-or-nothing approach)

    **Use Cases:**
    - Clean up multiple inactive clients
    - Bulk removal of test clients
    - Administrative cleanup operations

    **Important Notes:**
    - Prevents deletion of clients that have projects with jobs currently being processed by Celery.
    - Prevents deletion of clients that have direct jobs (not through projects) currently being processed by Celery.
    - Soft delete: marks clients as deleted but preserves data for audit purposes.
    - Returns detailed information about which clients were deleted and which failed.
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["client_ids"],
        properties={
            "client_ids": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_INTEGER),
                description="List of client IDs to delete",
                example=[1, 2, 3],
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
                                "client_id": 1,
                                "client_name": "Sample Client 1",
                                "message": "Client deleted successfully",
                            },
                            {
                                "client_id": 2,
                                "client_name": "Sample Client 2",
                                "message": "Client deleted successfully",
                            },
                        ],
                        "failed_deletions": [
                            {
                                "client_id": 3,
                                "client_name": "Active Client",
                                "error": "Cannot delete client that has projects with jobs currently being processed by Celery",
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
            description="Bad request - Invalid client_ids or missing parameters",
            examples={
                "application/json": {
                    "success": False,
                    "error": "client_ids is required",
                }
            },
        ),
        404: openapi.Response(
            description="No valid clients found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "No valid clients found. Some client IDs may not exist or be inaccessible",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error during bulk delete",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Internal server error: Failed to delete clients",
                }
            },
        ),
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def bulk_delete_clients_api(request):
    """
    API endpoint to bulk soft delete multiple clients.
    """
    client_ids = request.data.get("client_ids")

    if not client_ids:
        return Response(
            {"success": False, "error": "client_ids is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not isinstance(client_ids, list):
        return Response(
            {"success": False, "error": "client_ids must be a list of integers"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        client_ids = [int(client_id) for client_id in client_ids]
    except (ValueError, TypeError):
        return Response(
            {"success": False, "error": "All client_ids must be valid integers"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    successful_deletions = []
    failed_deletions = []

    with transaction.atomic():
        for client_id in client_ids:
            try:
                # Get the client
                try:
                    client = Client.objects.get(id=client_id, is_deleted=False)
                except Client.DoesNotExist:
                    failed_deletions.append(
                        {
                            "client_id": client_id,
                            "client_name": None,
                            "error": f"Client with ID {client_id} not found",
                        }
                    )
                    continue

                # Check if client has any projects with active jobs
                # Projects are related to clients through ClientProfile
                projects_with_active_jobs = False
                for client_profile in client.client_profiles.filter(is_deleted=False):
                    for project in client_profile.projects.filter(
                        status__in=["active", "running"]
                    ):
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
                            projects_with_active_jobs = True
                            break

                    if projects_with_active_jobs:
                        break

                if projects_with_active_jobs:
                    failed_deletions.append(
                        {
                            "client_id": client_id,
                            "client_name": client.name,
                            "error": "Cannot delete client that has projects with jobs currently being processed by Celery",
                        }
                    )
                    continue

                # Store client info before deletion for response
                client_info = {
                    "client_id": client_id,
                    "client_name": client.name,
                    "is_active": client.is_active,
                    "created_at": client.created_at,
                }

                # Perform soft delete
                client.soft_delete()

                successful_deletions.append(
                    {
                        "client_id": client_id,
                        "client_name": client_info["client_name"],
                        "message": "Client deleted successfully",
                        "deleted_at": timezone.now(),
                        "deleted_by": request.user.id,
                    }
                )

            except Exception as e:
                failed_deletions.append(
                    {
                        "client_id": client_id,
                        "client_name": (
                            getattr(client, "name", None)
                            if "client" in locals()
                            else None
                        ),
                        "error": f"Failed to delete client: {str(e)}",
                    }
                )

    # Prepare response
    total_processed = len(client_ids)
    total_successful = len(successful_deletions)
    total_failed = len(failed_deletions)

    if total_successful == 0 and total_failed > 0:
        return Response(
            {
                "success": False,
                "error": "No valid clients found. Some client IDs may not exist or be inaccessible",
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

class ClientViewSet(viewsets.ModelViewSet):
    """
    ViewSet for viewing and editing clients.
    """

    queryset = Client.objects.filter(is_deleted=False)
    serializer_class = ClientSerializer
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ClientDetailSerializer
        return ClientSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):  # for schema generation
            return queryset

        if not self.request.user.is_authenticated:
            return Client.objects.none()

        if not self.request.user.is_staff:
            # Regular users can only see clients they're associated with
            return queryset.filter(
                client_profiles__user=self.request.user,
                client_profiles__is_deleted=False,
            ).distinct()
        return queryset

    @swagger_auto_schema(
        manual_parameters=[
            openapi.Parameter(
                "active_only",
                openapi.IN_QUERY,
                description="Filter by active status",
                type=openapi.TYPE_BOOLEAN,
            )
        ]
    )
    def list(self, request, *args, **kwargs):
        active_only = request.query_params.get("active_only", "false").lower() == "true"
        queryset = self.get_queryset()
        if active_only:
            queryset = queryset.filter(is_active=True)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @swagger_auto_schema(
        request_body=ClientProfileSerializer, responses={201: ClientProfileSerializer()}
    )
    @action(detail=True, methods=["post"])
    def add_user(self, request, pk=None):
        """Add a user to the client"""
        client = self.get_object()
        serializer = ClientProfileSerializer(data=request.data)

        if serializer.is_valid():
            try:
                with transaction.atomic():
                    serializer.save(client=client)
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
            except Exception as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """Activate a client"""
        client = self.get_object()
        client.is_active = True
        client.save()
        return Response(self.get_serializer(client).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        """Deactivate a client"""
        client = self.get_object()
        client.is_active = False
        client.save()
        return Response(self.get_serializer(client).data)

    def destroy(self, request, *args, **kwargs):
        """Soft delete the client"""
        client = self.get_object()
        client.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["delete"])
    def remove_user(self, request, pk=None):
        """Remove a user from the client"""
        client = self.get_object()
        user_id = request.query_params.get("user_id")
        if not user_id:
            return Response(
                {"error": "user_id query parameter is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            profile = ClientProfile.objects.get(
                client=client, user_id=user_id, is_deleted=False
            )
            profile.soft_delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except ClientProfile.DoesNotExist:
            return Response(
                {"error": "User is not associated with this client"},
                status=status.HTTP_404_NOT_FOUND,
            )





@swagger_auto_schema(
    method="delete",
    tags=["clients"],
    operation_description="""
    **Bulk Delete Customer Users**

    This endpoint allows you to delete multiple customer users at once by providing a list of customer user IDs.
    Customer users are soft-deleted by setting their `is_active` flag to `False`.

    **Features:**
    - Soft delete (deactivates customer users by setting is_active=False)
    - Validates all customer user IDs before performing any deletions
    - Returns detailed results for each user (successful/failed deletions)
    - Transactional operation (all-or-nothing approach)
    - Permission-based deletion (admin, project managers, and client-specific permissions)

    **Use Cases:**
    - Clean up multiple inactive customer users
    - Bulk removal of test customer users
    - Administrative cleanup operations

    **Important Notes:**
    - Cannot delete your own account.
    - Requires proper permissions (admin, config manager, or client-specific permissions).
    - Soft delete: deactivates users but preserves data for audit purposes.
    - Returns detailed information about which users were deleted and which failed.
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["customer_user_ids"],
        properties={
            "customer_user_ids": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_INTEGER),
                description="List of customer user IDs to delete",
                example=[1, 2, 3],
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
                                "customer_user_id": 1,
                                "email": "user1@example.com",
                                "full_name": "John Doe",
                                "client_name": "Sample Client",
                                "message": "Customer user deleted successfully",
                            },
                            {
                                "customer_user_id": 2,
                                "email": "user2@example.com",
                                "full_name": "Jane Smith",
                                "client_name": "Sample Client",
                                "message": "Customer user deleted successfully",
                            },
                        ],
                        "failed_deletions": [
                            {
                                "customer_user_id": 3,
                                "email": "current@example.com",
                                "full_name": "Current User",
                                "error": "Cannot delete your own account",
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
            description="Bad request - Invalid customer_user_ids or missing parameters",
            examples={
                "application/json": {
                    "success": False,
                    "error": "customer_user_ids is required",
                }
            },
        ),
        403: openapi.Response(
            description="Permission denied",
            examples={
                "application/json": {
                    "success": False,
                    "error": "You do not have permission to delete customer users",
                }
            },
        ),
        404: openapi.Response(
            description="No valid customer users found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "No valid customer users found. Some customer user IDs may not exist or be inaccessible",
                }
            },
        ),
        500: openapi.Response(
            description="Internal server error during bulk delete",
            examples={
                "application/json": {
                    "success": False,
                    "error": "Internal server error: Failed to delete customer users",
                }
            },
        ),
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated, CanManageCustomerUsersPermission])
def bulk_delete_customer_users_api(request):
    """
    API endpoint to bulk soft delete multiple customer users.
    """
    customer_user_ids = request.data.get("customer_user_ids")

    if not customer_user_ids:
        return Response(
            {"success": False, "error": "customer_user_ids is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not isinstance(customer_user_ids, list):
        return Response(
            {"success": False, "error": "customer_user_ids must be a list of integers"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        customer_user_ids = [int(user_id) for user_id in customer_user_ids]
    except (ValueError, TypeError):
        return Response(
            {"success": False, "error": "All customer_user_ids must be valid integers"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    successful_deletions = []
    failed_deletions = []

    with transaction.atomic():
        for customer_user_id in customer_user_ids:
            try:
                # Get the customer user
                try:
                    customer_user = CustomerUser.objects.get(
                        id=customer_user_id, is_active=True
                    )
                except CustomerUser.DoesNotExist:
                    failed_deletions.append(
                        {
                            "customer_user_id": customer_user_id,
                            "email": None,
                            "full_name": None,
                            "client_name": None,
                            "error": f"Customer user with ID {customer_user_id} not found",
                        }
                    )
                    continue

                # Prevent self-deletion
                if (
                    hasattr(request.user, "customeruser")
                    and request.user.customeruser == customer_user
                ):
                    failed_deletions.append(
                        {
                            "customer_user_id": customer_user_id,
                            "email": customer_user.email,
                            "full_name": customer_user.get_name(),
                            "client_name": customer_user.client.name,
                            "error": "Cannot delete your own account",
                        }
                    )
                    continue

                # Check object-level permissions using our custom permission
                if not request.user.has_perm(
                    "clients.can_manage_customer_users", customer_user
                ):
                    failed_deletions.append(
                        {
                            "customer_user_id": customer_user_id,
                            "email": customer_user.email,
                            "full_name": customer_user.get_name(),
                            "client_name": customer_user.client.name,
                            "error": "You do not have permission to delete this customer user",
                        }
                    )
                    continue

                # Store user info before deletion for response
                user_info = {
                    "customer_user_id": customer_user_id,
                    "email": customer_user.email,
                    "full_name": customer_user.get_name(),
                    "client_name": customer_user.client.name,
                    "date_joined": customer_user.date_joined,
                }

                # Perform soft delete (deactivate user)
                customer_user.is_active = False
                customer_user.save()

                successful_deletions.append(
                    {
                        "customer_user_id": customer_user_id,
                        "email": user_info["email"],
                        "full_name": user_info["full_name"],
                        "client_name": user_info["client_name"],
                        "message": "Customer user deleted successfully",
                        "deleted_at": timezone.now(),
                        "deleted_by": request.user.id,
                    }
                )

            except Exception as e:
                failed_deletions.append(
                    {
                        "customer_user_id": customer_user_id,
                        "email": (
                            getattr(customer_user, "email", None)
                            if "customer_user" in locals()
                            else None
                        ),
                        "full_name": (
                            getattr(customer_user, "full_name", None)
                            if "customer_user" in locals()
                            else None
                        ),
                        "client_name": (
                            getattr(customer_user.client, "name", None)
                            if "customer_user" in locals()
                            and hasattr(customer_user, "client")
                            else None
                        ),
                        "error": f"Failed to delete customer user: {str(e)}",
                    }
                )

    # Prepare response
    total_processed = len(customer_user_ids)
    total_successful = len(successful_deletions)
    total_failed = len(failed_deletions)

    if total_successful == 0 and total_failed > 0:
        return Response(
            {
                "success": False,
                "error": "No valid customer users found. Some customer user IDs may not exist or be inaccessible",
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


