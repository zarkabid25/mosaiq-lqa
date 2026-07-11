# files/models.py

import logging
from django.db import models
from apps.documents.models import Document
from django.contrib.auth import get_user_model

from apps.common.identifiers import assign_uuid_if_missing

logger = logging.getLogger(__name__)

User = get_user_model()


class TermBaseConfig(models.Model):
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
        related_name="term_base_creator",
        null=True,
        blank=True,
    )
    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="term_bases",
        help_text="Client this term base belongs to", null=True, blank=True,
    )
    name = models.CharField(max_length=255)
    source_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="term_base_source_language",
        null=True,
        blank=True,
    )
    target_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="term_base_target_language",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # DataFrame backup as JSON for data recovery and frontend display
    dataframe_backup = models.JSONField(
        null=True,
        blank=True,
        help_text="Backup of parsed DataFrame as JSON for data recovery and frontend display",
    )

    # Column headers for parsing
    src_header = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Source column header in the file",
    )

    trg_header = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Target column header in the file",
    )

    # Processing status
    is_processed = models.BooleanField(
        default=False,
        help_text="Whether the term base has been processed and is ready for use",
    )

    processing_error = models.TextField(
        null=True, blank=True, help_text="Error message if processing failed"
    )

    # File storage
    file_path = models.CharField(
        max_length=500,
        null=True,
        blank=True,
        help_text="Path to the uploaded file on disk/storage",
    )

    file_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Original filename of the uploaded file",
    )

    # Business logic flag
    is_saved = models.BooleanField(
        default=False, help_text="Business logic flag for term base processing"
    )

    is_default = models.BooleanField(
        default=False,
        help_text="Whether this is the default term base for its client",
    )

    class Meta:
        db_table = "term_bases"
        verbose_name = "Term Base Configuration"
        verbose_name_plural = "Term Base Configurations"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["client"],
                condition=models.Q(is_default=True),
                name="unique_default_term_base_per_client",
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

    def rebuild_dataframe_backup(self) -> int:
        """Read the uploaded file with current src/trg headers and populate
        ``dataframe_backup`` + flip ``is_processed`` to True.

        Returns the number of `{source: target}` pairs written. Raises
        ``ValueError`` if the file, headers, or columns are missing.

        Callers are responsible for catching and surfacing errors; this method
        persists the backup on success and leaves state unchanged on failure.
        """
        import os
        from pathlib import Path

        import pandas as pd

        if not self.file_path or not os.path.exists(self.file_path):
            raise ValueError(
                f"Term base {self.id} has no readable file_path; cannot rebuild backup"
            )
        if not self.src_header or not self.trg_header:
            raise ValueError(
                f"Term base {self.id} missing src_header/trg_header; cannot rebuild backup"
            )

        ext = Path(self.file_path).suffix.lower()
        if ext in (".xlsx", ".xls"):
            df = pd.read_excel(self.file_path)
        elif ext == ".csv":
            df = pd.read_csv(self.file_path)
        elif ext == ".tsv":
            df = pd.read_csv(self.file_path, sep="\t")
        else:
            raise ValueError(f"Unsupported term base file type: {ext!r}")

        if self.src_header not in df.columns or self.trg_header not in df.columns:
            raise ValueError(
                f"Columns not found in file: expected {self.src_header!r}/"
                f"{self.trg_header!r}, got {df.columns.tolist()}"
            )

        pairs = []
        for _, row in df.iterrows():
            source = str(row[self.src_header]).strip() if pd.notna(row[self.src_header]) else ""
            target = str(row[self.trg_header]).strip() if pd.notna(row[self.trg_header]) else ""
            if source and target and source.lower() != "nan" and target.lower() != "nan":
                pairs.append({source: target})

        self.dataframe_backup = pairs
        self.is_processed = True
        self.processing_error = None
        self.save(update_fields=["dataframe_backup", "is_processed", "processing_error", "updated_at"])
        logger.info("Rebuilt dataframe_backup for TB %s: %d pairs", self.id, len(pairs))
        return len(pairs)


