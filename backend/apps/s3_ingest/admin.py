"""Read-only admin for S3Import rows.

Useful for ops debugging — "did this customer's import actually run, and
if it failed, what's the error_detail?". Writes are intentionally
disabled; this app's model state should only ever be mutated through the
ingest service.
"""

from __future__ import annotations

from django.contrib import admin

from apps.s3_ingest.models import S3Import


@admin.register(S3Import)
class S3ImportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "project_id",
        "bucket",
        "key",
        "etag",
        "imported_by",
        "imported_at",
        "has_error",
    )
    list_filter = ("region", "imported_at")
    search_fields = ("bucket", "key", "etag")
    readonly_fields = tuple(
        f.name for f in S3Import._meta.get_fields() if not f.many_to_many
    )

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    @admin.display(boolean=True, description="error?")
    def has_error(self, obj: S3Import) -> bool:
        return bool(obj.error_detail)
