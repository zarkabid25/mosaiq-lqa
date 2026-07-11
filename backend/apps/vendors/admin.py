from django.contrib import admin
from .models import VendorProfile, VendorProjectAssignment, JobNotification



@admin.register(VendorProfile)
class VendorProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "locale", "rating", "display_id")
    list_filter = ("locale", "rating")
    search_fields = ("user__email", "display_id")
    ordering = ("id",)

    fieldsets = (
        ("User Information", {"fields": ("user", "display_id")}),
        (
            "Profile Information",
            {"fields": ("locale", "language_specializations", "rating")},
        ),
    )

    filter_horizontal = ("language_specializations",)


@admin.register(VendorProjectAssignment)
class VendorProjectAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "vendor_profile",
        "project",
        "role",
        "status",
        "assigned_date",
        "started_at",
        "completed_at",
    )
    list_filter = ("role", "status", "assigned_date")
    search_fields = ("vendor_profile__user__email", "project__project_name")
    ordering = ("-assigned_date",)

    fieldsets = (
        (
            "Assignment Information",
            {"fields": ("vendor_profile", "project", "role", "status")},
        ),
        (
            "Payment Details",
            {"fields": ("rate", "currency")},
        ),
        (
            "Timestamps", 
            {"fields": ("assigned_date", "started_at", "completed_at"), "classes": ("collapse",)}
        ),
    )

    readonly_fields = ("assigned_date",)


@admin.register(JobNotification)
class JobNotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "job",
        "notification_type",
        "assigned_role",
        "status",
        "created_at",
        "read_at",
        "accepted_at",
        "rejected_at",
        "is_deleted",
    )
    list_filter = (
        "notification_type",
        "assigned_role",
        "status",
        "is_deleted",
        "created_at",
    )
    search_fields = (
        "user__email",
        "user__first_name",
        "user__last_name",
        "job__name",
        "title",
        "message",
    )
    ordering = ("-created_at",)
    
    fieldsets = (
        (
            "Notification Information",
            {
                "fields": (
                    "user",
                    "job",
                    "notification_type",
                    "assigned_role",
                    "status",
                )
            },
        ),
        (
            "Content",
            {
                "fields": (
                    "title",
                    "message",
                    "metadata",
                )
            },
        ),
        (
            "Tracking",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                    "read_at",
                    "accepted_at",
                    "rejected_at",
                    "created_by",
                )
            },
        ),
        (
            "Status",
            {
                "fields": ("is_deleted", "deleted_at", "deleted_by"),
                "classes": ("collapse",),
            },
        ),
    )
    
    readonly_fields = (
        "created_at",
        "updated_at",
        "read_at",
        "accepted_at",
        "rejected_at",
        "deleted_at",
    )
    
    def get_queryset(self, request):
        """Include deleted notifications in admin"""
        return self.model.all_objects.select_related(
            "user", "job", "created_by", "deleted_by"
        )