class TermBaseEntry(models.Model):
    """Individual term base entries stored in database for fast access"""

    term_base = models.ForeignKey(
        TermBaseConfig,
        on_delete=models.CASCADE,
        related_name="entries",
        help_text="Term base this entry belongs to",
    )

    # Term information
    source_term = models.CharField(max_length=500, help_text="Source language term")
    target_term = models.CharField(max_length=500, help_text="Target language term")
    context = models.TextField(blank=True, help_text="Context or usage example")

    # Language information
    source_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="term_base_entry_source_language",
    )
    target_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="term_base_entry_target_language",
    )

    # Metadata
    segment_id = models.CharField(
        max_length=255, blank=True, help_text="Original segment ID from file"
    )
    frequency = models.IntegerField(default=1, help_text="Frequency of this term")
    priority = models.IntegerField(default=1, help_text="Priority level (1-10)")

    # Processing metadata
    is_active = models.BooleanField(
        default=True, help_text="Whether this entry is active"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "term_base_entries"
        verbose_name = "Term Base Entry"
        verbose_name_plural = "Term Base Entries"
        ordering = ["-frequency", "-priority", "source_term"]
        unique_together = [
            ["term_base", "source_term", "source_language", "target_language"]
        ]
        indexes = [
            models.Index(fields=["source_language", "target_language"]),
            models.Index(fields=["source_term"]),
            models.Index(fields=["target_term"]),
        ]

    def __str__(self):
        return f"{self.source_term} → {self.target_term} ({self.source_language}-{self.target_language})"


class JobTermBase(models.Model):
    """
    Linking table between Job and TermBase with job-specific configuration.
    One job can have one term base configuration.
    """

    job = models.OneToOneField(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="term_base_config",
        help_text="Job this term base configuration belongs to",
    )

    term_base = models.ForeignKey(
        TermBaseConfig,
        on_delete=models.SET_NULL,
        related_name="job_configurations",
        null=True,
        blank=True,
        help_text="Term base to use for this job (optional - can be None if skipping)",
    )

    # Language configuration (linked to existing languages table)
    source_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="job_term_base_source_language",
        help_text="Source language for this job",
    )

    target_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="job_term_base_target_language",
        help_text="Target language for this job",
    )

    # Metadata
    is_active = models.BooleanField(
        default=True, help_text="Whether term base processing is active for this job"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "job_term_bases"
        verbose_name = "Job Term Base Configuration"
        verbose_name_plural = "Job Term Base Configurations"
        ordering = ["-created_at"]

    def __str__(self):
        if self.term_base:
            return f"Job {self.job.id} - Term Base: {self.term_base.name}"
        else:
            return f"Job {self.job.id} - No Term Base (Skipped)"

    @property
    def has_term_base(self):
        """Check if this job has an associated term base"""
        return self.term_base is not None

    @property
    def is_processing_enabled(self):
        """Check if term base processing is enabled for this job"""
        return self.is_active and self.has_term_base


class TermBaseMatch(models.Model):
    """
    Model for storing term base matches for job segments

    This model stores matches between job segments and term base entries,
    allowing for audit trails, performance optimization, and analytics.
    """

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="term_base_matches",
        help_text="Job this match belongs to",
    )

    # Segment identification (using segment_order from the file)
    segment_order = models.IntegerField(
        help_text="Order of the segment in the job file (1-based)"
    )

    # Note: term_base_entry field removed - now using dataframe_backup directly

    # Match details
    match_score = models.FloatField(
        help_text="Confidence score of the match (0.0 to 1.0)"
    )

    matched_source = models.TextField(help_text="Source text that was matched")

    matched_target = models.TextField(help_text="Target text that was matched")

    # Match context
    match_type = models.CharField(
        max_length=50,
        choices=[
            ("exact", "Exact Match"),
            ("fuzzy", "Fuzzy Match"),
            ("partial", "Partial Match"),
            ("context", "Context Match"),
        ],
        default="fuzzy",
        help_text="Type of match found",
    )

    # Audit fields
    created_at = models.DateTimeField(
        auto_now_add=True, help_text="When this match was created"
    )

    updated_at = models.DateTimeField(
        auto_now=True, help_text="When this match was last updated"
    )

    # Soft delete for audit purposes
    is_deleted = models.BooleanField(
        default=False, help_text="Soft delete flag for audit purposes"
    )

    # Performance optimization
    class Meta:
        db_table = "term_base_matches"
        verbose_name = "Term Base Match"
        verbose_name_plural = "Term Base Matches"
        indexes = [
            models.Index(fields=["job", "segment_order"]),
            models.Index(fields=["match_score"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["is_deleted"]),
        ]
        unique_together = [
            ("job", "segment_order", "matched_source", "matched_target"),
        ]
        ordering = ["job", "segment_order", "-match_score"]

    def __str__(self):
        return f"Job {self.job_id} - Segment {self.segment_order} - {self.matched_source} -> {self.matched_target} ({self.match_score})"

    @property
    def match_percentage(self):
        """Return match score as percentage"""
        return round(self.match_score * 100, 2)

    @classmethod
    def cleanup_old_matches(cls, days_old=30):
        """
        Clean up old term base matches to manage storage

        Args:
            days_old: Number of days after which to mark matches as deleted
        """
        from django.utils import timezone
        from datetime import timedelta

        cutoff_date = timezone.now() - timedelta(days=days_old)

        # Mark old matches from completed jobs as deleted
        old_matches = cls.objects.filter(
            job__status__in=["completed", "cancelled"],
            created_at__lt=cutoff_date,
            is_deleted=False,
        )

        count = old_matches.update(is_deleted=True)
        logger.info(f"Marked {count} old term base matches as deleted")

        return count
