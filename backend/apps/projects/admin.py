from django.contrib import admin
from .models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "project_name",
        "user",
        "client",
        "status",
        "created_at",
        "is_deleted",
    )
    list_filter = ("status", "is_deleted", "created_at")
    search_fields = (
        "project_name",
        "description",
        "user__username",
        "client__user__username",
    )
    ordering = ("-created_at",)

    fieldsets = (
        (
            "Basic Information",
            {"fields": ("project_name", "description", "user", "client")},
        ),
        ("Languages", {"fields": ("source_languages", "target_languages")}),
        ("Status", {"fields": ("status", "is_deleted")}),
        (
            "Timestamps",
            {
                "fields": ("created_at", "updated_at", "deleted_at", "deleted_by"),
                "classes": ("collapse",),
            },
        ),
    )

    readonly_fields = ("created_at", "updated_at")
    filter_horizontal = ("source_languages", "target_languages")
