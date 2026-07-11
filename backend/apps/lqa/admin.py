from django.contrib import admin
from django.utils.html import format_html

from apps.lqa.models import (
    LQAConfiguration,
    LQASession,
    LQASegment,
    LQALog,
    LQATermMatch,
    Prompt,
    PromptHistory,
    AIProcessingResult,
    AIProcessingJob,
    AIProcessingQueue,
    FailedAIProcessing,
    FileUpload,
)


@admin.register(Prompt)
class PromptAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "title",
        "prompt_type",
        "category",
        "is_active",
        "created_by",
        "created_at",
        "updated_at",
    ]
    list_filter = ["prompt_type", "category", "is_active", "created_at", "updated_at"]
    search_fields = ["name", "title", "content", "description"]
    readonly_fields = ["created_at", "updated_at"]
    fieldsets = (
        (
            "Basic Information",
            {"fields": ("name", "title", "prompt_type", "category", "description")},
        ),
        ("Content", {"fields": ("content",), "classes": ("wide",)}),
        ("Status", {"fields": ("is_active",)}),
        (
            "Audit Information",
            {
                "fields": ("created_by", "updated_by", "created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )

    def save_model(self, request, obj, form, change):
        if change:
            obj.updated_by = request.user
        else:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_deleted=False)


@admin.register(PromptHistory)
class PromptHistoryAdmin(admin.ModelAdmin):
    list_display = ["prompt", "version", "changed_by", "change_reason", "created_at"]
    list_filter = ["prompt", "version", "created_at"]
    search_fields = ["prompt__name", "change_reason"]
    readonly_fields = ["prompt", "version", "content", "changed_by", "created_at"]

    def has_add_permission(self, request):
        return False  # History entries are created automatically

    def has_change_permission(self, request, obj=None):
        return False  # History entries should not be modified

    def has_delete_permission(self, request, obj=None):
        return False  # History entries should not be deleted


@admin.register(LQAConfiguration)
class LQAConfigurationAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "source_language",
        "target_language",
        "agent1_model",
        "agent2_model",
        "created_by",
        "created_at",
    ]
    list_filter = [
        "source_language",
        "target_language",
        "agent1_model",
        "agent2_model",
        "termbase_enabled",
        "style_guide_enabled",
    ]
    search_fields = ["name", "description"]
    readonly_fields = ["created_at", "updated_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("name", "description", "created_by")}),
        ("Language Settings", {"fields": ("source_language", "target_language")}),
        (
            "Agent 1 Configuration",
            {
                "fields": (
                    "agent1_model",
                    "agent1_temperature",
                    "agent1_batch_size",
                    "agent1_system_prompt",
                    "agent1_user_prompt",
                )
            },
        ),
        (
            "Agent 2 Configuration",
            {
                "fields": (
                    "agent2_model",
                    "agent2_temperature",
                    "agent2_batch_size",
                    "agent2_system_prompt",
                    "agent2_user_prompt",
                )
            },
        ),
        (
            "Term Base Settings",
            {
                "fields": (
                    "termbase_enabled",
                    "termbase_threshold",
                    "termbase_min_length",
                )
            },
        ),
        ("Style Guide", {"fields": ("style_guide_enabled", "style_guide_content")}),
        (
            "Filter Settings",
            {
                "fields": (
                    "exclude_locked",
                    "exclude_100_percent",
                    "exclude_repetitions",
                )
            },
        ),
        ("Processing Settings", {"fields": ("wait_seconds",)}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )


@admin.register(LQASession)
class LQASessionAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "project",
        "configuration",
        "status",
        "progress_percentage",
        "total_segments",
        "processed_segments",
        "created_by",
        "created_at",
    ]
    list_filter = ["status", "configuration", "project", "created_at"]
    search_fields = ["name", "description"]
    readonly_fields = ["created_at", "updated_at", "started_at", "completed_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("name", "description", "created_by")}),
        ("Relationships", {"fields": ("configuration", "project", "job")}),
        ("Files", {"fields": ("input_file", "output_file", "scorecard_file")}),
        ("Status", {"fields": ("status", "current_step", "progress_percentage")}),
        (
            "Results Summary",
            {
                "fields": (
                    "total_segments",
                    "processed_segments",
                    "segments_with_errors",
                    "accepted_segments",
                    "edited_segments",
                    "rejected_segments",
                )
            },
        ),
        (
            "Timing",
            {
                "fields": ("started_at", "completed_at", "created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )


@admin.register(LQASegment)
class LQASegmentAdmin(admin.ModelAdmin):
    list_display = [
        "segment_id",
        "session",
        "segment_order",
        "processing_status",
        "is_processed",
        "created_at",
    ]
    list_filter = ["processing_status", "is_processed", "session", "created_at"]
    search_fields = ["segment_id", "source_text", "target_text"]
    readonly_fields = ["created_at", "updated_at", "processed_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("session", "segment_id", "segment_order")}),
        (
            "Content",
            {
                "fields": (
                    "original_source",
                    "original_target",
                    "source_text",
                    "target_text",
                )
            },
        ),
        (
            "Tag Mapping",
            {"fields": ("source_tag_map", "target_tag_map"), "classes": ("collapse",)},
        ),
        (
            "File Metadata",
            {"fields": ("locked_status", "tm_percent"), "classes": ("collapse",)},
        ),
        ("Term Base", {"fields": ("termbase_matches",), "classes": ("collapse",)}),
        (
            "Processing Status",
            {"fields": ("is_processed", "processing_status", "processed_at")},
        ),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )


@admin.register(LQALog)
class LQALogAdmin(admin.ModelAdmin):
    list_display = ["session", "level", "step", "message", "created_at"]
    list_filter = ["level", "step", "session", "created_at"]
    search_fields = ["message", "session__name"]
    readonly_fields = ["created_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("session", "level", "step")}),
        ("Message", {"fields": ("message", "details")}),
        ("Timing", {"fields": ("created_at",), "classes": ("collapse",)}),
    )


@admin.register(AIProcessingResult)
class AIProcessingResultAdmin(admin.ModelAdmin):
    list_display = [
        "job",
        "segment_order",
        "lqa_status",
        "processing_status",
        "ai_provider",
        "ai_model_name",
        "created_at",
    ]
    list_filter = [
        "lqa_status",
        "processing_status",
        "ai_provider",
        "ai_model_name",
        "created_at",
    ]
    search_fields = ["job__id", "original_source", "original_target", "edited_target"]
    readonly_fields = ["created_at", "updated_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("job", "segment_order")}),
        (
            "AI Configuration",
            {"fields": ("ai_provider", "ai_model_name", "processing_status")},
        ),
        ("Original Content", {"fields": ("original_source", "original_target")}),
        (
            "AI Processing Results",
            {"fields": ("lqa_status", "edited_target", "rationale")},
        ),
        (
            "Error Details",
            {
                "fields": (
                    "error_1_category",
                    "error_1_severity",
                    "error_2_category",
                    "error_2_severity",
                    "error_3_category",
                    "error_3_severity",
                ),
                "classes": ("collapse",),
            },
        ),
        ("Error Handling", {"fields": ("feedback_error",), "classes": ("collapse",)}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )


@admin.register(AIProcessingJob)
class AIProcessingJobAdmin(admin.ModelAdmin):
    list_display = [
        "job",
        "ai_pass",
        "status",
        "total_segments",
        "processed_segments",
        "successful_segments",
        "failed_segments",
        "started_at",
    ]
    list_filter = ["ai_pass", "status", "ai_provider", "ai_model_name", "started_at"]
    search_fields = ["job__id"]
    readonly_fields = ["started_at", "completed_at", "created_at", "updated_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("job", "ai_pass")}),
        ("AI Configuration", {"fields": ("ai_provider", "ai_model_name")}),
        ("Status", {"fields": ("status", "retry_count", "error_message")}),
        (
            "Progress",
            {
                "fields": (
                    "total_segments",
                    "processed_segments",
                    "successful_segments",
                    "failed_segments",
                )
            },
        ),
        (
            "Timing",
            {
                "fields": ("started_at", "completed_at", "created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )


@admin.register(LQATermMatch)
class LQATermMatchAdmin(admin.ModelAdmin):
    list_display = [
        "segment",
        "source_term",
        "target_term",
        "match_score",
        "match_type",
        "created_at",
    ]
    list_filter = ["match_type", "match_score", "created_at"]
    search_fields = ["source_term", "target_term", "segment__segment_id"]
    readonly_fields = ["created_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("segment", "match_type")}),
        ("Terms", {"fields": ("source_term", "target_term")}),
        ("Match Details", {"fields": ("match_score",)}),
        ("Timing", {"fields": ("created_at",), "classes": ("collapse",)}),
    )


@admin.register(AIProcessingQueue)
class AIProcessingQueueAdmin(admin.ModelAdmin):
    list_display = [
        "job",
        "status",
        "priority",
        "position",
        "retry_count",
        "created_at",
        "started_at",
        "completed_at",
    ]
    list_filter = ["status", "priority", "created_at", "started_at", "completed_at"]
    search_fields = ["job__name", "job__id", "celery_task_id", "error_message"]
    readonly_fields = ["created_at", "started_at", "completed_at", "position"]
    ordering = ["position", "created_at"]

    fieldsets = (
        ("Basic Information", {"fields": ("job", "status", "priority")}),
        ("Queue Management", {"fields": ("position", "celery_task_id")}),
        ("Retry Configuration", {"fields": ("retry_count", "max_retries")}),
        ("Error Information", {"fields": ("error_message",), "classes": ("collapse",)}),
        (
            "Timing",
            {
                "fields": ("created_at", "started_at", "completed_at"),
                "classes": ("collapse",),
            },
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("job")


@admin.register(FailedAIProcessing)
class FailedAIProcessingAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "job_link",
        "project_name",
        "failure_type",
        "segments_processed",
        "retry_count",
        "is_retried",
        "failed_at",
    ]
    list_filter = ["failure_type", "is_retried", "retry_succeeded", "failed_at"]
    search_fields = ["job__name", "job__id", "error_message", "celery_task_id"]
    readonly_fields = ["failed_at", "retried_at"]
    ordering = ["-failed_at"]

    fieldsets = (
        ("Job Information", {"fields": ("job", "queue_entry")}),
        (
            "Failure Details",
            {"fields": ("failure_type", "error_message", "celery_task_id")},
        ),
        (
            "Processing Context",
            {
                "fields": (
                    "segments_total",
                    "segments_processed",
                    "segments_failed",
                    "processing_duration",
                )
            },
        ),
        (
            "Retry Information",
            {"fields": ("retry_count", "is_retried", "retry_succeeded", "retried_at")},
        ),
        ("System Information", {"fields": ("system_info",), "classes": ("collapse",)}),
        ("Timestamps", {"fields": ("failed_at",), "classes": ("collapse",)}),
    )

    def job_link(self, obj):
        """Display job name with link"""
        if obj.job:
            return format_html(
                '<a href="/admin/jobs/job/{}/change/">{}</a>', obj.job.id, obj.job.name
            )
        return "-"

    job_link.short_description = "Job"

    def project_name(self, obj):
        """Display project name"""
        if obj.job and obj.job.project:
            return obj.job.project.project_name
        return "-"

    project_name.short_description = "Project"

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("job", "job__project", "queue_entry")
        )


@admin.register(FileUpload)
class FileUploadAdmin(admin.ModelAdmin):
    """
    Custom admin class for the FileUpload model.
    """

    # Fields to display in the change list view
    list_display = (
        "file_name",
        "file_source",
        "created_by",
        "include_hidden_rows",
        "include_repetition",
        "created_at",
    )

    # Set default ordering for the list view (matches Meta class)
    ordering = ("-created_at",)
