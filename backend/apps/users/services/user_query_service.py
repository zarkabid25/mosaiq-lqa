from django.contrib.auth import get_user_model
from django.db.models import Count, Prefetch, Q

from apps.projects.models import Project

User = get_user_model()


class UserQueryService:
    """Builds the filtered/searched/ordered user queryset shared by
    ``UserListAPIView`` and the job-creation wizard bootstrap.

    Accepts a plain mapping of params (e.g. a DRF ``QueryDict`` or a regular
    ``dict``) so callers don't need an HTTP ``request`` object.
    """

    VALID_ORDERING_FIELDS = (
        "email", "-email",
        "first_name", "-first_name",
        "last_name", "-last_name",
        "date_joined", "-date_joined",
        "role", "-role",
        "project_count", "-project_count",
    )
    DEFAULT_ORDERING = "-date_joined"

    APPLIED_FILTER_KEYS = (
        "search",
        "role",
        "status",
        "has_projects",
        "date_from",
        "date_to",
        "ordering",
    )

    def __init__(self, params=None):
        self.params = params if params is not None else {}

    def build(self):
        """Return ``(queryset, applied_filters_dict)``."""
        queryset = self.get_queryset()
        queryset = self.filter_queryset(queryset)
        search_query = (self.params.get("search") or "").strip()
        if search_query:
            queryset = self.apply_search(queryset, search_query)
        queryset = self.apply_ordering(queryset)
        return queryset, self.applied_filters()

    def get_queryset(self):
        return (
            User.objects.select_related()
            .prefetch_related(
                Prefetch("user", queryset=Project.objects.select_related("user"))
            )
            .annotate(project_count=Count("user", distinct=True))
        )

    def filter_queryset(self, queryset):
        filters = Q()

        role = self.params.get("role")
        if role:
            filters &= Q(role=role)

        status_filter = self.params.get("status")
        if status_filter == "active":
            filters &= Q(is_active=True, is_staff=False, is_superuser=False)
        elif status_filter == "inactive":
            filters &= Q(is_active=False)
        elif status_filter == "staff":
            filters &= Q(is_staff=True)
        elif status_filter == "admin":
            filters &= Q(is_superuser=True)

        has_projects = self.params.get("has_projects")
        if has_projects is not None:
            if str(has_projects).lower() == "true":
                filters &= Q(project_count__gt=0)
            elif str(has_projects).lower() == "false":
                filters &= Q(project_count=0)

        date_from = self.params.get("date_from")
        if date_from:
            filters &= Q(date_joined__gte=date_from)
        date_to = self.params.get("date_to")
        if date_to:
            filters &= Q(date_joined__lte=date_to)

        return queryset.filter(filters)

    def apply_search(self, queryset, search_query):
        search_filters = Q()
        for word in search_query.strip().split():
            word_filters = Q()
            word_filters |= Q(email__icontains=word)
            word_filters |= Q(first_name__icontains=word)
            word_filters |= Q(last_name__icontains=word)
            word_filters |= Q(display_name__icontains=word)
            word_filters |= Q(first_name__icontains=word, last_name__icontains=word)
            word_filters |= Q(role__icontains=word)
            search_filters &= word_filters
        return queryset.filter(search_filters)

    def apply_ordering(self, queryset):
        ordering = self.params.get("ordering") or self.DEFAULT_ORDERING
        if ordering in self.VALID_ORDERING_FIELDS:
            return queryset.order_by(ordering)
        return queryset.order_by(self.DEFAULT_ORDERING)

    def applied_filters(self):
        result = {}
        for key in self.APPLIED_FILTER_KEYS:
            value = self.params.get(key)
            if value:
                result[key] = value
        return result
