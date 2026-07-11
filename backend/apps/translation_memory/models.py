"""
Translation Memory ("References") models.

A TM is a Client-scoped bilingual archive (source + edited_target). At job
creation time the user can optionally attach a TM with a matching language
pair; during AI processing it is used in two ways:

1. Pre-AI: the rows whose source appears in the file are injected into the
   AI prompt as a "translate consistently with these examples" context.
2. Post-AI: any AI error on a segment whose ``(source, target)`` exact-matches
   a TM ``(source, edited_target)`` row gets soft-flagged as TM-suppressed
   on ``AIProcessingResult`` (the suppression flag + audit FK live there).

Mirrors the shape of ``TermBaseConfig`` / ``JobTermBase`` (see
``apps/term_base/models.py``) so the upload UX, language-pair scoping, and
job linkage feel consistent. The one structural deviation is
``TranslationMemoryEntry``: TM files can be 100k+ rows, so entries live in
a dedicated table with an indexed ``source_normalized`` column for fast
``IN (...)`` lookups, rather than a JSON blob like TermBase.
"""

import logging

from django.contrib.auth import get_user_model
from django.db import models
from django.db.models import Q

from apps.common.identifiers import assign_uuid_if_missing

logger = logging.getLogger(__name__)

User = get_user_model()


class TranslationMemoryConfig(models.Model):
    """Client-scoped Translation Memory resource (one row per uploaded TM file)."""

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
        related_name="translation_memory_creator",
        null=True,
        blank=True,
    )
    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="translation_memories",
        help_text="Client this translation memory belongs to",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    source_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="translation_memory_source_language",
        null=True,
        blank=True,
    )
    target_language = models.ForeignKey(
        "languages.Language",
        on_delete=models.CASCADE,
        related_name="translation_memory_target_language",
        null=True,
        blank=True,
    )

    # File storage (mirrors TermBaseConfig)
    file_path = models.CharField(
        max_length=500,
        null=True,
        blank=True,
        help_text="Path to the uploaded TM file on disk",
    )
    file_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Original filename of the uploaded TM file",
    )

    # User-picked columns (set during phase 2 of upload)
    src_header = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Column header in the TM file mapped to 'source'",
    )
    trg_header = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Column header in the TM file mapped to 'edited_target'",
    )

    # Processing state
    is_processed = models.BooleanField(
        default=False,
        help_text="True once column selection completed and entries are loaded",
    )
    processing_error = models.TextField(
        null=True, blank=True, help_text="Error message if processing failed"
    )
    entries_count = models.PositiveIntegerField(
        default=0, help_text="Number of TranslationMemoryEntry rows for this config"
    )

    # Default-for-scope. At most one row per (client, source_language,
    # target_language) tuple may have is_default=True among non-deleted rows.
    # Job-creation wizard uses this to pre-select a TM matching the language
    # pair so PMs don't have to pick it every time.
    is_default = models.BooleanField(
        default=False,
        db_index=True,
        help_text=(
            "If True, this TM is pre-selected in the job-creation wizard "
            "for jobs matching (client, source_language, target_language). "
            "At most one default per scope; setting True transparently "
            "unsets the previous default in the same scope."
        ),
    )

    # Soft delete
    is_deleted = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "translation_memories"
        verbose_name = "Translation Memory Configuration"
        verbose_name_plural = "Translation Memory Configurations"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["client", "source_language", "target_language"]),
            models.Index(fields=["is_deleted"]),
        ]
        constraints = [
            # Partial unique index — only enforced on rows where is_default=True
            # AND is_deleted=False. Lets us flip defaults safely (un-mark old,
            # mark new) and ignore soft-deleted rows that might still have the
            # flag set from history.
            models.UniqueConstraint(
                fields=["client", "source_language", "target_language"],
                condition=Q(is_default=True, is_deleted=False),
                name="tm_one_default_per_scope",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)


class TranslationMemoryEntry(models.Model):
    """One source / edited_target pair from a TM file.

    ``source_normalized`` and ``edited_target_normalized`` hold trimmed
    text used for exact-match lookups (whitespace-trimmed, case-sensitive).
    The ``_raw`` columns preserve the original text for display / audit.
    """

    config = models.ForeignKey(
        TranslationMemoryConfig,
        on_delete=models.CASCADE,
        related_name="entries",
    )
    source_normalized = models.TextField(db_index=True)
    edited_target_normalized = models.TextField()
    source_raw = models.TextField()
    edited_target_raw = models.TextField()

    class Meta:
        db_table = "translation_memory_entries"
        verbose_name = "Translation Memory Entry"
        verbose_name_plural = "Translation Memory Entries"
        indexes = [
            models.Index(fields=["config", "source_normalized"]),
        ]

    def __str__(self):
        return f"{self.source_raw[:40]} → {self.edited_target_raw[:40]}"


class JobTranslationMemory(models.Model):
    """One-to-one linkage between a Job and a TranslationMemoryConfig.

    Mirrors ``JobTermBase`` / ``JobStyleGuide``. Created at job-create time
    when the user attaches a TM via the wizard; lets the TM be turned on/off
    per-job without unlinking from the underlying config.
    """

    job = models.OneToOneField(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="job_translation_memory",
    )
    config = models.ForeignKey(
        TranslationMemoryConfig,
        on_delete=models.SET_NULL,
        related_name="job_configurations",
        null=True,
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "job_translation_memories"
        verbose_name = "Job Translation Memory Configuration"
        verbose_name_plural = "Job Translation Memory Configurations"
        ordering = ["-created_at"]

    def __str__(self):
        if self.config:
            return f"Job {self.job_id} – TM: {self.config.name}"
        return f"Job {self.job_id} – No TM"

    @property
    def has_translation_memory(self) -> bool:
        return self.config is not None and not self.config.is_deleted

    @property
    def is_processing_enabled(self) -> bool:
        return self.is_active and self.has_translation_memory
