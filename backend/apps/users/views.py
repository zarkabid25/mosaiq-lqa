"""
Consolidated Views for Users App
"""

# === From MeAPIView.py ===

# master_app/views/user.py

import logging
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from apps.users.serializers import MeSerializer
from apps.common.utils.response import ResponseBuilder
from apps.common.exceptions.custom import ValidationException

logger = logging.getLogger("apps.users.views")


class MeAPIView(APIView):
    """
    User profile view with standardized responses
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Get current user profile"""
        try:
            logger.info(f"User {request.user.email} requested profile information")

            serializer = MeSerializer(request.user)

            response = ResponseBuilder.success(
                data=serializer.data,
                message="Profile retrieved successfully",
                meta={
                    "user_id": request.user.id,
                    "is_staff": getattr(request.user, "is_staff", False),
                },
            )

            logger.info(
                f"Profile data retrieved successfully for user {request.user.email}"
            )
            return response.to_response()

        except Exception as e:
            logger.error(
                f"Error retrieving profile for user {request.user.email}: {str(e)}"
            )
            return ResponseBuilder.error(
                message="Failed to retrieve profile", error_details={"error": str(e)}
            ).to_response()

    def patch(self, request):
        """Update current user profile"""
        try:
            logger.info(f"User {request.user.email} updating profile")

            serializer = MeSerializer(request.user, data=request.data, partial=True)

            if not serializer.is_valid():
                return ResponseBuilder.validation_error(
                    message="Profile update failed", error_details=serializer.errors
                ).to_response()

            updated_user = serializer.save()

            response = ResponseBuilder.success(
                data=MeSerializer(updated_user).data,
                message="Profile updated successfully",
                meta={
                    "updated_fields": list(request.data.keys()),
                    "user_id": updated_user.id,
                },
            )

            logger.info(f"Profile updated successfully for user {request.user.email}")
            return response.to_response()

        except ValidationException as e:
            logger.warning(
                f"Validation error updating profile for user {request.user.email}: {str(e)}"
            )
            return ResponseBuilder.validation_error(
                message="Profile validation failed",
                error_details={"validation_error": str(e)},
            ).to_response()

        except Exception as e:
            logger.error(
                f"Error updating profile for user {request.user.email}: {str(e)}"
            )
            return ResponseBuilder.error(
                message="Failed to update profile", error_details={"error": str(e)}
            ).to_response()

    def delete(self, request):
        """Deactivate current user account"""
        try:
            logger.info(f"User {request.user.email} deactivating account")

            user = request.user
            user.is_active = False
            user.save()

            # If using session auth, logout
            if hasattr(request, "session"):
                from django.contrib.auth import logout

                logout(request)

            response = ResponseBuilder.success(
                message="Account deactivated successfully",
                meta={
                    "user_id": user.id,
                    "deactivated_at": user.updated_at.isoformat(),
                },
            )

            logger.info(
                f"Account deactivated successfully for user {request.user.email}"
            )
            return response.to_response()

        except Exception as e:
            logger.error(
                f"Error deactivating account for user {request.user.email}: {str(e)}"
            )
            return ResponseBuilder.error(
                message="Failed to deactivate account", error_details={"error": str(e)}
            ).to_response()


# === From PasswordSetupAPIView.py ===

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from drf_yasg.utils import swagger_auto_schema
from django.db import transaction
from rest_framework.permissions import AllowAny

from apps.users.serializers import PasswordSetupSerializer
from apps.users.serializers import UserListSerializer


