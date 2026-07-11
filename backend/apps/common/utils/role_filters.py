from django.contrib.auth import get_user_model

User = get_user_model()


class RoleBasedFilters:
    """
    Utility class for applying role-based filters to querysets
    """

    @staticmethod
    def filter_users_by_role(user, queryset):
        """
        Filter users based on the requesting user's role

        Args:
            user: The requesting user
            queryset: User queryset to filter

        Returns:
            Filtered queryset
        """
        if user.is_project_manager() or user.is_admin() or user.is_staff:
            # Project Managers can see all users
            return queryset
        elif user.is_client():
            # Clients can only see users from their domain
            user_client_domains = user.get_client_domains()
            return queryset.filter(
                client_profiles__client__domain__in=user_client_domains,
                client_profiles__is_deleted=False,
            ).distinct()
        else:
            # Translators and Reviewers can only see themselves
            return queryset.filter(id=user.id)

    @staticmethod
    def filter_clients_by_role(user, queryset):
        """
        Filter clients based on the requesting user's role

        Args:
            user: The requesting user
            queryset: Client queryset to filter

        Returns:
            Filtered queryset
        """
        if user.is_project_manager() or user.is_admin() or user.is_staff:
            # Project Managers can see all clients
            return queryset
        elif user.is_client():
            # Clients can only see their own client
            return queryset.filter(
                client_profiles__user=user, client_profiles__is_deleted=False
            ).distinct()
        else:
            # Translators and Reviewers cannot see any clients
            return queryset.none()

    @staticmethod
    def filter_projects_by_role(user, queryset):
        """
        Filter projects based on the requesting user's role

        Args:
            user: The requesting user
            queryset: Project queryset to filter

        Returns:
            Filtered queryset
        """
        if user.is_project_manager() or user.is_admin() or user.is_staff:
            # Project Managers can see all projects
            return queryset
        elif user.is_client():
            # Clients can only see projects from their domain
            user_client_domains = user.get_client_domains()
            return queryset.filter(
                # Assuming projects have a client field or are linked through users
                client__domain__in=user_client_domains
            ).distinct()
        else:
            # Translators and Reviewers can only see projects they're assigned to
            return queryset.filter(
                # Assuming projects have assigned users
                assigned_users=user
            ).distinct()

    @staticmethod
    def filter_jobs_by_role(user, queryset):
        """
        Filter jobs based on the requesting user's role

        Args:
            user: The requesting user
            queryset: Job queryset to filter

        Returns:
            Filtered queryset
        """
        if user.is_project_manager() or user.is_admin() or user.is_staff:
            # Project Managers can see all jobs
            return queryset
        elif user.is_client():
            # Clients can only see jobs from their domain
            user_client_domains = user.get_client_domains()
            return queryset.filter(
                # Assuming jobs are linked to projects which are linked to clients
                project__client__domain__in=user_client_domains
            ).distinct()
        else:
            # Translators and Reviewers can only see jobs assigned to them
            return queryset.filter(assigned_to=user).distinct()

    @staticmethod
    def filter_documents_by_role(user, queryset):
        """
        Filter documents based on the requesting user's role

        Args:
            user: The requesting user
            queryset: Document queryset to filter

        Returns:
            Filtered queryset
        """
        if user.is_project_manager() or user.is_admin() or user.is_staff:
            # Project Managers can see all documents
            return queryset
        elif user.is_client():
            # Clients can only see documents from their domain
            user_client_domains = user.get_client_domains()
            return queryset.filter(
                # Assuming documents are linked to projects which are linked to clients
                project__client__domain__in=user_client_domains
            ).distinct()
        else:
            # Translators and Reviewers can only see documents assigned to them
            return queryset.filter(assigned_to=user).distinct()

    @staticmethod
    def can_access_object(user, obj):
        """
        Check if a user can access a specific object

        Args:
            user: The requesting user
            obj: The object to check access for

        Returns:
            bool: True if user can access the object
        """
        if user.is_project_manager() or user.is_admin() or user.is_staff:
            return True

        # Check based on object type
        if hasattr(obj, "client") and obj.client:
            # Object has a direct client relationship
            user_client_domains = user.get_client_domains()
            return obj.client.domain in user_client_domains

        elif hasattr(obj, "user") and obj.user:
            # Object belongs to a user
            if user.is_client():
                # Check if the user belongs to the same client domain
                user_domains = obj.user.get_client_domains()
                requestor_domains = user.get_client_domains()
                return any(domain in requestor_domains for domain in user_domains)
            else:
                # Translators and Reviewers can only access their own objects
                return obj.user == user

        elif hasattr(obj, "project") and obj.project:
            # Object belongs to a project
            if user.is_client():
                # Check if the project belongs to the user's client domain
                project_client_domains = obj.project.get_client_domains()
                user_client_domains = user.get_client_domains()
                return any(
                    domain in user_client_domains for domain in project_client_domains
                )
            else:
                return user in obj.project.assigned_users.all()

        elif hasattr(obj, "assigned_to") and obj.assigned_to:
            # Object is assigned to a user
            return obj.assigned_to == user

        return False

    @staticmethod
    def get_user_permissions_summary(user):
        """
        Get a summary of user permissions for debugging/logging

        Args:
            user: The user to get permissions for

        Returns:
            dict: Summary of user permissions
        """
        return {
            "user_id": user.id,
            "email": user.email,
            "role": user.role,
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
            "permissions": {
                "can_view_all_users": user.can_view_all_users(),
                "can_view_all_projects": user.can_view_all_projects(),
                "can_view_all_jobs": user.can_view_all_jobs(),
                "can_create_jobs": user.can_create_jobs(),
                "can_add_clients": user.can_add_clients(),
                "can_add_users": user.can_add_users(),
                "can_manage_client_users": user.can_manage_client_users(),
                "can_view_assigned_items_only": user.can_view_assigned_items_only(),
            },
            "client_domains": list(user.get_client_domains()),
        }
