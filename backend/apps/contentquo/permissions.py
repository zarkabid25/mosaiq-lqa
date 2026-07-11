"""
Permission classes for the ContentQuo public API.

Reuses ``apps.mqm_audible_apis.permissions.IsInternalOrHasApiScope`` — internal
JWT users pass through; ContentQuo bearer-token callers (whose ``request.auth``
is an ``ApiKey``) must carry the named scope.
"""
from apps.mqm_audible_apis.models import Scopes
from apps.mqm_audible_apis.permissions import IsInternalOrHasApiScope

HasContentQuoRead = IsInternalOrHasApiScope.with_scope(Scopes.CONTENTQUO_READ)
HasContentQuoWrite = IsInternalOrHasApiScope.with_scope(Scopes.CONTENTQUO_WRITE)
