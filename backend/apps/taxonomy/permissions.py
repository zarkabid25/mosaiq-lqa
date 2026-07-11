from rest_framework.permissions import BasePermission

from apps.clients.models import CustomerUser


class IsClientMember(BasePermission):
    """Authenticated internal staff (CustomUser) can access any client's
    taxonomy. CustomerUser instances are restricted to their own client.
    """

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False

        client_id = view.kwargs.get("client_id")
        if client_id is None:
            return False

        if isinstance(user, CustomerUser):
            return user.client_id == int(client_id)

        # CustomUser (internal staff) — broader access.
        return True
