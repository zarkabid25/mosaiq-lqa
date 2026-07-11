from django.contrib import admin
from django.utils.html import format_html
from django.contrib.postgres.fields import ArrayField
from django.forms import Textarea
from django.db import models

from .models import Job, JobAgentConfig


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "user",
        "project",
        "status",
        "current_step_display",  # custom method
        "progress_bar",  # custom progress bar
        "is_draft",
        "reviewer",
        "translator",
        "arbitrator",
        "created_at",
    )
    list_filter = (
        "status",
        "is_draft",
        "current_step",
        "project",
        "source_language",
        "target_language",
        "created_at",
    )
    search_fields = (
        "name",
        "description",
        "user__username",
        "user__email",
        "project__project_name",
        "reviewer__email",
        "translator__email",
        "arbitrator__email",
    )
    ordering = ("-created_at",)
    readonly_fields = (
        "created_at",
        "updated_at",
        "wizard_progress",
        "progress_bar_display",
    )

    fieldsets = (
        ("Basic Information", {"fields": ("name", "description", "user", "project")}),
        (
            "Wizard Status",
            {
                "fields": (
                    "is_draft",
                    "wizard_progress",
                    "progress_bar_display",
                    "current_step",
                    "completed_steps",
                ),
                "description": "Job creation wizard progress",
            },
        ),
        ("Languages", {"fields": ("source_language", "target_language")}),
        (
            "File & Columns",
            {
                "fields": (
                    "file_upload",
                    "source_column",
                    "target_column",
                    "initial_row_number",
                    "final_row_number",
                )
            },
        ),
        (
            "AI Configuration",
            {
                "fields": (
                    "ai1_provider",
                    "ai1_model_name",
                    "ai2_provider",
                    "ai2_model_name",
                )
            },
        ),
        ("Term Base & Style Guide", {"fields": ("term_base", "style_guide")}),
        (
            "Team Members",
            {
                "fields": ("reviewer", "translator", "arbitrator"),
                "classes": ("collapse",),
            },
        ),
        (
            "Processing Status",
            {
                "fields": (
                    "status",
                    "stages",
                    "ai_processing_status",
                    "total_words_count",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )

    # Fix: Use formfield_overrides for ArrayField to show as textarea
    formfield_overrides = {
        ArrayField: {"widget": Textarea(attrs={"rows": 4, "cols": 80})},
    }

    # Custom display methods
    def current_step_display(self, obj):
        step_labels = dict(obj.JOB_CREATION_STEPS)
        return step_labels.get(obj.current_step, obj.current_step)

    current_step_display.short_description = "Current Step"

    def progress_bar(self, obj):
        if obj.wizard_progress is None:
            return "—"
        color = (
            "green"
            if obj.wizard_progress >= 80
            else "orange" if obj.wizard_progress >= 50 else "red"
        )
        return format_html(
            '<div style="background:#eee;width:100px;height:15px;display:inline-block;border-radius:4px;overflow:hidden;">'
            '<div style="background:{};width:{}%;height:100%;transition:width 0.3s;"></div>'
            "</div> <small><b>{}%</b></small>",
            color,
            obj.wizard_progress,
            obj.wizard_progress,
        )

    progress_bar.short_description = "Progress"

    def progress_bar_display(self, obj):
        return self.progress_bar(obj)

    progress_bar_display.short_description = "Progress Visual"

    # Make progress bar sortable
    def get_queryset(self, request):
        return (
            super().get_queryset(request).annotate(progress=models.F("wizard_progress"))
        )

    # Optional: Add actions
    actions = ["mark_as_ready", "mark_as_draft"]

    def mark_as_ready(self, request, queryset):
        updated = queryset.update(status="ready", is_draft=False)
        self.message_user(request, f"{updated} jobs marked as ready.")

    mark_as_ready.short_description = "Mark selected jobs as Ready to Start"

    def mark_as_draft(self, request, queryset):
        updated = queryset.update(status="pending", is_draft=True, wizard_progress=0)
        self.message_user(request, f"{updated} jobs reset to draft.")

    mark_as_draft.short_description = "Reset selected jobs to Draft"


@admin.register(JobAgentConfig)
class JobAgentConfigAdmin(admin.ModelAdmin):
    list_display = ("job", "provider", "model_name", "agent_type", "created_at")
    list_filter = ("agent_type", "provider", "created_at")
    search_fields = ("job__name", "provider__provider")
    ordering = ("-created_at",)

    fieldsets = (
        ("Relation", {"fields": ("job",)}),
        ("Agent Configuration", {"fields": ("provider", "model_name", "agent_type")}),
        ("Settings", {"fields": ("settings",)}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )

    readonly_fields = ("created_at", "updated_at")

    # Pretty JSON display for settings
    formfield_overrides = {
        models.JSONField: {"widget": Textarea(attrs={"rows": 10, "cols": 80})},
    }