class PasswordSetupAPIView(APIView):
    """
    API for users to set their password after receiving an invitation.
    No authentication required as this is for new users.
    """

    permission_classes = [AllowAny]

    @swagger_auto_schema(
        operation_description="Set password for invited user",
        operation_summary="Complete user registration with password",
        request_body=PasswordSetupSerializer,
        responses={
            200: UserListSerializer,
            400: "Validation error",
            404: "Invalid or expired token",
        },
    )
    def post(self, request):
        """
        Set password for a user who received an invitation.

        This endpoint is used when a user clicks the invitation link
        and needs to set their password to complete registration.
        """
        try:
            with transaction.atomic():
                serializer = PasswordSetupSerializer(data=request.data)

                if serializer.is_valid():
                    # Set password and activate user
                    user = serializer.save()

                    return Response(
                        {
                            "message": "Password set successfully. You can now log in.",
                            "user": UserListSerializer(user).data,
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


# === From PasswordUpdateAPIView.py ===

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from rest_framework_simplejwt.tokens import AccessToken

from apps.users.serializers import PasswordUpdateSerializer


class PasswordUpdateAPIView(APIView):
    """
    API for authenticated users to update their password.
    Works for both regular users and client users.
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Update user password",
        operation_description="""
        Update password for the currently authenticated user.
        
        **Works for both:**
        - Regular users (admin, staff, etc.)
        - Client users (customer users)
        
        **Requirements:**
        - User must be authenticated
        - Current password must be provided for verification
        - New password must meet Django's password validation rules
        - New password must be different from current password
        """,
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["current_password", "new_password", "confirm_password"],
            properties={
                "current_password": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_PASSWORD,
                    description="Current password for verification",
                    example="CurrentPassword123!",
                ),
                "new_password": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_PASSWORD,
                    description="New password (must meet Django validation rules)",
                    example="NewSecurePassword456!",
                ),
                "confirm_password": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    format=openapi.FORMAT_PASSWORD,
                    description="Confirm the new password (must match new_password)",
                    example="NewSecurePassword456!",
                ),
            },
        ),
        responses={
            200: openapi.Response(
                description="Password updated successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                        "user_info": openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                "email": openapi.Schema(type=openapi.TYPE_STRING),
                                "user_type": openapi.Schema(type=openapi.TYPE_STRING),
                                "display_name": openapi.Schema(
                                    type=openapi.TYPE_STRING
                                ),
                            },
                        ),
                    },
                ),
            ),
            400: openapi.Response(
                description="Bad request - validation error",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "error": openapi.Schema(type=openapi.TYPE_STRING),
                        "details": openapi.Schema(type=openapi.TYPE_OBJECT),
                    },
                ),
            ),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def put(self, request):
        """
        Update password for the currently authenticated user.

        This endpoint works for both regular users and client users.
        The user type is determined from the JWT token.

        Parameters:
        - current_password: Current password for verification
        - new_password: New password (must meet validation rules)
        - confirm_password: Confirm new password (must match new_password)
        """
        try:
            serializer = PasswordUpdateSerializer(
                data=request.data, context={"request": request}
            )

            if serializer.is_valid():
                # Update password
                user = serializer.save()

                # Get user info from JWT token for response
                auth_header = request.META.get("HTTP_AUTHORIZATION", "")
                token = auth_header.split(" ")[1]
                access_token = AccessToken(token)
                user_type = access_token.get("user_type", "regular")

                # Prepare response data
                if user_type == "client":
                    # Client user
                    response_data = {
                        "message": "Password updated successfully",
                        "user_info": {
                            "email": user.email,
                            "user_type": "client",
                            "display_name": user.get_name(),
                            "client_name": user.client.name,
                        },
                    }
                else:
                    # Regular user
                    response_data = {
                        "message": "Password updated successfully",
                        "user_info": {
                            "email": user.email,
                            "user_type": "regular",
                            "display_name": user.display_name,
                            "role": user.role,
                        },
                    }

                return Response(response_data, status=status.HTTP_200_OK)
            else:
                return Response(
                    {"error": "Validation failed", "details": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            return Response(
                {"error": "Failed to update password", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# === From ResendInvitationAPIView.py ===

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.users.permissions import CanAddUsersPermission
from apps.users.tasks import send_user_invitation_email
from apps.users.models import STATUS_CHOICES


User = get_user_model()


class ResendInvitationAPIView(APIView):
    """
    Resend invitation email to a user with a freshly generated token.
    Admins can use this to re-send the login/setup link.
    """

    permission_classes = [IsAuthenticated, CanAddUsersPermission]

    @swagger_auto_schema(
        operation_description="Resend invitation email with a new token to a user",
        operation_summary="Resend Token Email for Admin",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["user_id"],
            properties={
                "user_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description="ID of the user to resend invitation to",
                    example=123,
                )
            },
        ),
        responses={
            200: openapi.Response(description="Invitation email re-sent successfully"),
            404: openapi.Response(description="User not found"),
            400: openapi.Response(description="Validation error"),
        },
    )
    def post(self, request):
        try:
            user_id = request.data.get("user_id")
            if user_id is None:
                return Response(
                    {"error": "user_id is required"}, status=status.HTTP_400_BAD_REQUEST
                )

            try:
                user_id = int(user_id)
            except (ValueError, TypeError):
                return Response(
                    {"error": "user_id must be a valid integer"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                return Response(
                    {"error": f"User with ID {user_id} not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if user.status == STATUS_CHOICES.ACTIVE:
                return ResponseBuilder.validation_error(
                    message="User is already active",
                    error_details={"user_id": user.id, "status": user.status},
                ).to_response()

            # Build email task params
            user_email = getattr(user, "email", None)
            user_name = (
                getattr(user, "display_name", None)
                or getattr(user, "first_name", "")
                or user_email
            )
            inviter_name = (
                getattr(request.user, "display_name", None) or request.user.email
            )
            inviter_id = getattr(request.user, "id", None)
            role = getattr(user, "role", "user")

            if not user_email:
                return Response(
                    {"error": "User does not have an email address"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Enqueue email with a freshly generated token (task handles token generation)
            send_user_invitation_email.delay(
                user_id=user.id,
                user_email=user_email,
                user_name=user_name,
                inviter_name=inviter_name,
                inviter_id=inviter_id,
                role=role,
            )

            return Response(
                {
                    "message": "Invitation email re-sent. A new token was generated.",
                    "user_id": user.id,
                    "email": user_email,
                    "requested_by": inviter_id,
                    "requested_at": timezone.now(),
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"error": f"Failed to resend invitation: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# === From UserBulkActionsAPIView.py ===

import logging
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.contrib.auth import get_user_model
from django.db import transaction
from apps.users.permissions import CanUpdateUsersPermission, CanDeleteUsersPermission
from apps.common.utils.response import ResponseBuilder
from apps.common.decorators.response import (
    handle_exceptions,
    log_api_call,
    validate_request_data,
)

User = get_user_model()
logger = logging.getLogger("apps.users.views")


class UserBulkActionsAPIView(APIView):
    """
    API endpoint for bulk user actions
    """

    permission_classes = [
        IsAuthenticated,
        CanUpdateUsersPermission,
        CanDeleteUsersPermission,
    ]

    @handle_exceptions("Bulk action failed")
    @log_api_call()
    @validate_request_data(required_fields=["action", "user_ids"])
    def post(self, request):
        """
        Perform bulk actions on users

        Supported actions:
        - activate: Activate selected users
        - deactivate: Deactivate selected users
        - delete: Delete selected users
        - change_role: Change role of selected users
        """

        action = request.data.get("action")
        user_ids = request.data.get("user_ids", [])

        if not isinstance(user_ids, list) or not user_ids:
            return ResponseBuilder.validation_error(
                message="user_ids must be a non-empty list"
            ).to_response()

        try:
            with transaction.atomic():
                # Get users to be affected
                users = User.objects.filter(id__in=user_ids)

                if not users.exists():
                    return ResponseBuilder.not_found(
                        message="No users found with provided IDs"
                    ).to_response()

                # Prevent admin from affecting themselves
                if request.user.id in user_ids:
                    return ResponseBuilder.validation_error(
                        message="Cannot perform bulk action on yourself"
                    ).to_response()

                # Perform the action
                result = self.perform_bulk_action(action, users, request.data)

                if result["success"]:
                    return ResponseBuilder.success(
                        data=result["data"], message=result["message"]
                    ).to_response()
                else:
                    return ResponseBuilder.error(
                        message=result["message"],
                        error_details=result.get("details", {}),
                    ).to_response()

        except Exception as e:
            logger.error(f"Bulk action failed for user {request.user.email}: {str(e)}")
            raise

    def perform_bulk_action(self, action, users, data):
        """Perform the specified bulk action"""

        if action == "activate":
            updated_count = users.update(is_active=True)
            return {
                "success": True,
                "message": f"Successfully activated {updated_count} users",
                "data": {"updated_count": updated_count},
            }

        elif action == "deactivate":
            updated_count = users.update(is_active=False)
            return {
                "success": True,
                "message": f"Successfully deactivated {updated_count} users",
                "data": {"updated_count": updated_count},
            }

        elif action == "delete":
            user_count = users.count()
            users.delete()
            return {
                "success": True,
                "message": f"Successfully deleted {user_count} users",
                "data": {"deleted_count": user_count},
            }

        elif action == "change_role":
            new_role = data.get("new_role")
            if not new_role:
                return {
                    "success": False,
                    "message": "new_role is required for change_role action",
                }

            updated_count = users.update(role=new_role)
            return {
                "success": True,
                "message": f"Successfully changed role for {updated_count} users",
                "data": {"updated_count": updated_count, "new_role": new_role},
            }

        else:
            return {
                "success": False,
                "message": f"Unknown action: {action}",
                "details": {
                    "supported_actions": [
                        "activate",
                        "deactivate",
                        "delete",
                        "change_role",
                    ]
                },
            }


# === From UserDeleteAPIView.py ===

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.users.serializers import UserListSerializer
from apps.users.permissions import CanDeleteUsersPermission
from apps.users.models import CustomUser


class UserDeleteAPIView(APIView):
    permission_classes = [IsAuthenticated, CanDeleteUsersPermission]

    @swagger_auto_schema(
        operation_description="Delete a user from the system",
        operation_summary="Delete user",
        responses={
            200: "User deleted successfully",
            403: "Permission denied",
            404: "User not found",
        },
    )
    def delete(self, request, user_id):
        """
        Delete a user from the system.

        Permissions:
        - Only Admin and Project Managers can delete users
        - Users cannot delete themselves
        - Hard delete: permanently removes the user from database
        """
        try:
            # Get the user to delete
            try:
                user = CustomUser.objects.get(id=user_id)
            except CustomUser.DoesNotExist:
                return Response(
                    {
                        "error": "User not found",
                        "message": f"User with ID {user_id} does not exist.",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check if user is trying to delete themselves
            if request.user == user:
                return Response(
                    {
                        "error": "Cannot delete own account",
                        "message": "You cannot delete your own account.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Check object-level permissions using our custom permission
            from apps.users.permissions import CanDeleteUsersPermission

            delete_permission = CanDeleteUsersPermission()
            if not delete_permission.has_object_permission(request, self, user):
                return Response(
                    {
                        "error": "Permission denied",
                        "message": "You do not have permission to delete this user.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Store user info before deletion for response
            user_info = {
                "id": user.id,
                "email": user.email,
                "display_name": user.display_name,
                "role": user.get_role_display(),
                "status": user.get_status_display(),
                "date_joined": user.date_joined,
            }

            # Hard delete: actually remove the user from database
            user.delete()

            return Response(
                {
                    "message": "User deleted successfully.",
                    "deleted_user": user_info,
                    "deleted_at": timezone.now(),
                    "deleted_by": request.user.id,
                    "note": "User has been permanently removed from the database.",
                },
                status=status.HTTP_200_OK,
            )

        except CustomUser.DoesNotExist:
            return Response(
                {
                    "error": "User not found",
                    "message": f"User with ID {user_id} does not exist.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {"error": "Failed to delete user", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_description="Get user information before deletion",
        operation_summary="Get user details",
        responses={
            200: UserListSerializer,
            403: "Permission denied",
            404: "User not found",
        },
    )
    def get(self, request, user_id):
        """
        Get user information before deletion.

        This endpoint allows users to view the user details before deleting them.
        """
        try:
            # Get the user
            try:
                user = CustomUser.objects.get(id=user_id)
            except CustomUser.DoesNotExist:
                return Response(
                    {
                        "error": "User not found",
                        "message": f"User with ID {user_id} does not exist.",
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Check object-level permissions using our custom permission
            delete_permission = CanDeleteUsersPermission()
            if not delete_permission.has_object_permission(request, self, user):
                return Response(
                    {
                        "error": "Permission denied",
                        "message": "You do not have permission to view this user for deletion.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            return Response(
                {
                    "message": "User details retrieved for deletion confirmation.",
                    "user": UserListSerializer(user).data,
                    "warning": "This action will permanently delete the user account.",
                },
                status=status.HTTP_200_OK,
            )

        except CustomUser.DoesNotExist:
            return Response(
                {
                    "error": "User not found",
                    "message": f"User with ID {user_id} does not exist.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {"error": "Failed to retrieve user", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# === From UserInvitationAPIView.py ===

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from django.db import transaction
from django.utils import timezone

from apps.users.serializers import UserInvitationSerializer
from apps.users.serializers import UserListSerializer
from apps.users.permissions import CanAddUsersPermission, CanAddSpecificRolePermission
from apps.users.models import CustomUser


class UserInvitationAPIView(APIView):
    permission_classes = [
        IsAuthenticated,
        CanAddUsersPermission,
        CanAddSpecificRolePermission,
    ]

    @swagger_auto_schema(
        operation_description="Invite a new user to the system",
        operation_summary="Add new user with invitation",
        request_body=UserInvitationSerializer,
        responses={
            201: UserListSerializer,
            400: "Validation error",
            403: "Permission denied",
            409: "User already exists",
        },
    )
    def post(self, request):
        """
        Invite a new user to the system.

        Only Admin and Project Managers can add users.
        - Admin and Project Managers can add users with any role
        """
        try:
            # Validate first without transaction
            serializer = UserInvitationSerializer(
                data=request.data, context={"request": request}
            )

            if not serializer.is_valid():
                return Response(
                    {"error": "Validation failed", "details": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Create user in transaction (only database operations)
            with transaction.atomic():
                user = serializer.save()

            return Response(
                {
                    "message": "User invited successfully. Invitation email has been sent.",
                    "user": UserListSerializer(user).data,
                    "invited_at": timezone.now(),
                    "invited_by": request.user.id,
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception as e:
            return Response(
                {"error": "Failed to invite user", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# === From UserListAPIView.py ===

import logging

from django.contrib.auth import get_user_model
from django.db.models import Count
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.decorators.response import handle_exceptions, log_api_call
from apps.common.pagination.standard import StandardPagination
from apps.common.utils.response import ResponseBuilder
from apps.projects.models import Project
from apps.users.permissions import CanViewUsersPermission
from apps.users.serializers import UserListSerializer
from apps.users.services.user_query_service import UserQueryService

User = get_user_model()
logger = logging.getLogger("apps.users.views")


class UserListAPIView(APIView):
    """
    API endpoint to list users with pagination and filtering
    """

    permission_classes = [IsAuthenticated, CanViewUsersPermission]
    pagination_class = StandardPagination

    @swagger_auto_schema(
        operation_summary="Get Users List with Fuzzy Search",
        operation_description="""
        **Get Users List with Advanced Fuzzy Search**
        
        Retrieve a paginated list of users with comprehensive fuzzy search functionality.
        
        **Search Features:**
        - **Multi-word fuzzy search**: Search for "john smith" to find users with both "john" and "smith"
        - **Case-insensitive matching**: "JOHN" matches "john"
        - **Partial matching**: "joh" matches "john"
        - **Multiple field search**: Searches across email, first_name, last_name, display_name, and role
        - **Full name search**: Searches in concatenated first_name + last_name
        
        **Query Parameters:**
        - search: Fuzzy search term (searches across email, name, display_name, role)
        - page: Page number for pagination (default: 1)
        - page_size: Number of results per page (default: 20, max: 100)
        - role: Filter by user role (admin, project_manager, vendor, etc.)
        - status: Filter by user status (active, inactive, staff, admin)
        - has_projects: Filter users with/without projects (true/false)
        - ordering: Sort by field (email, first_name, last_name, date_joined, role, project_count)
        - date_from: Filter users joined after this date (YYYY-MM-DD)
        - date_to: Filter users joined before this date (YYYY-MM-DD)
        
        **Response includes:**
        - Paginated user results with fuzzy search metadata
        - Search query and result count (when searching)
        - Applied filters summary
        - User statistics (total, active, staff counts)
        """,
        manual_parameters=[
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Fuzzy search term - searches across email, name, display_name, and role",
                type=openapi.TYPE_STRING,
                required=False,
                example="john smith",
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
            openapi.Parameter(
                "role",
                openapi.IN_QUERY,
                description="Filter by user role",
                type=openapi.TYPE_STRING,
                required=False,
                example="project_manager",
            ),
            openapi.Parameter(
                "status",
                openapi.IN_QUERY,
                description="Filter by user status",
                type=openapi.TYPE_STRING,
                required=False,
                example="active",
            ),
            openapi.Parameter(
                "has_projects",
                openapi.IN_QUERY,
                description="Filter users with/without projects",
                type=openapi.TYPE_BOOLEAN,
                required=False,
                example=True,
            ),
            openapi.Parameter(
                "ordering",
                openapi.IN_QUERY,
                description="Sort by field (prefix with - for descending)",
                type=openapi.TYPE_STRING,
                required=False,
                example="-date_joined",
            ),
        ],
        responses={
            200: openapi.Response(
                description="Users retrieved successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "data": [
                            {
                                "id": 1,
                                "email": "john.smith@example.com",
                                "display_name": "John Smith",
                                "first_name": "John",
                                "last_name": "Smith",
                                "full_name": "John Smith",
                                "role": "project_manager",
                                "project_counter": 5,
                                "status": "active",
                                "profile": {},
                            }
                        ],
                        "message": "Users retrieved successfully",
                        "meta": {
                            "filters_applied": {
                                "search": "john smith",
                                "role": "project_manager",
                            },
                            "search_query": "john smith",
                            "total_users": 25,
                            "active_users": 20,
                            "staff_users": 3,
                        },
                        "pagination": {
                            "current_page": 1,
                            "page_size": 20,
                            "total_pages": 2,
                            "total_items": 25,
                            "has_next": True,
                            "has_previous": False,
                            "next_page": 2,
                            "previous_page": None,
                        },
                    }
                },
            ),
            400: openapi.Response(description="Bad request - Invalid parameters"),
            403: openapi.Response(description="Forbidden - Insufficient permissions"),
        },
        tags=["users"],
    )
    @handle_exceptions("Failed to retrieve users")
    @log_api_call()
    # @cache_response(ttl=300, cache_key_params=['page', 'search', 'role', 'status'])
    def get(self, request):
        """
        Get paginated list of users with filtering and search

        Query Parameters:
        - page: Page number (default: 1)
        - page_size: Number of items per page (default: 20, max: 100)
        - search: Search by email, first_name, last_name, or display_name
        - role: Filter by user role
        - status: Filter by user status (active, inactive, staff, admin)
        - ordering: Sort by field (email, first_name, last_name, date_joined)
        - has_projects: Filter users with/without projects (true/false)
        """

        logger.info(f"User list requested by {request.user.email}")

        try:
            # Get base queryset with optimizations
            queryset = self.get_queryset()

            # Apply filters
            queryset = self.filter_queryset(queryset, request)

            # Apply search
            search_query = request.query_params.get("search", "").strip()
            if search_query:
                queryset = self.apply_search(queryset, search_query)

            # Apply ordering
            queryset = self.apply_ordering(queryset, request)

            # Get total count before pagination
            total_count = queryset.count()

            # Apply pagination
            paginator = self.pagination_class()
            paginated_queryset = paginator.paginate_queryset(queryset, request)

            # Serialize data
            serializer = UserListSerializer(paginated_queryset, many=True)

            # Get pagination info
            pagination_info = {
                "current_page": paginator.page.number,
                "page_size": paginator.page.paginator.per_page,
                "total_pages": paginator.page.paginator.num_pages,
                "total_items": total_count,
                "has_next": paginator.page.has_next(),
                "has_previous": paginator.page.has_previous(),
                "next_page": (
                    paginator.page.next_page_number()
                    if paginator.page.has_next()
                    else None
                ),
                "previous_page": (
                    paginator.page.previous_page_number()
                    if paginator.page.has_previous()
                    else None
                ),
            }

            # Build response
            response = ResponseBuilder.success(
                data=serializer.data,
                message="Users retrieved successfully",
                meta={
                    "filters_applied": self.get_applied_filters(request),
                    "search_query": search_query,
                    "search_results_count": total_count,
                    "total_users": total_count,
                    "active_users": queryset.filter(is_active=True).count(),
                    "staff_users": queryset.filter(is_staff=True).count(),
                },
                pagination=pagination_info,
            )

            logger.info(
                f"Retrieved {len(serializer.data)} users for {request.user.email}"
            )
            return response.to_response()

        except Exception as e:
            logger.error(f"Error retrieving users for {request.user.email}: {str(e)}")
            raise

    def _query_service(self, request):
        return UserQueryService(request.query_params)

    def get_queryset(self):
        return UserQueryService().get_queryset()

    def filter_queryset(self, queryset, request):
        return self._query_service(request).filter_queryset(queryset)

    def apply_search(self, queryset, search_query):
        return UserQueryService().apply_search(queryset, search_query)

    def apply_ordering(self, queryset, request):
        return self._query_service(request).apply_ordering(queryset)

    def get_applied_filters(self, request):
        return self._query_service(request).applied_filters()


# === From UserLogoutAPIView.py ===

# accounts/views.py

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from drf_yasg.utils import swagger_auto_schema

# from drf_yasg import OpenApiSchema, OpenApiTypes
from drf_yasg import openapi


class UserLogoutAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @swagger_auto_schema(
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={"refresh": openapi.Schema(type=openapi.TYPE_STRING)},
            required=["refresh"],
        )
    )
    def post(self, request):
        try:
            refresh_token = request.data["refresh"]
            token = RefreshToken(refresh_token)
            token.blacklist()
            # response = Response({"detail": "Logged out"}, status=200)
            # response.delete_cookie("refresh_token", path="/api/token/refresh/")
            return Response(
                {"message": "Logout successful."}, status=status.HTTP_205_RESET_CONTENT
            )
            # return response
        except KeyError:
            return Response(
                {"error": "Refresh token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except TokenError:
            return Response(
                {"error": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )


# === From UserStatsAPIView.py ===

import logging
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.decorators.response import handle_exceptions, log_api_call
from apps.common.utils.response import ResponseBuilder
from apps.projects.models import Project
from apps.users.permissions import CanViewUsersPermission

User = get_user_model()
logger = logging.getLogger("apps.users.views")


class UserStatsAPIView(APIView):
    """
    API endpoint for user statistics
    """

    permission_classes = [IsAuthenticated, CanViewUsersPermission]

    @handle_exceptions("Failed to get user statistics")
    @log_api_call()
    # @cache_response(ttl=1)  # Cache for 1 second
    def get(self, request):
        """Get comprehensive user statistics"""

        try:
            # Basic user counts
            total_users = User.objects.count()
            active_users = User.objects.filter(is_active=True).count()
            inactive_users = User.objects.filter(is_active=False).count()
            staff_users = User.objects.filter(is_staff=True).count()
            admin_users = User.objects.filter(is_superuser=True).count()
            total_projects = Project.objects.count()

            # Role distribution
            role_stats = (
                User.objects.values("role").annotate(count=Count("id")).order_by("role")
            )

            # Recent user registrations
            last_30_days = timezone.now() - timedelta(days=30)
            recent_users = User.objects.filter(date_joined__gte=last_30_days).count()

            # Users with projects
            users_with_projects = (
                User.objects.filter(
                    user__isnull=False  # Adjust based on your Project model
                )
                .distinct()
                .count()
            )

            # Top users by project count
            top_users = (
                User.objects.annotate(
                    project_count=Count("user")  # Adjust based on your Project model
                )
                .filter(project_count__gt=0)
                .order_by("-project_count")[:10]
            )

            top_users_data = []
            for user in top_users:
                top_users_data.append(
                    {
                        "id": user.id,
                        "email": user.email,
                        "full_name": f"{user.first_name} {user.last_name}",
                        "project_count": user.project_count,
                    }
                )

            # Monthly registration trends (last 12 months)
            monthly_registrations = []
            for i in range(12):
                month_start = timezone.now().replace(day=1) - timedelta(days=30 * i)
                month_end = month_start + timedelta(days=31)

                count = User.objects.filter(
                    date_joined__gte=month_start, date_joined__lt=month_end
                ).count()

                monthly_registrations.append(
                    {"month": month_start.strftime("%Y-%m"), "count": count}
                )

            monthly_registrations.reverse()

            # Compile statistics
            stats = {
                "overview": {
                    "total_users": total_users,
                    "active_users": active_users,
                    "inactive_users": inactive_users,
                    "staff_users": staff_users,
                    "admin_users": admin_users,
                    "recent_users_30_days": recent_users,
                    "users_with_projects": users_with_projects,
                    "users_without_projects": total_users - users_with_projects,
                    "total_projects": total_projects,
                },
                "role_distribution": list(role_stats),
                "top_users_by_projects": top_users_data,
                "monthly_registrations": monthly_registrations,
                "percentages": {
                    "active_percentage": (
                        round((active_users / total_users) * 100, 2)
                        if total_users > 0
                        else 0
                    ),
                    "staff_percentage": (
                        round((staff_users / total_users) * 100, 2)
                        if total_users > 0
                        else 0
                    ),
                    "users_with_projects_percentage": (
                        round((users_with_projects / total_users) * 100, 2)
                        if total_users > 0
                        else 0
                    ),
                },
            }

            return ResponseBuilder.success(
                data=stats,
                message="User statistics retrieved successfully",
                meta={"generated_at": timezone.now().isoformat(), "cache_ttl": 600},
            ).to_response()

        except Exception as e:
            logger.error(f"Error getting user statistics: {str(e)}")
            raise


# === From UserToggleStatusAPIView.py ===

import logging

from django.contrib.auth import get_user_model
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.decorators.response import handle_exceptions, log_api_call
from apps.common.utils.response import ResponseBuilder
from apps.users.models import STATUS_CHOICES
from apps.users.permissions import CanUpdateUsersPermission

User = get_user_model()
logger = logging.getLogger("apps.users.views")


class UserToggleStatusAPIView(APIView):
    """
    API endpoint for Project Managers to toggle user active/inactive status
    """

    permission_classes = [IsAuthenticated, CanUpdateUsersPermission]

    @swagger_auto_schema(
        operation_summary="Toggle User Active Status",
        operation_description="""
        **Toggle User Active/Inactive Status**
        
        Allows Project Managers and Admins to toggle a user's active status.
        - If user is currently active (is_active=True), it will be set to inactive (is_active=False)
        - If user is currently inactive (is_active=False), it will be set to active (is_active=True)
        
        The `status` field will also be updated to match:
        - "active" when is_active=True
        - "inactive" when is_active=False
        
        **Permissions:**
        - Only Project Managers and Admins can toggle user status
        
        **Note:** Users cannot toggle their own status.
        """,
        manual_parameters=[
            openapi.Parameter(
                "user_id",
                openapi.IN_PATH,
                description="ID of the user whose status should be toggled",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=12,
            ),
        ],
        responses={
            200: openapi.Response(
                description="User status toggled successfully",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "User status toggled successfully",
                        "data": {
                            "id": 12,
                            "email": "user@example.com",
                            "is_active": False,
                            "status": "inactive",
                            "previous_status": "active",
                        },
                    }
                },
            ),
            400: openapi.Response(
                description="Bad request - Cannot toggle own status or invalid user",
                examples={
                    "application/json": {
                        "success": False,
                        "message": "You cannot toggle your own status",
                    }
                },
            ),
            404: openapi.Response(
                description="User not found",
                examples={
                    "application/json": {
                        "success": False,
                        "message": "User not found",
                    }
                },
            ),
            403: openapi.Response(
                description="Forbidden - Insufficient permissions",
                examples={
                    "application/json": {
                        "success": False,
                        "message": "You do not have permission to toggle user status",
                    }
                },
            ),
        },
        tags=["users"],
    )
    @handle_exceptions("Failed to toggle user status")
    @log_api_call()
    def post(self, request, user_id):
        """
        Toggle user active/inactive status
        
        Args:
            user_id: ID of the user to toggle
        """
        try:
            # Get the user to toggle
            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                return ResponseBuilder.error(
                    message="User not found",
                    status_code=status.HTTP_404_NOT_FOUND,
                ).to_response()

            # Prevent users from toggling their own status
            if user.id == request.user.id:
                return ResponseBuilder.error(
                    message="You cannot toggle your own status",
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()

            # Store previous status for response
            previous_is_active = user.is_active
            previous_status = user.status

            # Toggle is_active
            user.is_active = not user.is_active

            # Update status field to match is_active
            if user.is_active:
                user.status = STATUS_CHOICES.ACTIVE
            else:
                user.status = STATUS_CHOICES.INACTIVE

            # Save the user
            user.save(update_fields=["is_active", "status"])

            logger.info(
                f"User {user.id} ({user.email}) status toggled from "
                f"{'active' if previous_is_active else 'inactive'} to "
                f"{'active' if user.is_active else 'inactive'} by {request.user.email}"
            )

            return ResponseBuilder.success(
                data={
                    "id": user.id,
                    "email": user.email,
                    "is_active": user.is_active,
                    "status": user.status,
                    "previous_status": previous_status,
                    "previous_is_active": previous_is_active,
                },
                message="User status toggled successfully",
            ).to_response()

        except Exception as e:
            logger.error(
                f"Error toggling user {user_id} status by {request.user.email}: {str(e)}"
            )
            raise



# === From UserUpdateAPIView.py ===

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.users.serializers import UserUpdateSerializer
from apps.users.serializers import (
    UserUpdateRequestSerializer,
)
from apps.users.serializers import UserListSerializer
from apps.users.permissions import CanUpdateUsersPermission
from apps.users.models import CustomUser


class UserUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated, CanUpdateUsersPermission]

    @swagger_auto_schema(
        operation_description="""
        Update user information (accepts name, role, status, and other fields).
        
        **Permissions:**
        - Admin and Project Managers can update any user (including role and status)
        - Users can update their own profile (name, first_name, last_name only - cannot change role)
        
        **Allowed Fields:**
        - name (display_name)
        - first_name
        - last_name
        - role (Admin/PM only)
        - status (Admin/PM only)
        - is_active (Admin/PM only)
        """,
        operation_summary="Update user details",
        request_body=UserUpdateRequestSerializer,
        responses={
            200: UserListSerializer,
            400: "Validation error",
            403: "Permission denied",
            404: "User not found",
        },
    )
    def put(self, request, user_id):
        """
        Update user information.

        Permissions:
        - Users can update their own profile (name, first_name, last_name only)
        - Admin and Project Managers can update any user (including role)
        - Clients can update users within their domain
        """
        try:
            # Get the user to update
            user = get_object_or_404(CustomUser, id=user_id)

            # Check object-level permissions using CanUpdateUsersPermission
            permission = CanUpdateUsersPermission()
            if not permission.has_object_permission(request, self, user):
                return Response(
                    {
                        "error": "Permission denied",
                        "message": "You do not have permission to update this user.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Serialize and validate the update data
            serializer = UserUpdateSerializer(
                user, data=request.data, context={"request": request}, partial=True
            )

            if serializer.is_valid():
                # Update the user
                updated_user = serializer.save()

                return Response(
                    {
                        "message": "User updated successfully.",
                        "user": UserListSerializer(updated_user).data,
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

        except CustomUser.DoesNotExist:
            return Response(
                {
                    "error": "User not found",
                    "message": f"User with ID {user_id} does not exist.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {"error": "Failed to update user", "details": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_description="""
        Partially update user information (accepts name, role, status, and other fields).
        
        **Permissions:**
        - Admin and Project Managers can update any user (including role and status)
        - Users can update their own profile (name, first_name, last_name only - cannot change role)
        
        **Allowed Fields:**
        - name (display_name)
        - first_name
        - last_name
        - role (Admin/PM only)
        - status (Admin/PM only)
        - is_active (Admin/PM only)
        """,
        operation_summary="Partially update user details",
        request_body=UserUpdateRequestSerializer,
        responses={
            200: UserListSerializer,
            400: "Validation error",
            403: "Permission denied",
            404: "User not found",
        },
    )
    def patch(self, request, user_id):
        """
        Partially update user information.

        Permissions:
        - Users can update their own profile (name, first_name, last_name only)
        - Admin and Project Managers can update any user (including role)
        - Clients can update users within their domain
        """
        return self.put(request, user_id)


# === From user_bulk_delete_api.py ===

"""
User Bulk Delete API Views
API for bulk deleting multiple users
"""

from celery.result import AsyncResult
from django.db import transaction
from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.jobs.models import Job
from apps.users.models import CustomUser
from apps.users.permissions import CanDeleteUsersPermission


@swagger_auto_schema(
    method="delete",
    tags=["users"],
    operation_description="""
    **Bulk Delete Users**
    
    This endpoint allows you to delete multiple users at once by providing a list of user IDs.
    
    **Features:**
    - Hard delete (permanently removes users from database)
    - Validates all user IDs before performing any deletions
    - Returns detailed results for each user (successful/failed deletions)
    - Transactional operation (all-or-nothing approach)
    - Permission-based deletion (only admin and project managers can delete users)
    
    **Use Cases:**
    - Clean up multiple inactive or test users
    - Bulk removal of users who no longer need access
    - Administrative cleanup operations
    
    **Important Notes:**
    - Cannot delete your own account.
    - Requires proper permissions (admin or project manager role).
    - Prevents deletion of users who have projects with jobs currently being processed by Celery.
    - Prevents deletion of users who have direct jobs (not through projects) currently being processed by Celery.
    - Hard delete: permanently removes users from database (cannot be undone).
    - Returns detailed information about which users were deleted and which failed.
    """,
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["user_ids"],
        properties={
            "user_ids": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_INTEGER),
                description="List of user IDs to delete",
                example=[10, 11, 12, 13],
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
                                "user_id": 10,
                                "display_name": "Test User 1",
                                "email": "test1@example.com",
                                "message": "User permanently deleted from database",
                            },
                            {
                                "user_id": 11,
                                "display_name": "Test User 2",
                                "email": "test2@example.com",
                                "message": "User permanently deleted from database",
                            },
                        ],
                        "failed_deletions": [
                            {
                                "user_id": 12,
                                "display_name": "Active User",
                                "email": "active@example.com",
                                "error": "Cannot delete user that has active projects or jobs in progress",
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
            description="Bad request - Invalid user_ids or missing parameters",
            examples={
                "application/json": {"success": False, "error": "user_ids is required"}
            },
        ),
        404: openapi.Response(
            description="No valid users found",
            examples={
                "application/json": {
                    "success": False,
                    "error": "No valid users found. Some user IDs may not exist or be inaccessible",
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
@api_view(["DELETE"])
@permission_classes([IsAuthenticated, CanDeleteUsersPermission])
def bulk_delete_users_api(request):
    """
    API endpoint to bulk hard delete multiple users.

    Args:
        request: HTTP request containing user_ids list

    Returns:
        Response with deletion results for each user
    """
    try:
        # Validate request data
        user_ids = request.data.get("user_ids")

        if not user_ids:
            return Response(
                {"success": False, "error": "user_ids is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate user_ids is a list
        if not isinstance(user_ids, list):
            return Response(
                {"success": False, "error": "user_ids must be a list of integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate each user_id is an integer
        try:
            user_ids = [int(user_id) for user_id in user_ids]
        except (ValueError, TypeError):
            return Response(
                {"success": False, "error": "All user_ids must be valid integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not user_ids:
            return Response(
                {"success": False, "error": "At least one user_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Process each user
        successful_deletions = []
        failed_deletions = []

        with transaction.atomic():
            for user_id in user_ids:
                try:
                    # Get the user
                    try:
                        user = CustomUser.objects.get(id=user_id)
                    except CustomUser.DoesNotExist:
                        failed_deletions.append(
                            {
                                "user_id": user_id,
                                "display_name": None,
                                "email": None,
                                "error": f"User with ID {user_id} not found",
                            }
                        )
                        continue

                    # Check object-level permissions using our custom permission
                    delete_permission = CanDeleteUsersPermission()
                    if not delete_permission.has_object_permission(request, None, user):
                        failed_deletions.append(
                            {
                                "user_id": user_id,
                                "display_name": user.display_name,
                                "email": user.email,
                                "error": "You do not have permission to delete this user",
                            }
                        )
                        continue

                    # Prevent self-deletion
                    if user_id == request.user.id:
                        failed_deletions.append(
                            {
                                "user_id": user_id,
                                "display_name": user.display_name,
                                "email": user.email,
                                "error": "Cannot delete your own account",
                            }
                        )
                        continue

                    # Check if user can be deleted (no active projects or jobs)
                    # Check if user has any projects
                    user_projects = user.projects.filter(
                        status__in=["active", "running"]
                    ).exists()
                    if user_projects:
                        # Check if any of these projects have active jobs

                        projects_with_active_jobs = False
                        for project in user.projects.filter(
                            status__in=["active", "running"]
                        ):
                            active_jobs = project.jobs.filter(
                                is_deleted=False,
                                ai_processing_status__in=["in-progress", "processing"],
                            ).exists()

                            if active_jobs:
                                # Check if any jobs are actually being processed by Celery
                                jobs_in_progress = project.jobs.filter(
                                    is_deleted=False,
                                    ai_processing_status="processing",
                                    ai_processing_task_id__isnull=False,
                                )

                                for job in jobs_in_progress:
                                    try:
                                        task_result = AsyncResult(
                                            job.ai_processing_task_id
                                        )
                                        if task_result.status in [
                                            "PENDING",
                                            "STARTED",
                                            "PROGRESS",
                                        ]:
                                            projects_with_active_jobs = True
                                            break
                                    except Exception:
                                        # If we can't check Celery status, assume it's active
                                        projects_with_active_jobs = True
                                        break

                            if projects_with_active_jobs:
                                break

                        if projects_with_active_jobs:
                            failed_deletions.append(
                                {
                                    "user_id": user_id,
                                    "display_name": user.display_name,
                                    "email": user.email,
                                    "error": "Cannot delete user that has projects with jobs currently being processed by Celery",
                                }
                            )
                            continue

                    # Check if user has any direct jobs (not through projects)
                    user_jobs = Job.objects.filter(user=user, is_deleted=False).exists()
                    if user_jobs:
                        active_jobs = Job.objects.filter(
                            user=user,
                            is_deleted=False,
                            ai_processing_status__in=["in-progress", "processing"],
                        ).exists()

                        if active_jobs:
                            # Check if any jobs are actually being processed by Celery
                            jobs_in_progress = Job.objects.filter(
                                user=user,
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
                                    # If we can't check Celery status, assume it's active
                                    has_active_celery_tasks = True
                                    break

                            if has_active_celery_tasks:
                                failed_deletions.append(
                                    {
                                        "user_id": user_id,
                                        "display_name": user.display_name,
                                        "email": user.email,
                                        "error": "Cannot delete user that has jobs currently being processed by Celery",
                                    }
                                )
                                continue

                    # Store user info before deletion for response
                    user_info = {
                        "user_id": user_id,
                        "display_name": user.display_name,
                        "email": user.email,
                        "role": user.get_role_display(),
                        "status": user.get_status_display(),
                        "date_joined": user.date_joined,
                    }

                    # Hard delete: permanently remove the user from database
                    user.delete()

                    successful_deletions.append(
                        {
                            "user_id": user_id,
                            "display_name": user_info["display_name"],
                            "email": user_info["email"],
                            "message": "User permanently deleted from database",
                            "deleted_at": timezone.now(),
                            "deleted_by": request.user.id,
                        }
                    )

                except Exception as e:
                    failed_deletions.append(
                        {
                            "user_id": user_id,
                            "display_name": (
                                getattr(user, "display_name", None)
                                if "user" in locals()
                                else None
                            ),
                            "email": (
                                getattr(user, "email", None)
                                if "user" in locals()
                                else None
                            ),
                            "error": f"Failed to delete user: {str(e)}",
                        }
                    )

        # Prepare response
        total_processed = len(user_ids)
        total_successful = len(successful_deletions)
        total_failed = len(failed_deletions)

        if total_successful == 0 and total_failed > 0:
            return Response(
                {
                    "success": False,
                    "error": "No valid users found. Some user IDs may not exist or be inaccessible",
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


# === From views.py ===

import json

import jwt
import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from apps.users.serializers import MeSerializer

User = get_user_model()


@api_view(["GET"])
@permission_classes([AllowAny])
def public(request, format=None):
    try:
        public_credentials = {
            "client_id": settings.CLIENT_ID,
            "tenant_id": settings.TENANT_ID,
        }
        data = {
            "success": True,
            "data": public_credentials,
        }
        return Response(data=data)

    except Exception as e:
        data = {"success": False, "error": str(e)}
        return Response(data=data, status=status.HTTP_400_BAD_REQUEST)


@api_view(["POST"])
@permission_classes([AllowAny])
def continue_with_microsoft(request, format=None):
    code = request.data.get("code")
    if not code:
        data = {
            "success": False,
            "error": "No `code` provided",
        }
        return Response(data=data, status=status.HTTP_400_BAD_REQUEST)
    token_uri = (
        f"https://login.microsoftonline.com/{settings.TENANT_ID}/oauth2/v2.0/token"
    )
    parameters = {
        "client_id": settings.CLIENT_ID,
        "client_secret": settings.CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.REDIRECT_URI,
        "scope": settings.SCOPE,
    }
    try:
        response = requests.post(token_uri, parameters)
        if response.status_code >= 400:
            try:
                error_details = response.json()
            except ValueError:
                error_details = response.text
            data = {
                "success": False,
                "error": "Failed to retrieve tokens from Microsoft",
                "details": error_details,
            }
            return Response(data=data, status=response.status_code)
        data = json.loads(response.text)
        user_data = jwt.decode(data["id_token"], options={"verify_signature": False})
        if user_data["email"].split("@")[-1] in settings.ALLOWED_DOMAINS:
            user = User.objects.get_or_create(email=user_data["email"])
            if user[1]:
                user[0].display_name = user_data["name"]
                user_name_data = user_data["name"].split(" ")
                user[0].first_name = user_name_data[0]
                if len(user_name_data) > 1:
                    user[0].last_name = user_name_data[-1]
                user[0].save()
            refresh = RefreshToken.for_user(user[0])
            response_data = {
                "user": MeSerializer(user[0]).data,
                "token": {
                    "refresh": str(refresh),
                    "access": str(refresh.access_token),
                },
            }
            data = {
                "success": True,
                "data": response_data,
            }
            return Response(data=data)
        else:
            data = {
                "success": False,
                "error": "`email` outside of allowed domains",
            }
            return Response(data=data, status=status.HTTP_401_UNAUTHORIZED)
    except Exception as e:
        data = {"success": False, "error": str(e)}
        return Response(data=data, status=status.HTTP_401_UNAUTHORIZED)


