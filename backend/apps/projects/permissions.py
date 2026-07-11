from rest_framework import permissions
from apps.users.models import ROLE_CHOICES


class CanDeleteProjectPermission(permissions.BasePermission):
    """
    Permission to check if user can delete a config.
    Allows:
    - Project Managers (can delete any config)
    - Clients (can delete projects associated with their client profile)
    - Project owner (user who created the config)
    - Admins (can delete any config)
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # External API key requests — scope is already gated by
        # IsInternalOrHasApiScope("projects:write"). has_object_permission
        # below still enforces tenant boundary.
        if getattr(request.user, "is_external", False):
            return True

        if request.user.role == ROLE_CHOICES.PROJECT_MANAGER:
            return True

        if request.user.role == ROLE_CHOICES.ADMIN:
            return True

        # For other roles (Client, Translator, Reviewer), check object-level permissions
        # This ensures they can only delete projects they have access to
        return (
            True  # Defer to has_object_permission for Clients, Translators, Reviewers
        )

    def has_object_permission(self, request, view, obj):
        # External API key — only allowed when the project's client is in the
        # key's permitted set (legacy single FK / allow-list / wildcard — all
        # handled by `permits()`).
        if getattr(request.user, "is_external", False):
            return bool(obj.client and request.user.permits(obj.client.client_id))

        # Admins and Project Managers can delete any config
        if request.user.role in [ROLE_CHOICES.PROJECT_MANAGER, ROLE_CHOICES.ADMIN]:
            return True

        # Project owner can always delete their own config
        if obj.user == request.user:
            return True

        # Users with client access can delete projects associated with their client
        # Check if user has a client profile and config belongs to that client
        has_client_profile = (
            hasattr(request.user, "client_profiles")
            and request.user.client_profiles.filter(is_deleted=False).exists()
        )
        if has_client_profile:
            client_profiles = request.user.client_profiles.filter(is_deleted=False)
            if any(obj.client == cp.client for cp in client_profiles):
                return True

        # Translators and Reviewers can NOT delete projects (only view them)
        # Even if they are assigned to jobs in the config
        if request.user.role in [ROLE_CHOICES.TRANSLATOR, ROLE_CHOICES.REVIEWER]:
            return False

        return False


class CanViewProjectPermission(permissions.BasePermission):
    """
    Permission to check if user can view a config.
    Allows:
    - Project Managers (can view any config)
    - Clients (can view projects associated with their client profile)
    - Project owner (user who created the config)
    - Admins (can view any config)
    - Translators/Reviewers (can view assigned projects)
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        # Admins and Project Managers can view any config
        if request.user.role in [ROLE_CHOICES.PROJECT_MANAGER, ROLE_CHOICES.ADMIN]:
            return True

        # Project owner can always view their own config
        if obj.user == request.user:
            return True

        # Users with client access can view projects associated with their client
        # Check if user has a client profile and config belongs to that client
        has_client_profile = (
            hasattr(request.user, "client_profiles")
            and request.user.client_profiles.filter(is_deleted=False).exists()
        )
        if has_client_profile:
            client_profiles = request.user.client_profiles.filter(is_deleted=False)
            if any(obj.client == cp.client for cp in client_profiles):
                return True

        # Translators and Reviewers can view projects they're assigned to
        # Check if user is assigned to any jobs in this config
        if request.user.role in [ROLE_CHOICES.TRANSLATOR, ROLE_CHOICES.REVIEWER]:
            if obj.jobs.filter(user=request.user).exists():
                return True

        return False
