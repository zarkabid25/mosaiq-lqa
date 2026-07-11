from django.contrib import admin

from apps.translation_memory.models import (
    JobTranslationMemory,
    TranslationMemoryConfig,
    TranslationMemoryEntry,
)


@admin.register(TranslationMemoryConfig)
class TranslationMemoryConfigAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "client",
        "source_language",
        "target_language",
        "is_processed",
        "entries_count",
        "is_deleted",
        "created_at",
    )
    list_filter = ("is_processed", "is_deleted", "source_language", "target_language")
    search_fields = ("name", "file_name", "client__name")
    readonly_fields = ("entries_count", "created_at", "updated_at")


@admin.register(TranslationMemoryEntry)
class TranslationMemoryEntryAdmin(admin.ModelAdmin):
    list_display = ("id", "config", "source_raw", "edited_target_raw")
    list_filter = ("config",)
    search_fields = ("source_normalized", "edited_target_normalized")


@admin.register(JobTranslationMemory)
class JobTranslationMemoryAdmin(admin.ModelAdmin):
    list_display = ("id", "job", "config", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("job__name", "config__name")
