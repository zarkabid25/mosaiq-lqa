from django.contrib import admin
from .models import Language


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "client_code",
        "region",
        "direction",
        "status",
        "created_at",
    )
    list_filter = ("status", "direction", "region", "created_at")
    search_fields = ("name", "code", "client_code", "native_name")
    ordering = ("name",)

    fieldsets = (
        (
            "Basic Information",
            {"fields": ("name", "native_name", "code", "client_code")},
        ),
        ("Configuration", {"fields": ("region", "direction", "status")}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )

    readonly_fields = ("created_at", "updated_at")
