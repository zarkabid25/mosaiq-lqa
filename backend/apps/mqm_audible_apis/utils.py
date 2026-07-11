from __future__ import annotations

from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.mqm_audible_apis.models import ApiKey


def is_external_request(request) -> bool:
    """
    True iff the request was authenticated by ApiKeyAuthentication.

    Use this in views to decide whether to apply the external serializer
    or the existing internal one. Centralized here so the convention stays
    consistent across every extended endpoint.
    """
    return isinstance(getattr(request, "auth", None), ApiKey)


def requested_client_id(request) -> int | None:
    """
    Pull the target client_id off the request without enforcing anything.

    Resolution order (first hit wins):
      1. URL kwarg `client_id` — covers `/api/projects/clients/<client_id>/`
      2. Query param `?client_id=` — covers list / filter endpoints
      3. JSON body field `"client"` or `"client_id"` — covers create endpoints

    Returns the parsed int or None if absent / unparseable. Caller decides
    whether absence is fatal (almost always: yes for external requests).
    """
    # 1. URL kwarg (resolved by DRF into request.parser_context)
    parser_context = getattr(request, "parser_context", None) or {}
    kwargs = parser_context.get("kwargs") or {}
    raw = kwargs.get("client_id")

    # 2. Query string
    if raw is None:
        raw = request.query_params.get("client_id") if hasattr(request, "query_params") else None

    # 3. JSON body
    if raw is None:
        body_data = getattr(request, "data", None)
        if isinstance(body_data, dict):
            raw = body_data.get("client_id") or body_data.get("client")

    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def require_client_id(request) -> int:
    """
    Like `requested_client_id` but raises 400 if missing / unparseable.

    Use in external views where the request MUST name its target tenant.
    Internal (JWT) callers should never hit this — gate the call with
    `is_external_request(request)` first.
    """
    cid = requested_client_id(request)
    if cid is None:
        raise ValidationError(
            {
                "client_id": (
                    "External requests must specify the target tenant: pass "
                    "?client_id=<N> on list endpoints, or `client_id` in the "
                    "request body for create endpoints."
                )
            }
        )
    return cid


def assert_client_permitted(request, client_id: int) -> None:
    """
    Raise 403 if the API key on this request is not allowed to act on
    the given client_id. No-op for internal (JWT) callers.
    """
    if not is_external_request(request):
        return
    if not request.user.permits(client_id):
        raise PermissionDenied(
            f"API key is not authorized for client_id={client_id}."
        )
