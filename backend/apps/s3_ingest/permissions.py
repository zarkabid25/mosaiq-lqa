"""Permission class for the s3_ingest endpoints.

Pattern matches what apps/projects/views.py does role-by-role: admin /
superuser / staff / project_manager / 'admin' role see all projects;
CustomerUser sees only their client's projects; CustomUser with role
'client' resolves accessible client_ids via ClientProfile. Anyone else
is denied.

The helper that returns the user's accessible Project queryset is
exposed at module level so views (e.g. the import view) can reuse it
to validate the URL kwarg before doing any S3 work.
"""

from __future__ import annotations

from typing import Iterable, Optional

from django.db.models import QuerySet
from rest_framework.permissions import BasePermission

from apps.projects.models import Project


def accessible_projects(user) -> QuerySet[Project]:
    """Return the Project queryset the caller can see.

    Mirrors the role-based logic in
    ``apps.projects.views.ProjectsListView``. Single source of truth for
    s3_ingest so the list / import / status endpoints stay consistent.
    """
    if not user or not user.is_authenticated:
        return Project.objects.none()

    # Customer portal users (separate auth model, attached to one client).
    if getattr(user, "_is_customer_user", False):
        return Project.objects.filter(
            client_id=user.client_id, is_deleted=False
        )

    # Django admin / superuser / staff get full access.
    if user.is_superuser or getattr(user, "is_staff", False):
        return Project.objects.filter(is_deleted=False)

    role = getattr(user, "role", "")
    if role in ("project_manager", "admin"):
        return Project.objects.filter(is_deleted=False)

    if role == "client":
        # Lazy import to avoid pulling apps.clients into the import graph
        # of any caller that just wants the permission class.
        from apps.clients.models import ClientProfile

        client_ids = list(
            ClientProfile.objects.filter(user=user, is_deleted=False)
            .values_list("client_id", flat=True)
        )
        if not client_ids:
            return Project.objects.none()
        return Project.objects.filter(
            client_id__in=client_ids, is_deleted=False
        )

    return Project.objects.none()


class ProjectAccessPermission(BasePermission):
    """Pulls ``project_id`` from view kwargs and checks the caller has
    access via ``accessible_projects(user)``.

    Returns 403 (DRF default) if the user has no row for that project.
    The view itself does NOT need to repeat the check — but it WILL want
    to fetch the Project object, so it can call ``accessible_projects``
    directly to do both at once.
    """

    message = "You do not have access to this project."

    def has_permission(self, request, view) -> bool:
        project_id = view.kwargs.get("project_id")
        if project_id is None:
            return False
        return accessible_projects(request.user).filter(id=project_id).exists()
