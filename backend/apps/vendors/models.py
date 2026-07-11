from django.db import models
from django.contrib.auth import get_user_model
from apps.languages.models import Language
from apps.vendors.choices.LocaleChoices import LocaleChoices
from apps.vendors.choices.VendorProfile import STATUS_CHOICES

User = get_user_model()


class VendorProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        related_name="vendor_profile",
        null=True,
        blank=True,
    )
    locale = models.CharField(
        max_length=100, choices=LocaleChoices.choices, default=LocaleChoices.EN_US
    )
    language_specializations = models.ManyToManyField(Language, blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=0.00)
    display_id = models.CharField(max_length=20, unique=True, blank=True, null=True)

    # Many-to-many relationship with projects
    projects = models.ManyToManyField(
        "projects.Project",
        through="VendorProjectAssignment",
        related_name="assigned_vendors",
        blank=True,
    )

    class Meta:
        db_table = "vendor_profiles"
        verbose_name = "Vendor Profile"
        verbose_name_plural = "Vendor Profiles"
        ordering = ["id"]

    def __str__(self):
        if self.user:
            return f"Vendor Profile: {self.user}"
        return "Vendor Profile without User"

    @property
    def active_projects_count(self):
        """Get count of active projects"""
        return self.projects.filter(status="active").count()

    @property
    def completed_projects_count(self):
        """Get count of completed projects"""
        return self.projects.filter(status="completed").count()


class VendorProjectAssignment(models.Model):
    """
    Intermediate model for vendor-project many-to-many relationship
    """

    vendor_profile = models.ForeignKey(
        "VendorProfile", on_delete=models.CASCADE, related_name="project_assignments"
    )
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="vendor_assignments"
    )

    # Assignment details
    assigned_date = models.DateTimeField(auto_now_add=True)
    role = models.CharField(
        max_length=100, blank=True, null=True
    )  # e.g., 'translator', 'reviewer'
    status = models.CharField(
        max_length=20,
        choices=[
            ("assigned", "Assigned"),
            ("in_progress", "In Progress"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        default="assigned",
    )

    # Payment/rate information
    rate = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")

    # Timestamps
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "vendor_project_assignments"
        verbose_name = "Vendor Project Assignment"
        verbose_name_plural = "Vendor Project Assignments"
        unique_together = ["vendor_profile", "project"]
        ordering = ["-assigned_date"]

    def __str__(self):
        return f"{self.vendor_profile} assigned to {self.project}"


class JobNotification(models.Model):
    """
    Model to track job assignment notifications for linguists.
    
    When a job is assigned to a linguist (reviewer, translator, or arbitrator),
    a notification is created that the linguist must accept or reject.
    """
    
    NOTIFICATION_TYPE_CHOICES = [
        ("job_assignment", "Job Assignment"),
        ("stage_ready", "Stage Ready"),
        ("job_completed", "Job Completed"),
        ("reminder", "Reminder"),
    ]
    
    NOTIFICATION_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
        ("expired", "Expired"),
        ("read", "Read"),
    ]
    
    ROLE_CHOICES = [
        ("reviewer_1", "Reviewer Validation"),
        ("translator", "Translator Response"),
        ("reviewer_2", "Reviewer Reconciliation"),
        ("arbitrator", "Arbitrator"),
    ]
    
    # Core relationships
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="job_notifications",
        help_text="Linguist who receives this notification",
    )
    
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="notifications",
        help_text="Job this notification is about",
    )
    
    # Notification details
    notification_type = models.CharField(
        max_length=20,
        choices=NOTIFICATION_TYPE_CHOICES,
        default="job_assignment",
        help_text="Type of notification",
    )
    
    status = models.CharField(
        max_length=20,
        choices=NOTIFICATION_STATUS_CHOICES,
        default="pending",
        help_text="Status of the notification",
    )
    
    assigned_role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        help_text="Role the user is being assigned to",
    )
    
    # Message/title for display
    title = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Notification title",
    )
    
    message = models.TextField(
        blank=True,
        null=True,
        help_text="Additional notification message",
    )
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    
    # Created by (usually the PM who assigned the job)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_notifications",
        help_text="User who triggered this notification",
    )
    
    # Soft delete
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = "job_notifications"
        verbose_name = "Job Notification"
        verbose_name_plural = "Job Notifications"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "status", "is_deleted"]),
            models.Index(fields=["job", "assigned_role", "is_deleted"]),
            models.Index(fields=["created_at"]),
        ]
    
    def __str__(self):
        return f"Notification for {self.user}: {self.job.name} ({self.get_assigned_role_display()})"
    
    @property
    def is_pending(self):
        """Check if notification is still pending action"""
        return self.status == "pending"
    
    @property
    def is_expired(self):
        """Check if notification has expired"""
        from django.utils import timezone
        if self.expires_at and timezone.now() > self.expires_at:
            return True
        return self.status == "expired"
    
    def accept(self):
        """Mark notification as accepted"""
        from django.utils import timezone
        self.status = "accepted"
        self.accepted_at = timezone.now()
        self.save(update_fields=["status", "accepted_at", "updated_at"])
    
    def reject(self, reason=None):
        """Mark notification as rejected"""
        from django.utils import timezone
        self.status = "rejected"
        self.rejected_at = timezone.now()
        if reason:
            self.message = reason
        self.save(update_fields=["status", "rejected_at", "message", "updated_at"])
    
    def mark_as_read(self):
        """Mark notification as read"""
        from django.utils import timezone
        if not self.read_at:
            self.read_at = timezone.now()
            self.save(update_fields=["read_at", "updated_at"])
    
    def soft_delete(self):
        """Soft delete the notification"""
        from django.utils import timezone
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at", "updated_at"])
