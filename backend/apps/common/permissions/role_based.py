from django.contrib.auth import get_user_model
from rest_framework import permissions

User = get_user_model()


class IsProjectManager(permissions.BasePermission):
    """
    Permission class to check if user is a Project Manager.
    Project Managers have full access to all resources.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        )


class IsClient(permissions.BasePermission):
    """
    Permission class to check if user is a Client.
    Clients can only access their own domain-specific resources.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_client()
            or request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        )


class IsTranslator(permissions.BasePermission):
    """
    Permission class to check if user is a Translator.
    Translators have read-only access to assigned items only.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_translator()
            or request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        )


class IsReviewer(permissions.BasePermission):
    """
    Permission class to check if user is a Reviewer.
    Reviewers have read-only access to assigned items only.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_reviewer()
            or request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        )


class CanViewAllUsers(permissions.BasePermission):
    """
    Permission class to check if user can view all users.
    Only Project Managers and Admins can view all users.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.can_view_all_users()


class CanViewAllProjects(permissions.BasePermission):
    """
    Permission class to check if user can view all projects.
    Only Project Managers and Admins can view all projects.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.can_view_all_projects()


class CanViewAllJobs(permissions.BasePermission):
    """
    Permission class to check if user can view all jobs.
    Only Project Managers and Admins can view all jobs.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.can_view_all_jobs()


class CanCreateJobs(permissions.BasePermission):
    """
    Permission class to check if user can create jobs.
    Only Project Managers and Admins can create jobs.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.can_create_jobs()


class CanAddClients(permissions.BasePermission):
    """
    Permission class to check if user can add new clients.
    Only Project Managers and Admins can add clients.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.can_add_clients()


class CanAddUsers(permissions.BasePermission):
    """
    Permission class to check if user can add new users.
    Only Project Managers and Admins can add users globally.
    Clients can add users to their own domain.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.can_add_users()


class CanManageClientUsers(permissions.BasePermission):
    """
    Permission class to check if user can manage client users.
    Project Managers, Admins, and Clients can manage users within their domain.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.can_manage_client_users()


class ClientDomainAccess(permissions.BasePermission):
    """
    Permission class to ensure clients can only access their own domain resources.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Check if this is a CustomerUser (has _is_customer_user attribute)
        if (
            hasattr(request.user, "_is_customer_user")
            and request.user._is_customer_user
        ):
            # CustomerUser: always allow (domain checking happens in view logic)
            return True

        # Check if user has role methods (CustomUser)
        if hasattr(request.user, "is_project_manager") and callable(
            request.user.is_project_manager
        ):
            # Project Managers and Admins have access to all domains
            if (
                request.user.is_project_manager()
                or request.user.is_admin()
                or request.user.is_staff
            ):
                return True

            # Clients can only access their own domain
            if request.user.is_client():
                return True

        return False

    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False

        # Project Managers and Admins have access to all objects
        if (
            request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        ):
            return True

        # Clients can only access objects from their domain
        if request.user.is_client():
            # Check if the object belongs to the user's client domain
            user_client_domains = request.user.get_client_domains()

            # Handle different object types
            if hasattr(obj, "client") and obj.client:
                return obj.client.domain in user_client_domains
            elif hasattr(obj, "user") and obj.user:
                # Check if the user belongs to the same client domain
                user_domains = obj.user.get_client_domains()
                return any(domain in user_client_domains for domain in user_domains)
            elif hasattr(obj, "project") and obj.project:
                # Check if the project belongs to the user's client domain
                project_client_domains = obj.project.get_client_domains()
                return any(
                    domain in user_client_domains for domain in project_client_domains
                )

        return False


class AssignedItemsOnly(permissions.BasePermission):
    """
    Permission class for Translators and Reviewers to access only assigned items.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Project Managers and Admins have full access
        if (
            request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        ):
            return True

        # Translators and Reviewers can only access assigned items
        if request.user.is_translator() or request.user.is_reviewer():
            return True

        return False

    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False

        # Project Managers and Admins have access to all objects
        if (
            request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        ):
            return True

        # Translators and Reviewers can only access assigned items
        if request.user.is_translator() or request.user.is_reviewer():
            # Check if the object is assigned to the user
            if hasattr(obj, "assigned_to") and obj.assigned_to:
                return obj.assigned_to == request.user
            elif hasattr(obj, "translator") and obj.translator:
                return obj.translator == request.user
            elif hasattr(obj, "reviewer") and obj.reviewer:
                return obj.reviewer == request.user
            elif hasattr(obj, "user") and obj.user:
                return obj.user == request.user

        return False


class ReadOnlyForAssigned(permissions.BasePermission):
    """
    Permission class to ensure Translators and Reviewers have read-only access.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        # Project Managers and Admins have full access
        if (
            request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        ):
            return True

        # Translators and Reviewers can only read
        if request.user.is_translator() or request.user.is_reviewer():
            return request.method in permissions.SAFE_METHODS

        return True

    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False

        # Project Managers and Admins have full access
        if (
            request.user.is_project_manager()
            or request.user.is_admin()
            or request.user.is_staff
        ):
            return True

        # Translators and Reviewers can only read assigned items
        if request.user.is_translator() or request.user.is_reviewer():
            if request.method not in permissions.SAFE_METHODS:
                return False

            # Check if the object is assigned to the user
            if hasattr(obj, "assigned_to") and obj.assigned_to:
                return obj.assigned_to == request.user
            elif hasattr(obj, "translator") and obj.translator:
                return obj.translator == request.user
            elif hasattr(obj, "reviewer") and obj.reviewer:
                return obj.reviewer == request.user
            elif hasattr(obj, "user") and obj.user:
                return obj.user == request.user

        return True
