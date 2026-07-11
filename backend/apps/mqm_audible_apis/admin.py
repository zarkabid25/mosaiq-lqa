from django.contrib import admin

from apps.mqm_audible_apis.models import ApiKey


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = (
        "key_id",
        "tenancy_summary",
        "label",
        "is_active",
        "rate_limit_per_minute",
        "last_used_at",
        "created_at",
    )
    list_filter = ("is_active", "is_wildcard", "client", "created_at")
    search_fields = ("key_id", "label", "client__name", "clients__name")
    filter_horizontal = ("clients",)
    readonly_fields = (
        "key_id",
        "encrypted_secret",
        "last_used_at",
        "created_at",
        "updated_at",
        "created_by",
    )
    fieldsets = (
        (None, {"fields": ("key_id", "label", "is_active")}),
        (
            "Tenancy (pick one mode)",
            {
                "fields": ("is_wildcard", "client", "clients"),
                "description": (
                    "Wildcard: key sees all clients (incl. future). "
                    "Allow-list: key sees the M2M selection. "
                    "Legacy: key sees the single FK Client. "
                    "Pick exactly one — wildcard wins if multiple are set."
                ),
            },
        ),
        ("Permissions", {"fields": ("scopes", "rate_limit_per_minute")}),
        ("Audit", {"fields": ("last_used_at", "revoked_at", "created_by", "created_at", "updated_at", "encrypted_secret")}),
    )

    @admin.display(description="Tenancy")
    def tenancy_summary(self, obj):
        if obj.is_wildcard:
            return "wildcard (all clients)"
        if obj.client_id:
            return f"legacy: client={obj.client_id}"
        # Avoid an N+1 in the changelist — only fetch a count when we need it.
        n = obj.clients.count()
        return f"allow-list ({n} client{'s' if n != 1 else ''})"

    def has_add_permission(self, request):
        # Keys must be issued via the management command so the secret is
        # printed exactly once. Creating from the admin form would leave the
        # admin staring at an empty `encrypted_secret` field.
        return False
