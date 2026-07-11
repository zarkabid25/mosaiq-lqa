from django.contrib import admin
from apps.style_guide.models import StyleGuideConfig, StyleGuideEntry, JobStyleGuide


@admin.register(StyleGuideConfig)
class StyleGuideConfigAdmin(admin.ModelAdmin):
    """Admin interface for StyleGuideConfig model"""

    list_display = [
        "name",
        "source_language",
        "target_language",
        "created_by",
        "created_at",
        "entry_count",
    ]
    list_filter = ["source_language", "target_language", "created_at"]
    search_fields = ["name", "created_by__email"]
    readonly_fields = ["created_at", "updated_at", "entry_count"]
    ordering = ["-created_at"]

    def entry_count(self, obj):
        """Display count of entries for this style guide"""
        return StyleGuideEntry.objects.filter(style_guide=obj, is_active=True).count()

    entry_count.short_description = "Entries"


@admin.register(StyleGuideEntry)
class StyleGuideEntryAdmin(admin.ModelAdmin):
    """Admin interface for StyleGuideEntry model"""

    list_display = [
        "rule_title",
        "category",
        "style_guide",
        "source_language",
        "target_language",
        "priority",
        "is_active",
    ]
    list_filter = [
        "category",
        "source_language",
        "target_language",
        "priority",
        "is_active",
        "created_at",
    ]
    search_fields = ["rule_title", "rule_content", "examples", "style_guide__name"]
    readonly_fields = ["created_at", "updated_at"]
    ordering = ["-priority", "category", "rule_title"]

    fieldsets = (
        (
            "Basic Information",
            {"fields": ("style_guide", "category", "rule_title", "rule_content")},
        ),
        ("Language Information", {"fields": ("source_language", "target_language")}),
        ("Additional Information", {"fields": ("examples", "priority", "is_active")}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )


@admin.register(JobStyleGuide)
class JobStyleGuideAdmin(admin.ModelAdmin):
    """Admin interface for JobStyleGuide model"""

    list_display = [
        "job",
        "style_guide",
        "source_language",
        "target_language",
        "is_active",
        "has_style_guide",
    ]
    list_filter = ["source_language", "target_language", "is_active", "created_at"]
    search_fields = ["job__id", "style_guide__name", "job__project__name"]
    readonly_fields = ["created_at", "updated_at", "has_style_guide"]
    ordering = ["-created_at"]

    fieldsets = (
        ("Job Information", {"fields": ("job",)}),
        ("Style Guide Configuration", {"fields": ("style_guide",)}),
        ("Language Configuration", {"fields": ("source_language", "target_language")}),
        ("Status", {"fields": ("is_active", "has_style_guide")}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )
