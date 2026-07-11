from rest_framework import permissions
from apps.users.models import ROLE_CHOICES


class CanViewUsersPermission(permissions.BasePermission):
    """
    Custom permission to allow Admin and Project Managers to view users.
    """

    def has_permission(self, request, view):
        # Check if user is authenticated
        if not request.user.is_authenticated:
            return False

        # Admin and Project Managers can view users
        return (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
        )


class CanAddUsersPermission(permissions.BasePermission):
    """
    Custom permission to allow Admin and Project Managers to add users.
    """

    def has_permission(self, request, view):
        # Check if user is authenticated
        if not request.user.is_authenticated:
            return False

        # Admin and Project Managers can add users
        return (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
        )


class CanAddSpecificRolePermission(permissions.BasePermission):
    """
    Custom permission to check if user can add specific roles.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Get the role from request data
        role = request.data.get("role")

        if not role:
            return True  # Let the serializer handle validation

        # Admin and Project Managers can add any role
        if (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
        ):
            return True

        return False


class CanUpdateUsersPermission(permissions.BasePermission):
    """
    Custom permission to allow Admin and Project Managers to update users.
    """

    def has_permission(self, request, view):
        # Check if user is authenticated
        if not request.user.is_authenticated:
            return False

        # Admin and Project Managers can update users
        return (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
        )

    def has_object_permission(self, request, view, obj):
        """
        Check if user can update the specific user object.
        """
        # Users can always update their own profile
        if request.user == obj:
            return True

        # Admin, Project Managers, and Superusers can update any user
        if (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
        ):
            return True

        return False


class CanDeleteUsersPermission(permissions.BasePermission):
    """
    Custom permission to allow Admin and Project Managers to delete users.
    """

    def has_permission(self, request, view):
        # Check if user is authenticated
        if not request.user.is_authenticated:
            return False

        # Only Admin and Project Managers can delete users
        return (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
        )

    def has_object_permission(self, request, view, obj):
        """
        Check if user can delete the specific user object.
        """
        # Users cannot delete themselves
        if request.user == obj:
            return False

        # Admin, Project Managers, and Superusers can delete any user
        if (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
        ):
            return True

        return False
