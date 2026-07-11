from django.contrib import admin
from .models import TermBaseConfig


@admin.register(TermBaseConfig)
class TermBaseConfigAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "created_by",
        "source_language",
        "target_language",
        "created_at",
    )
    list_filter = ("created_at", "source_language", "target_language")
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        ("Basic Information", {"fields": ("name", "created_by", "client",)}),
        ("Language Settings", {"fields": ("source_language", "target_language")}),
        ("File Configuration", {"fields": ("src_header", "trg_header")}),
        ("Data Backup", {"fields": ("dataframe_backup",)}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )
