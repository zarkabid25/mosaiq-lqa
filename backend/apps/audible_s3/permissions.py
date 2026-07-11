"""Permission for the audible_s3 endpoints.

Reuses the external-API scope permission: internal JWT callers pass through,
external ApiKey callers must carry the ``audible:s3`` scope.
"""

from __future__ import annotations

from apps.mqm_audible_apis.permissions import IsInternalOrHasApiScope

AUDIBLE_S3_SCOPE = "audible:s3"

HasAudibleS3Scope = IsInternalOrHasApiScope.with_scope(AUDIBLE_S3_SCOPE)
