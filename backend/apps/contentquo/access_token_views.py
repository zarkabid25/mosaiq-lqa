"""
Access Token admin API for ContentQuo — a router-registered ViewSet whose
**actions** (list / create / partial_update / destroy) back the frontend
"Access Token" tab. It issues + manages the ``ApiKey`` credentials handed to
ContentQuo, scoped to ``contentquo:read`` + ``contentquo:write``.

The ``ApiKey`` model + ``issue_api_key`` service are shared credential infra
(``apps.mqm_audible_apis``); this ViewSet is the ContentQuo-specific admin
surface over them, so it lives here and is served under ``/api/contentquo/``.

Internal-only: authenticated CustomUser with an admin / PM role (mirrors the
Connectors tab's `canConfigure` gate). The project auth chain
(``DualUserJWTAuthentication``) resolves the JWT; ApiKey-authenticated callers
are rejected (a key cannot mint other keys). The plaintext ``secret`` is
returned exactly once, on create.
"""
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.mqm_audible_apis.models import ApiKey, Scopes
from apps.mqm_audible_apis.services import issue_api_key

_ADMIN_ROLES = {"admin", "project_manager", "manager"}
_CONTENTQUO_SCOPES = [Scopes.CONTENTQUO_READ, Scopes.CONTENTQUO_WRITE]


class IsAdminOrProjectManager(BasePermission):
    """Internal admin/PM only. External ApiKey principals are rejected."""

    message = "Only an admin or project manager may manage access tokens."

    def has_permission(self, request, view):
        user = request.user
        if not (user and getattr(user, "is_authenticated", False)):
            return False
        if getattr(user, "is_external", False):  # ApiKeyPrincipal
            return False
        return str(getattr(user, "role", "") or "").lower() in _ADMIN_ROLES


def _serialize(key: ApiKey) -> dict:
    """Shape that matches the frontend `AccessToken` type (camelCase). No secret."""
    return {
        "id": str(key.id),
        "name": key.label,
        "description": key.description or "",
        "createdAt": key.created_at.isoformat() if key.created_at else None,
        "isActive": key.is_active,
    }


class AccessTokenViewSet(viewsets.ViewSet):
    """CRUD for ContentQuo access tokens, exposed as ViewSet actions."""

    permission_classes = [IsAdminOrProjectManager]

    def _contentquo_keys(self):
        # Scope the manager to ContentQuo access tokens so unrelated keys
        # (e.g. MQM Audible) don't surface in this UI. scopes is a JSON list.
        keys = ApiKey.objects.filter(revoked_at__isnull=True).order_by("-created_at")
        return [
            k for k in keys
            if any(str(s).startswith("contentquo:") for s in (k.scopes or []))
        ]

    def list(self, request):
        return Response([_serialize(k) for k in self._contentquo_keys()])

    def create(self, request):
        name = (request.data.get("name") or "").strip()
        description = (request.data.get("description") or "").strip()
        if not name:
            return Response(
                {"detail": "name is required.", "code": "INVALID_REQUEST_BODY"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        creds = issue_api_key(
            is_wildcard=True,
            scopes=list(_CONTENTQUO_SCOPES),
            label=name,
            created_by=request.user,
        )
        key = ApiKey.objects.get(key_id=creds.key_id)
        if description:
            key.description = description
            key.save(update_fields=["description"])

        body = _serialize(key)
        body["key"] = creds.key_id      # shown ONCE (generated-token modal)
        body["secret"] = creds.secret
        return Response(body, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        try:
            key = ApiKey.objects.get(pk=pk, revoked_at__isnull=True)
        except (ApiKey.DoesNotExist, ValueError):
            return Response({"detail": "Access token not found."}, status=status.HTTP_404_NOT_FOUND)

        if "name" in request.data:
            key.label = (request.data.get("name") or "").strip()
        if "description" in request.data:
            key.description = (request.data.get("description") or "").strip()
        if "isActive" in request.data:
            key.is_active = bool(request.data.get("isActive"))
        elif "is_active" in request.data:
            key.is_active = bool(request.data.get("is_active"))
        key.save()
        return Response(_serialize(key))

    def destroy(self, request, pk=None):
        # "Delete" == revoke (soft): keeps the audit row, drops it from the list.
        try:
            key = ApiKey.objects.get(pk=pk)
        except (ApiKey.DoesNotExist, ValueError):
            return Response({"detail": "Access token not found."}, status=status.HTTP_404_NOT_FOUND)
        key.is_active = False
        key.revoked_at = timezone.now()
        key.save(update_fields=["is_active", "revoked_at"])
        # 200 + body (not 204) — the frontend's shared apiRequest always parses JSON.
        return Response({"success": True, "id": str(key.id)}, status=status.HTTP_200_OK)
