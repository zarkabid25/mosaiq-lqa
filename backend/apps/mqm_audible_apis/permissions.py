from rest_framework import permissions

from apps.mqm_audible_apis.models import ApiKey


class IsInternalOrHasApiScope(permissions.BasePermission):
    """
    Permission factory that lets internal JWT users through unchanged
    AND lets ApiKey-authenticated requests through iff their key carries
    the required scope.

    Use via `.with_scope("projects:read")` so each view declares the scope
    it requires for external callers without affecting internal callers.

        permission_classes = [IsInternalOrHasApiScope.with_scope("projects:read")]
    """

    required_scope: str | None = None

    @classmethod
    def with_scope(cls, scope: str):
        return type(
            f"IsInternalOrHasApiScope_{scope.replace(':', '_')}",
            (cls,),
            {"required_scope": scope},
        )

    def has_permission(self, request, view) -> bool:
        if not (request.user and getattr(request.user, "is_authenticated", False)):
            return False

        if isinstance(request.auth, ApiKey):
            if not self.required_scope:
                return False
            return request.auth.has_scope(self.required_scope)

        # Internal JWT / Session caller — fall through to whatever role-based
        # checks the view already does. We do not gate scopes for internal users.
        return True
