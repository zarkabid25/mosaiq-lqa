"""
LQA Permissions
Custom permission classes for LQA views
"""

from django.shortcuts import get_object_or_404
from rest_framework import permissions

from apps.jobs.models import Job


class LQAAuthenticatedPermission(permissions.BasePermission):
    """
    Custom permission class that ensures users are authenticated
    and handles AnonymousUser gracefully
    """

    def has_permission(self, request, view):
        """Check if user is authenticated"""
        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        """Check object-level permissions"""
        if not request.user or not request.user.is_authenticated:
            return False

        # Check if user created the object
        if hasattr(obj, "created_by"):
            return obj.created_by == request.user

        # Check if user has access through session
        if hasattr(obj, "session") and hasattr(obj.session, "created_by"):
            return obj.session.created_by == request.user

        # Check if user has access through job
        if hasattr(obj, "job") and hasattr(obj.job, "user"):
            return obj.job.user == request.user

        return False


class StageRolePermission(permissions.BasePermission):
    """
    Role-based permission that checks stage-specific roles on the view.

    Usage in a view:
      permission_classes = [LQAAuthenticatedPermission, StageRolePermission]
      allowed_roles = ['first_reviewer']  # or ['translator'], ['reviewer2'], ['arbitrator']

    Admins/Staff are always allowed.
    If a view does not declare allowed_roles, this permission is a no-op (allows).
    """

    def _user_has_role(self, user, role_name: str) -> bool:
        checker_name = f"is_{role_name}"
        if hasattr(user, checker_name) and callable(getattr(user, checker_name)):
            try:
                return bool(getattr(user, checker_name)())
            except TypeError:
                # In case it's a property, not a method
                return bool(getattr(user, checker_name))
        # Fallback: check groups by name
        try:
            return user.groups.filter(name__iexact=role_name).exists()
        except Exception:
            return False

    def has_permission(self, request, view):
        # If no specific roles are required, allow (handled by other permissions)
        allowed_roles = getattr(view, "allowed_roles", None)
        if not allowed_roles:
            return True

        user = request.user
        if not user or not user.is_authenticated:
            return False

        # Admins/Staff pass
        if (
            getattr(user, "is_admin", lambda: False)()
            if callable(getattr(user, "is_admin", None))
            else getattr(user, "is_admin", False)
        ):
            return True
        if getattr(user, "is_staff", False):
            return True
        if getattr(user, "is_superuser", False):
            return True
        if (
            getattr(user, "is_project_manager", lambda: False)()
            if callable(getattr(user, "is_project_manager", None))
            else getattr(user, "is_project_manager", False)
        ):
            # Project managers allowed across stages by default
            return True

        # Check declared roles
        for role in allowed_roles:
            if self._user_has_role(user, role):
                return True

        return False


class ReviewerPermission(permissions.BasePermission):
    """
    Single permission for both First Reviewer and Reviewer2 stages.
    Allows:
      - admins/staff/project managers
      - users with role/group 'first_reviewer' OR 'reviewer2'
    Usage:
      permission_classes = [LQAAuthenticatedPermission, ReviewerPermission]
    """

    def _has_named_role(self, user, role_name: str) -> bool:
        checker_name = f"is_{role_name}"
        if hasattr(user, checker_name):
            attr = getattr(user, checker_name)
            try:
                return bool(attr()) if callable(attr) else bool(attr)
            except Exception:
                return False
        try:
            return user.groups.filter(name__iexact=role_name).exists()
        except Exception:
            return False

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False

        # Global overrides
        if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
            return True
        if (
            getattr(user, "is_admin", lambda: False)()
            if callable(getattr(user, "is_admin", None))
            else getattr(user, "is_admin", False)
        ):
            return True
        if (
            getattr(user, "is_project_manager", lambda: False)()
            if callable(getattr(user, "is_project_manager", None))
            else getattr(user, "is_project_manager", False)
        ):
            return True

        # Either first reviewer or reviewer2
        if self._has_named_role(user, "first_reviewer"):
            return True
        if self._has_named_role(user, "reviewer2"):
            return True

        return False


class LQASessionPermission(permissions.BasePermission):
    """
    Permission class for LQA Session operations
    """

    def has_permission(self, request, view):
        """Check if user can perform session operations"""
        if not request.user or not request.user.is_authenticated:
            return False

        # Allow all authenticated users to create sessions
        if request.method in permissions.SAFE_METHODS or request.method == "POST":
            return True

        return True

    def has_object_permission(self, request, view, obj):
        """Check if user can access specific session"""
        if not request.user or not request.user.is_authenticated:
            return False

        # Session creator has full access
        if obj.created_by == request.user:
            return True

        # Project managers and admins have access to all sessions
        if (
            request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        ):
            return True

        # Users assigned to the project can view sessions
        if hasattr(obj, "project") and obj.project:
            if request.user in obj.project.assigned_users.all():
                return request.method in permissions.SAFE_METHODS

        return False


class JobRolePermission(permissions.BasePermission):
    """
    Job-based role permission that checks if user is assigned to a specific job with a specific role.

    Uses existing Job model fields:
    - job.reviewer (for reviewer role - covers both First Review and Reviewer2)
    - job.translator (for translator role)
    - job.arbitrator (for arbitrator role)

    Usage in a view:
        permission_classes = [LQAAuthenticatedPermission, JobRolePermission]
        required_job_role = 'reviewer'  # or 'translator', 'arbitrator'

    Admins/Staff/Project Managers are always allowed.
    """

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False

        # Global overrides - PM/admin/staff can access everything
        if (
            getattr(user, "is_superuser", False)
            or getattr(user, "is_staff", False)
            or getattr(user, "is_admin", lambda: False)()
            if callable(getattr(user, "is_admin", None))
            else (
                getattr(user, "is_admin", False)
                or getattr(user, "is_project_manager", lambda: False)()
                if callable(getattr(user, "is_project_manager", None))
                else getattr(user, "is_project_manager", False)
            )
        ):
            return True

        # Get required role from view
        required_role = getattr(view, "required_job_role", None)
        if not required_role:
            return True  # No role requirement specified

        # Get job_id from view kwargs or related object
        job_id = self._get_job_id(request, view)
        if not job_id:
            return False

        try:
            job = get_object_or_404(Job, id=job_id)
        except:
            return False

        # Check if user is assigned to this job with the required role
        if required_role == "reviewer":
            return job.reviewer == user
        elif required_role == "translator":
            return job.translator == user
        elif required_role == "arbitrator":
            return job.arbitrator == user

        return False

    def _get_job_id(self, request, view):
        """Extract job_id from request/view context"""
        # Try to get from URL kwargs first
        job_id = view.kwargs.get("job_id")
        if job_id:
            return job_id

        # Try to get from related object if available
        if hasattr(view, "get_object"):
            try:
                obj = view.get_object()
                if hasattr(obj, "job"):
                    return obj.job.id
                elif hasattr(obj, "job_id"):
                    return obj.job_id
            except:
                pass

        # Try to get from queryset if it's a list view
        if hasattr(view, "get_queryset"):
            try:
                queryset = view.get_queryset()
                if queryset.exists():
                    first_obj = queryset.first()
                    if hasattr(first_obj, "job"):
                        return first_obj.job.id
                    elif hasattr(first_obj, "job_id"):
                        return first_obj.job_id
            except:
                pass

        return None
