from django.db import models
from django.contrib.auth import get_user_model
from apps.common.identifiers import assign_uuid_if_missing
from apps.documents.models import Document
from apps.languages.models import Language

User = get_user_model()


class StyleGuideConfig(models.Model):
    """Main configuration model for style guides with language pair support"""

    uuid = models.CharField(
        max_length=8,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
        editable=False,
        help_text="Opaque 8-char base62 public identifier (auto-generated).",
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="style_guide_creator",
        null=True,
        blank=True,
    )
    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="style_guides",
        null=True, blank=True,
    )
    name = models.CharField(max_length=255)
    source_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="style_guide_source_language",
        null=True,
        blank=True,
    )
    target_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="style_guide_target_language",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Raw content backup as text for data recovery and frontend display
    content_backup = models.TextField(
        null=True,
        blank=True,
        help_text="Backup of raw style guide content as text for data recovery and frontend display",
    )

    # Processing status
    is_processed = models.BooleanField(
        default=False,
        help_text="Whether the style guide has been processed and is ready for use",
    )

    processing_error = models.TextField(
        null=True, blank=True, help_text="Error message if processing failed"
    )

    is_multi_file = models.BooleanField(
        default=False,
        help_text="Whether this style guide was created from multiple files",
    )

    is_saved = models.BooleanField(
        default=False, help_text="Business logic flag for style guide processing"
    )

    raw_content = models.TextField(
        null=True,
        blank=True,
        help_text="Temporary storage for raw combined text before AI processing",
    )

    is_default = models.BooleanField(
        default=False,
        help_text="Whether this is the default style guide for its client",
    )

    class Meta:
        db_table = "style_guides"
        verbose_name = "Style Guide Configuration"
        verbose_name_plural = "Style Guide Configurations"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["client"],
                condition=models.Q(is_default=True),
                name="unique_default_style_guide_per_client",
            )
        ]
        indexes = [
            models.Index(fields=["client", "is_default"]),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)


class StyleGuideEntry(models.Model):
    """Individual style guide entries stored in database for fast access"""

    style_guide = models.ForeignKey(
        StyleGuideConfig,
        on_delete=models.CASCADE,
        related_name="entries",
        help_text="Style guide this entry belongs to",
    )

    # Content information
    category = models.CharField(
        max_length=100,
        help_text="Category of the style rule (e.g., Grammar, Punctuation, Terminology)",
    )
    rule_title = models.CharField(
        max_length=255, help_text="Title or name of the style rule"
    )
    rule_content = models.TextField(help_text="Detailed content of the style rule")
    examples = models.TextField(
        blank=True, help_text="Examples of correct and incorrect usage"
    )

    # Language information
    source_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="style_guide_entry_source_language",
    )
    target_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="style_guide_entry_target_language",
    )

    # Metadata
    priority = models.IntegerField(default=1, help_text="Priority level (1-10)")
    is_active = models.BooleanField(
        default=True, help_text="Whether this entry is active"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "style_guide_entries"
        verbose_name = "Style Guide Entry"
        verbose_name_plural = "Style Guide Entries"
        ordering = ["-priority", "category", "rule_title"]
        unique_together = [
            [
                "style_guide",
                "category",
                "rule_title",
                "source_language",
                "target_language",
            ]
        ]
        indexes = [
            models.Index(fields=["source_language", "target_language"]),
            models.Index(fields=["category"]),
            models.Index(fields=["rule_title"]),
        ]

    def __str__(self):
        return f"{self.category}: {self.rule_title} ({self.source_language}-{self.target_language})"


class JobStyleGuide(models.Model):
    """
    Linking table between Job and StyleGuide with job-specific configuration.
    One job can have one style guide configuration.
    """

    job = models.OneToOneField(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="style_guide_config",
        help_text="Job this style guide configuration belongs to",
    )

    style_guide = models.ForeignKey(
        StyleGuideConfig,
        on_delete=models.SET_NULL,
        related_name="job_configurations",
        null=True,
        blank=True,
        help_text="Style guide to use for this job (optional - can be None if skipping)",
    )

    # Language configuration (linked to existing languages table)
    source_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="job_style_guide_source_language",
        help_text="Source language for this job",
    )

    target_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="job_style_guide_target_language",
        help_text="Target language for this job",
    )

    # Metadata
    is_active = models.BooleanField(
        default=True, help_text="Whether style guide processing is active for this job"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "job_style_guides"
        verbose_name = "Job Style Guide Configuration"
        verbose_name_plural = "Job Style Guide Configurations"
        ordering = ["-created_at"]

    def __str__(self):
        if self.style_guide:
            return f"Job {self.job.id} - Style Guide: {self.style_guide.name}"
        else:
            return f"Job {self.job.id} - No Style Guide (Skipped)"

    @property
    def has_style_guide(self):
        """Check if this job has an associated style guide"""
        return self.style_guide is not None

    @property
    def is_processing_enabled(self):
        """Check if style guide processing is enabled for this job"""
        return self.is_active and self.has_style_guide


class StyleGuideFile(models.Model):
    """
    Model to track individual files uploaded for a style guide
    """

    style_guide = models.ForeignKey(
        StyleGuideConfig,
        on_delete=models.CASCADE,
        related_name="uploaded_files",
        help_text="Style guide this file belongs to",
    )

    file_name = models.CharField(
        max_length=255, help_text="Original filename of the uploaded file"
    )

    upload_order = models.IntegerField(
        default=0, help_text="Order in which files were uploaded (for combining)"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "style_guide_files"
        verbose_name = "Style Guide File"
        verbose_name_plural = "Style Guide Files"
        ordering = ["upload_order", "created_at"]

    def __str__(self):
        return f"{self.style_guide.name} - {self.file_name}"
