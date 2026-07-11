import uuid
from pathlib import Path

from celery.result import AsyncResult
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.common.identifiers import assign_slug_if_missing, assign_uuid_if_missing
from apps.common.managers import AllObjectsManager, SoftDeleteManager
from apps.documents.models import Document
from apps.languages.models import Language
from apps.projects.models import Project

# LQASegment and QueueService imported locally to avoid circular import

User = get_user_model()


class Prompt(models.Model):
    """
    Model to store system prompts and user prompts in the database
    """

    PROMPT_TYPES = [
        ("system", "System Prompt"),
        ("user", "User Prompt"),
    ]

    PROMPT_CATEGORIES = [
        ("lqa", "LQA Processing"),
        ("style_guide", "Style Guide"),
        ("term_base", "Term Base"),
        ("general", "General"),
    ]

    name = models.CharField(
        max_length=255,
        unique=True,
        help_text="Unique name for the prompt (e.g., system_sg_summary, user_agent_1)",
    )

    title = models.CharField(
        max_length=255, help_text="Human-readable title for the prompt"
    )

    prompt_type = models.CharField(
        max_length=20,
        choices=PROMPT_TYPES,
        default="system",
        help_text="Type of prompt (system or user)",
    )

    category = models.CharField(
        max_length=20,
        choices=PROMPT_CATEGORIES,
        default="general",
        help_text="Category of the prompt",
    )

    content = models.TextField(
        help_text="The actual prompt content (supports markdown formatting)"
    )

    description = models.TextField(
        blank=True, null=True, help_text="Description of what this prompt does"
    )

    is_active = models.BooleanField(
        default=True, help_text="Whether this prompt is active and can be used"
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_prompts",
        help_text="User who created this prompt",
    )

    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_prompts",
        help_text="User who last updated this prompt",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Soft delete fields
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    # Managers
    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        db_table = "lqa_prompts"
        verbose_name = "Prompt"
        verbose_name_plural = "Prompts"
        ordering = ["category", "name"]
        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["prompt_type"]),
            models.Index(fields=["category"]),
            models.Index(fields=["is_active"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_prompt_type_display()})"

    def save(self, *args, **kwargs):
        # Auto-increment version when content changes (if version field exists)
        if hasattr(self, "version") and self.pk:
            old_instance = Prompt.objects.get(pk=self.pk)
            if old_instance.content != self.content:
                self.version += 1
        super().save(*args, **kwargs)

    def get_formatted_content(self):
        """Get the content with any markdown formatting applied"""
        return self.content

    def get_content_for_ai(self):
        """Get the content formatted for AI processing"""
        return self.content.strip()


class PromptHistory(models.Model):
    """
    Model to track changes to prompts for version control
    """

    prompt = models.ForeignKey(
        Prompt,
        on_delete=models.CASCADE,
        related_name="history",
        help_text="The prompt this history entry belongs to",
    )

    version = models.PositiveIntegerField(help_text="Version number of this prompt")

    content = models.TextField(help_text="The prompt content at this version")

    changed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="prompt_changes",
        help_text="User who made this change",
    )

    change_reason = models.CharField(
        max_length=500, blank=True, null=True, help_text="Reason for the change"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lqa_prompt_history"
        verbose_name = "Prompt History"
        verbose_name_plural = "Prompt History"
        ordering = ["-created_at"]
        unique_together = ["prompt", "version"]

    def __str__(self):
        return f"{self.prompt.name} v{self.version}"


class LQAConfiguration(models.Model):
    """Configuration for LQA pipeline"""

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    # Language settings
    source_language = models.ForeignKey(
        Language, on_delete=models.CASCADE, related_name="lqa_source_configs"
    )
    target_language = models.ForeignKey(
        Language, on_delete=models.CASCADE, related_name="lqa_target_configs"
    )

    # Agent 1 configuration (Initial LQA)
    agent1_model = models.CharField(max_length=100, help_text="LLM model for Agent 1")
    agent1_temperature = models.FloatField(default=1.0)
    agent1_batch_size = models.IntegerField(default=50)
    agent1_system_prompt = models.TextField(blank=True)
    agent1_user_prompt = models.TextField(blank=True)

    # Agent 2 configuration (Reviewer)
    agent2_model = models.CharField(max_length=100, help_text="LLM model for Agent 2")
    agent2_temperature = models.FloatField(default=1.0)
    agent2_batch_size = models.IntegerField(default=50)
    agent2_system_prompt = models.TextField(blank=True)
    agent2_user_prompt = models.TextField(blank=True)

    # Term base settings
    termbase_enabled = models.BooleanField(default=True)
    termbase_threshold = models.IntegerField(
        default=85, help_text="Fuzzy match threshold (0-100)"
    )
    termbase_min_length = models.IntegerField(
        default=5, help_text="Minimum term length for fuzzy matching"
    )

    # Style guide
    style_guide_enabled = models.BooleanField(default=True)
    style_guide_content = models.TextField(blank=True)

    # Filter settings
    exclude_locked = models.BooleanField(default=True)
    exclude_100_percent = models.BooleanField(default=True)
    exclude_repetitions = models.BooleanField(default=True)

    # Processing settings
    wait_seconds = models.IntegerField(
        default=10, help_text="Wait time between batches"
    )

    # Metadata
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lqa_configurations_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lqa_configurations"
        verbose_name = "LQA Configuration"
        verbose_name_plural = "LQA Configurations"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class LQAFileProcessing(models.Model):
    """File processing information for LQA jobs"""

    job = models.OneToOneField(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="file_processing",
        help_text="Job this file processing belongs to",
    )

    # File information
    original_file = models.ForeignKey(
        Document,
        on_delete=models.SET_NULL,
        related_name="lqa_file_processing",
        null=True,
        blank=True,
        help_text="Original uploaded translation file",
    )
    processed_file = models.ForeignKey(
        Document,
        on_delete=models.SET_NULL,
        related_name="lqa_processed_files",
        null=True,
        blank=True,
        help_text="Processed file for the job",
    )

    # File type and parsing configuration
    file_type = models.CharField(
        max_length=20,
        choices=[
            ("xlsx", "Excel"),
            ("xls", "Excel Legacy"),
            ("csv", "CSV"),
            ("mqxliff", "memoQ XLIFF"),
            ("sdlxliff", "SDL XLIFF"),
            ("mxliff", "Memsource XLIFF"),
            ("txt", "Text"),
        ],
        null=True,
        blank=True,
        help_text="Type of uploaded file",
    )

    # Parsing configuration
    src_column = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Source column name for Excel/CSV files",
    )
    trg_column = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Target column name for Excel/CSV files",
    )
    include_hidden_rows = models.BooleanField(
        default=False, help_text="Whether to include hidden rows in Excel files"
    )
    sheet_name = models.CharField(
        max_length=255, null=True, blank=True, help_text="Sheet name for Excel files"
    )

    # Processing status
    is_parsed = models.BooleanField(
        default=False, help_text="Whether the file has been parsed into segments"
    )
    parsing_status = models.CharField(
        max_length=20,
        choices=[
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("completed", "Completed"),
            ("error", "Error"),
        ],
        default="pending",
        help_text="Status of file parsing",
    )
    parsing_error = models.TextField(
        blank=True, help_text="Error message if parsing failed"
    )

    # Segment counts
    total_segments = models.IntegerField(
        default=0, help_text="Total number of segments parsed"
    )
    processed_segments = models.IntegerField(
        default=0, help_text="Number of segments processed"
    )

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lqa_file_processing"
        verbose_name = "LQA File Processing"
        verbose_name_plural = "LQA File Processing"

    def __str__(self):
        return f"File Processing for Job: {self.job.name}"


class LQASession(models.Model):
    """A complete LQA processing session"""

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
    ]

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    # Configuration and relationships
    configuration = models.ForeignKey(
        LQAConfiguration,
        on_delete=models.CASCADE,
        related_name="sessions",
        null=True,
        blank=True,
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="lqa_sessions"
    )
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="lqa_sessions",
        null=True,
        blank=True,
    )

    # File information
    input_file = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="lqa_input_sessions",
        null=True,
        blank=True,
    )
    output_file = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="lqa_output_sessions",
        null=True,
        blank=True,
    )
    scorecard_file = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="lqa_scorecard_sessions",
        null=True,
        blank=True,
    )

    # Processing status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    current_step = models.CharField(max_length=50, default="initialized")
    progress_percentage = models.IntegerField(default=0)

    # Results summary
    total_segments = models.IntegerField(default=0)
    processed_segments = models.IntegerField(default=0)
    segments_with_errors = models.IntegerField(default=0)
    accepted_segments = models.IntegerField(default=0)
    edited_segments = models.IntegerField(default=0)
    rejected_segments = models.IntegerField(default=0)

    # Timing
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    # Metadata
    created_by = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="lqa_sessions_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lqa_sessions"
        verbose_name = "LQA Session"
        verbose_name_plural = "LQA Sessions"
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class LQASegment(models.Model):
    """Individual translation segment for LQA processing"""

    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="segments",
        help_text="Job this segment belongs to",
    )
    session = models.ForeignKey(
        LQASession,
        on_delete=models.CASCADE,
        related_name="segments",
        null=True,
        blank=True,
    )

    # Segment identification
    segment_id = models.CharField(
        max_length=255, help_text="Original segment ID from file"
    )
    segment_order = models.IntegerField(help_text="Processing order")

    # Original content
    original_source = models.TextField(
        blank=True, help_text="Original source text with markup"
    )
    original_target = models.TextField(
        blank=True, help_text="Original target text with markup"
    )

    # Simplified content (for LLM processing)
    source_text = models.TextField(help_text="Source language text")
    target_text = models.TextField(help_text="Target language text")

    # Tag mapping (JSON field for lossless round-trip)
    source_tag_map = models.JSONField(
        default=list, blank=True, help_text="Source text tag mapping"
    )
    target_tag_map = models.JSONField(
        default=list, blank=True, help_text="Target text tag mapping"
    )

    # File-specific metadata
    locked_status = models.CharField(
        max_length=50, blank=True, help_text="Locked status from file"
    )
    tm_percent = models.FloatField(
        null=True, blank=True, help_text="Translation memory match percentage"
    )

    # Term base matches
    termbase_matches = models.JSONField(default=list, blank=True)

    # Processing status
    is_processed = models.BooleanField(
        default=False, help_text="Whether this segment has been processed"
    )
    processing_status = models.CharField(
        max_length=20,
        choices=[
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("completed", "Completed"),
            ("error", "Error"),
        ],
        default="pending",
        help_text="Processing status of this segment",
    )

    # Timing
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lqa_segments"
        verbose_name = "LQA Segment"
        verbose_name_plural = "LQA Segments"
        ordering = ["segment_order"]
        indexes = [
            models.Index(fields=["job", "segment_order"]),
            models.Index(fields=["session", "segment_order"]),
            models.Index(fields=["processing_status"]),
        ]

    def __str__(self):
        return f"Segment {self.segment_id} (Job: {self.job.name})"


class LQAAIResult(models.Model):
    """AI processing results for individual segments"""

    segment = models.ForeignKey(
        LQASegment, on_delete=models.CASCADE, related_name="ai_results"
    )

    # Agent identification
    agent_type = models.CharField(
        max_length=20,
        choices=[
            ("agent1", "Agent 1 (Initial LQA)"),
            ("agent2", "Agent 2 (Review)"),
        ],
        help_text="Which AI agent processed this segment",
    )

    # AI processing results
    edited_target = models.TextField(blank=True, help_text="AI-edited target text")
    rationale = models.TextField(blank=True, help_text="AI reasoning for changes")

    # Error detection
    error_1_category = models.CharField(max_length=100, blank=True)
    error_1_severity = models.CharField(max_length=50, blank=True)
    error_1_description = models.TextField(blank=True)

    error_2_category = models.CharField(max_length=100, blank=True)
    error_2_severity = models.CharField(max_length=50, blank=True)
    error_2_description = models.TextField(blank=True)

    error_3_category = models.CharField(max_length=100, blank=True)
    error_3_severity = models.CharField(max_length=50, blank=True)
    error_3_description = models.TextField(blank=True)

    # Processing metadata
    model_used = models.CharField(
        max_length=100, blank=True, help_text="AI model used for processing"
    )
    processing_time = models.FloatField(
        null=True, blank=True, help_text="Processing time in seconds"
    )
    tokens_used = models.IntegerField(
        null=True, blank=True, help_text="Number of tokens used"
    )

    # Status
    is_accepted = models.BooleanField(
        default=False, help_text="Whether this result was accepted by user"
    )
    is_rejected = models.BooleanField(
        default=False, help_text="Whether this result was rejected by user"
    )
    user_notes = models.TextField(blank=True, help_text="User notes on this result")

    # Timing
    processed_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "lqa_ai_results"
        verbose_name = "LQA AI Result"
        verbose_name_plural = "LQA AI Results"
        ordering = ["-processed_at"]
        unique_together = ["segment", "agent_type"]

    def __str__(self):
        return f"AI Result for Segment {self.segment.segment_id} ({self.agent_type})"


class LQALog(models.Model):
    """Processing logs for LQA sessions"""

    LOG_LEVELS = [
        ("DEBUG", "Debug"),
        ("INFO", "Info"),
        ("WARNING", "Warning"),
        ("ERROR", "Error"),
        ("CRITICAL", "Critical"),
    ]

    session = models.ForeignKey(
        LQASession, on_delete=models.CASCADE, related_name="logs"
    )
    level = models.CharField(max_length=10, choices=LOG_LEVELS)
    message = models.TextField()
    step = models.CharField(max_length=50, blank=True)
    details = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lqa_logs"
        verbose_name = "LQA Log"
        verbose_name_plural = "LQA Logs"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.level}: {self.message[:50]}..."


class LQATermMatch(models.Model):
    """Individual term base match for a segment"""

    segment = models.ForeignKey(
        LQASegment, on_delete=models.CASCADE, related_name="term_matches"
    )

    # Match details
    source_term = models.CharField(max_length=500)
    target_term = models.CharField(max_length=500)
    match_score = models.IntegerField(help_text="Match score (0-100)")
    match_type = models.CharField(
        max_length=20,
        choices=[
            ("exact", "Exact Match"),
            ("fuzzy", "Fuzzy Match"),
        ],
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lqa_term_matches"
        verbose_name = "LQA Term Match"
        verbose_name_plural = "LQA Term Matches"
        unique_together = ["segment", "source_term", "target_term"]

    def __str__(self):
        return f"{self.source_term} -> {self.target_term} ({self.match_score}%)"


class LQATranslationFileUpload(models.Model):
    """Model for tracking translation file uploads with progress and background processing"""

    STATUS_CHOICES = [
        ("uploading", "Uploading"),
        ("uploaded", "Uploaded"),
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
    ]

    # File information
    original_filename = models.CharField(max_length=255, help_text="Original filename")
    file_type = models.CharField(
        max_length=20,
        choices=[
            ("mqxliff", "memoQ XLIFF"),
            ("mxliff", "Memsource XLIFF"),
            ("sdlxliff", "SDL XLIFF"),
            ("xlsx", "Excel"),
            ("csv", "CSV"),
            ("tsv", "TSV"),
        ],
        help_text="Type of uploaded translation file",
    )

    # Upload progress
    upload_progress = models.IntegerField(
        default=0, help_text="Upload progress percentage (0-100)"
    )
    upload_status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="uploading"
    )

    # File storage
    uploaded_file = models.ForeignKey(
        Document,
        on_delete=models.SET_NULL,
        related_name="lqa_translation_uploads",
        null=True,
        blank=True,
        help_text="Uploaded translation file document",
    )

    # Processing information
    processing_task_id = models.CharField(
        max_length=255, blank=True, help_text="Celery task ID for background processing"
    )
    processing_progress = models.IntegerField(
        default=0, help_text="Processing progress percentage (0-100)"
    )
    processing_error = models.TextField(
        blank=True, help_text="Error message if processing failed"
    )

    # File metadata (extracted without full parsing)
    file_metadata = models.JSONField(
        default=dict, help_text="Translation file metadata and headers"
    )
    parsed_headers = models.JSONField(
        default=dict, help_text="Parsed headers for frontend display"
    )

    # Relationships
    created_by = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="lqa_translation_uploads"
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="lqa_translation_uploads"
    )
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="lqa_translation_uploads",
        null=True,
        blank=True,
    )

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "lqa_translation_file_uploads"
        verbose_name = "LQA Translation File Upload"
        verbose_name_plural = "LQA Translation File Uploads"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.original_filename} ({self.get_upload_status_display()})"

    @property
    def is_upload_complete(self):
        """Check if upload is complete"""
        return self.upload_status in ["uploaded", "processing", "completed"]

    @property
    def is_processing_complete(self):
        """Check if processing is complete"""
        return self.upload_status == "completed"

    @property
    def can_start_processing(self):
        """Check if processing can start"""
        return self.upload_status == "uploaded" and self.uploaded_file is not None


class FileUploadGroup(models.Model):
    """Groups N files uploaded together via the v2 bulk endpoint."""

    PARSE_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("partial", "Partial"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="file_upload_groups"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    total_files = models.PositiveIntegerField(default=0)
    parse_status = models.CharField(
        max_length=16, choices=PARSE_STATUS_CHOICES, default="pending"
    )

    class Meta:
        db_table = "file_upload_groups"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Group {self.id} ({self.total_files} files)"


class FileUpload(models.Model):
    """Model for simplified file upload workflow"""

    PARSE_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("validated", "Validated"),
        ("parsed", "Parsed"),
        ("failed", "Failed"),
    ]

    uuid = models.CharField(
        max_length=8,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
        editable=False,
        help_text="Opaque 8-char base62 public identifier (auto-generated).",
    )
    slug = models.SlugField(
        max_length=120,
        unique=True,
        null=True,
        blank=True,
        help_text="Human-readable URL-safe slug ({file_name}-{uuid}).",
    )
    file_name = models.CharField(max_length=255, help_text="Original filename")
    file_source = models.FileField(upload_to="file_uploads/", help_text="Uploaded file")

    include_hidden_rows = models.BooleanField(
        default=False, help_text="Include hidden rows in processing"
    )
    include_repetition = models.BooleanField(
        default=False, help_text="Include repetition in processing"
    )

    headers = models.JSONField(default=dict, help_text="Extracted headers from file")

    processing_task_id = models.CharField(
        max_length=255, blank=True, help_text="Celery task ID for background processing"
    )

    upload_group = models.ForeignKey(
        FileUploadGroup,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="files",
        help_text="Set when the file was uploaded via the v2 bulk endpoint",
    )
    parse_status = models.CharField(
        max_length=16,
        choices=PARSE_STATUS_CHOICES,
        default="pending",
        help_text="v2: validated = extension+magic ok; parsed = full parse ok",
    )

    created_by = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="file_uploads"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    archived_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Set when this row was superseded (e.g. merged into another). "
                  "Null = active. List endpoints filter on this.",
    )
    merged_into = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="merge_sources",
        help_text="When this FileUpload was a source in a merge, points to the merged result.",
    )

    class Meta:
        db_table = "file_uploads"
        verbose_name = "File Upload"
        verbose_name_plural = "File Uploads"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.file_name} (ID: {self.id})"

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        assign_slug_if_missing(self, self.file_name)
        super().save(*args, **kwargs)

    @property
    def file_type(self):
        """Get file type from extension"""
        return Path(self.file_name).suffix.lower()

    @property
    def is_excel_file(self):
        """Check if file is Excel format"""
        return self.file_type in [".xlsx", ".xls"]

    @property
    def is_csv_file(self):
        """Check if file is CSV format"""
        return self.file_type in [".csv", ".tsv"]

    @property
    def is_xliff_file(self):
        """Check if file is XLIFF format"""
        return self.file_type in [".mqxliff", ".mxliff", ".sdlxliff", ".xliff", ".xlf", ".xtmxliff"]


class AIProcessingResult(models.Model):
    """
    Model for storing AI processing results from the second AI pass (review/correction)
    """

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="ai_processing_results",
        help_text="Job this AI result belongs to",
    )

    # Segment identification
    segment_order = models.IntegerField(
        help_text="Order of the segment in the job file (1-based)"
    )

    # AI configuration used
    ai_provider = models.ForeignKey(
        "ai_providers.AIProvider",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_processing_results",
        help_text="AI provider used for processing",
    )

    ai_model_name = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="AI model name used for processing (e.g., 'gpt-4', 'claude-opus-4.5')",
    )

    # Processing status
    processing_status = models.CharField(
        max_length=50,
        choices=[
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("completed", "Completed"),
            ("failed", "Failed"),
        ],
        default="pending",
        help_text="Status of AI processing for this segment",
    )

    # Original segment data
    original_source = models.TextField(
        null=True, blank=True, help_text="Original source text from the segment"
    )

    original_target = models.TextField(
        null=True, blank=True, help_text="Original target text from the segment"
    )

    # AI Response Data (from second AI pass)
    lqa_status = models.CharField(
        max_length=50,
        choices=[
            ("Accepted", "Accepted"),
            ("Edited", "Edited"),
            ("Rejected", "Rejected"),
        ],
        null=True,
        blank=True,
        help_text="LQA status from AI review",
    )

    edited_target = models.TextField(
        null=True, blank=True, help_text="Edited target text from AI"
    )

    rationale = models.TextField(
        null=True, blank=True, help_text="AI rationale for changes (deprecated - use rationale_1, rationale_2, rationale_3)"
    )

    # Error details (up to 3 errors as per MosAIQ-LQA structure)
    error_1_category = models.CharField(
        max_length=100, null=True, blank=True, help_text="First error category"
    )

    error_1_severity = models.CharField(
        max_length=50, null=True, blank=True, help_text="First error severity"
    )

    rationale_1 = models.TextField(
        null=True, blank=True, help_text="AI rationale for first error"
    )

    error_2_category = models.CharField(
        max_length=100, null=True, blank=True, help_text="Second error category"
    )

    error_2_severity = models.CharField(
        max_length=50, null=True, blank=True, help_text="Second error severity"
    )

    rationale_2 = models.TextField(
        null=True, blank=True, help_text="AI rationale for second error"
    )

    error_3_category = models.CharField(
        max_length=100, null=True, blank=True, help_text="Third error category"
    )

    error_3_severity = models.CharField(
        max_length=50, null=True, blank=True, help_text="Third error severity"
    )

    rationale_3 = models.TextField(
        null=True, blank=True, help_text="AI rationale for third error"
    )

    # Translation Memory suppression flags (per error slot).
    # Set by ``TMSuppressionService.apply_to_job`` after AI completes when the
    # segment's (source, target) exact-matches a TM (source, edited_target) row.
    # When True, the error is hidden from downstream stages and excluded from
    # the error-count that drives "skip all stages if 0 errors" in
    # StageCompletionService.complete_ai_processing_stage.
    error_1_is_tm_suppressed = models.BooleanField(default=False, db_index=True)
    error_1_suppressed_by_tm = models.ForeignKey(
        "translation_memory.TranslationMemoryEntry",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="TM entry that caused suppression of error_1 (audit trail)",
    )
    error_1_tm_suppressed_at = models.DateTimeField(null=True, blank=True)

    error_2_is_tm_suppressed = models.BooleanField(default=False, db_index=True)
    error_2_suppressed_by_tm = models.ForeignKey(
        "translation_memory.TranslationMemoryEntry",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    error_2_tm_suppressed_at = models.DateTimeField(null=True, blank=True)

    error_3_is_tm_suppressed = models.BooleanField(default=False, db_index=True)
    error_3_suppressed_by_tm = models.ForeignKey(
        "translation_memory.TranslationMemoryEntry",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    error_3_tm_suppressed_at = models.DateTimeField(null=True, blank=True)

    # Error handling
    feedback_error = models.TextField(
        null=True, blank=True, help_text="Error message if AI processing failed"
    )

    # Audit fields
    created_at = models.DateTimeField(
        auto_now_add=True, help_text="When this AI result was created"
    )

    updated_at = models.DateTimeField(
        auto_now=True, help_text="When this AI result was last updated"
    )

    # Soft delete for audit purposes
    is_deleted = models.BooleanField(
        default=False, help_text="Soft delete flag for audit purposes"
    )

    # Denormalized convenience flag — True if any of the three error_*_category
    # slots is non-empty. Kept in sync by save() and by explicit assignment in
    # bulk-write paths (AIProcessingService._save_pipeline_results,
    # _ensure_all_segments_have_results, and the
    # backfill_clean_ai_results command). Indexed so vendor-side filters like
    # WHERE has_error = true can hit an index instead of scanning the row.
    has_error = models.BooleanField(
        default=False,
        db_index=True,
        help_text=(
            "Derived: True if any error_*_category slot is non-empty. "
            "Kept in sync by save() and by explicit assignment in bulk paths."
        ),
    )

    # Where the error came from. Derived from has_error at save time:
    #   "ai" — AI flagged this segment
    #   ""  — no error (clean segment)
    # Manual / human-authored errors live on the downstream review models
    # (FirstReview / Reviewer2 / Arbitrator), each carrying its own
    # ``error_source = "manual"`` when the reviewer overrode the AI's verdict.
    AI_ERROR_SOURCE_CHOICES = [("ai", "AI"), ("", "None")]
    error_source = models.CharField(
        max_length=10,
        default="",
        blank=True,
        choices=AI_ERROR_SOURCE_CHOICES,
        db_index=True,
        help_text=(
            "Origin of the error on this AI row: 'ai' if has_error else ''. "
            "Manual reviewer overrides are tracked on the review models."
        ),
    )

    class Meta:
        db_table = "ai_processing_results"
        verbose_name = "AI Processing Result"
        verbose_name_plural = "AI Processing Results"
        indexes = [
            models.Index(fields=["job", "segment_order"]),
            models.Index(fields=["job", "processing_status"]),
            models.Index(fields=["ai_provider", "ai_model_name"]),
            models.Index(fields=["lqa_status"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["job", "has_error"]),
            models.Index(fields=["job", "error_source"]),
        ]
        unique_together = [
            ("job", "segment_order"),
        ]
        ordering = ["job", "segment_order"]

    def __str__(self):
        return f"Job {self.job_id} - Segment {self.segment_order} - {self.lqa_status or 'Pending'}"

    def _compute_has_error(self):
        """Return True if any of the three error_*_category slots is set."""
        return bool(
            self.error_1_category or self.error_2_category or self.error_3_category
        )

    def save(self, *args, **kwargs):
        # Always keep ``has_error`` and ``error_source`` consistent with the
        # three category slots for any save() path. Bulk-create paths must
        # set both explicitly because Django skips ``save()`` for
        # ``bulk_create``.
        self.has_error = self._compute_has_error()
        self.error_source = "ai" if self.has_error else ""
        super().save(*args, **kwargs)

    @property
    def has_errors(self):
        """Check if this segment has any errors"""
        return any(
            [self.error_1_category, self.error_2_category, self.error_3_category]
        )

    @property
    def error_count(self):
        """Count the number of errors"""
        count = 0
        if self.error_1_category:
            count += 1
        if self.error_2_category:
            count += 1
        if self.error_3_category:
            count += 1
        return count


class AIProcessingJob(models.Model):
    """
    Model for tracking AI processing jobs and their progress
    """

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="ai_processing_jobs",
        help_text="Job this AI processing belongs to",
    )

    # Processing phase
    ai_pass = models.IntegerField(
        choices=[(1, "First Pass"), (2, "Second Pass")],
        help_text="AI processing pass (1 or 2)",
    )

    # Processing status
    status = models.CharField(
        max_length=50,
        choices=[
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("completed", "Completed"),
            ("failed", "Failed"),
        ],
        default="pending",
        help_text="Status of AI processing",
    )

    # Progress tracking
    total_segments = models.IntegerField(
        default=0, help_text="Total number of segments to process"
    )

    processed_segments = models.IntegerField(
        default=0, help_text="Number of segments processed so far"
    )

    successful_segments = models.IntegerField(
        default=0, help_text="Number of segments processed successfully"
    )

    failed_segments = models.IntegerField(
        default=0, help_text="Number of segments that failed processing"
    )

    # AI configuration used
    ai_provider = models.ForeignKey(
        "ai_providers.AIProvider",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_processing_jobs",
        help_text="AI provider used for this processing pass",
    )

    ai_model_name = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="AI model name used for this processing pass (e.g., 'gpt-4', 'claude-opus-4.5')",
    )

    # Error handling
    error_message = models.TextField(
        null=True, blank=True, help_text="Error message if processing failed"
    )

    retry_count = models.IntegerField(
        default=0, help_text="Number of retry attempts made"
    )

    max_retries = models.IntegerField(
        default=3, help_text="Maximum number of retry attempts"
    )

    # Timing
    started_at = models.DateTimeField(
        null=True, blank=True, help_text="When processing started"
    )

    completed_at = models.DateTimeField(
        null=True, blank=True, help_text="When processing completed"
    )

    # Audit fields
    created_at = models.DateTimeField(
        auto_now_add=True, help_text="When this AI processing job was created"
    )

    updated_at = models.DateTimeField(
        auto_now=True, help_text="When this AI processing job was last updated"
    )

    class Meta:
        db_table = "ai_processing_jobs"
        verbose_name = "AI Processing Job"
        verbose_name_plural = "AI Processing Jobs"
        indexes = [
            models.Index(fields=["job", "ai_pass"]),
            models.Index(fields=["status"]),
            models.Index(fields=["created_at"]),
        ]
        unique_together = [
            ("job", "ai_pass"),
        ]
        ordering = ["job", "ai_pass"]

    def __str__(self):
        return f"Job {self.job_id} - AI Pass {self.ai_pass} - {self.status}"

    @property
    def progress_percentage(self):
        """Calculate progress percentage"""
        if self.total_segments == 0:
            return 0
        return round((self.processed_segments / self.total_segments) * 100, 2)

    @property
    def can_retry(self):
        """Check if processing can be retried"""
        return self.retry_count < self.max_retries and self.status == "failed"

    @property
    def processing_time(self):
        """Calculate processing time"""
        if not self.started_at:
            return None
        end_time = self.completed_at or timezone.now()
        return end_time - self.started_at


class FirstReview(models.Model):
    """
    Model to store first reviewer states and actions for each segment

    Tracks first reviewer decisions (accept/reject/edit) and maintains
    original AI-generated text for traceability.
    """

    REVIEW_ACTION_CHOICES = [
        ("pending", "Pending Review"),
        ("accept", "Accept"),
        ("reject", "Reject"),
        ("edit", "Edit"),
    ]

    ERROR_CATEGORY_CHOICES = [
        ("accuracy", "Accuracy"),
        ("fluency", "Fluency"),
        ("terminology", "Terminology"),
        ("style", "Style"),
        ("other", "Other"),
    ]

    SEVERITY_CHOICES = [
        ("critical", "Critical"),
        ("major", "Major"),
        ("minor", "Minor"),
    ]

    SEGMENT_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
    ]

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="first_reviews",
        help_text="Job this first review belongs to",
    )

    segment_order = models.IntegerField(help_text="Order of the segment in the job")

    # Reference to AI Processing Result
    ai_processing_result = models.ForeignKey(
        AIProcessingResult,
        on_delete=models.CASCADE,
        related_name="first_reviews",
        null=False,  # Required - review must be based on AI result
        blank=False,  # Required - review must be based on AI result
        help_text="AI processing result this review is based on",
    )

    reviewer = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="first_reviews",
        help_text="User who performed the first review",
    )

    # Reviewer action
    action = models.CharField(
        max_length=10,
        choices=REVIEW_ACTION_CHOICES,
        default="pending",
        help_text="Action taken by reviewer (accept/reject/edit)",
    )

    # Segment status
    segment_status = models.CharField(
        max_length=10,
        choices=SEGMENT_STATUS_CHOICES,
        default="pending",
        help_text="Status of the segment review (pending/completed)",
    )

    # Reviewer's edited content (if action is 'edit')
    edited_target = models.TextField(
        null=True,
        blank=True,
        help_text="Reviewer-edited target text (only if action is edit)",
    )

    rationale = models.TextField(
        null=True, blank=True, help_text="Reviewer rationale for changes (deprecated - use rationale_1, rationale_2, rationale_3)"
    )

    # Reviewer's error corrections/edits (same structure as AI errors)
    error_1_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Reviewer corrected first error category",
    )

    error_1_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Reviewer corrected first error severity",
    )

    rationale_1 = models.TextField(
        null=True, blank=True, help_text="Reviewer rationale for first error"
    )

    error_2_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Reviewer corrected second error category",
    )

    error_2_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Reviewer corrected second error severity",
    )

    rationale_2 = models.TextField(
        null=True, blank=True, help_text="Reviewer rationale for second error"
    )

    error_3_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Reviewer corrected third error category",
    )

    error_3_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Reviewer corrected third error severity",
    )

    rationale_3 = models.TextField(
        null=True, blank=True, help_text="Reviewer rationale for third error"
    )

    # Individual error actions (accept/reject/edit for each error separately)
    ERROR_ACTION_CHOICES = [
        ("pending", "Pending"),
        ("accept", "Accept"),
        ("reject", "Reject"),
        ("edit", "Edit"),
    ]

    action_1 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for first error (accept/reject)",
    )

    action_2 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for second error (accept/reject)",
    )

    action_3 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for third error (accept/reject)",
    )

    # Metadata
    reviewed_at = models.DateTimeField(
        auto_now_add=True, help_text="When the review was performed"
    )

    is_deleted = models.BooleanField(default=False, help_text="Soft delete flag")

    deleted_at = models.DateTimeField(
        null=True, blank=True, help_text="When the review state was deleted"
    )

    # Origin of the error on this review row.
    #   "manual" — the reviewer wrote at least one error_*_category in their POST
    #   ""       — no manual override; the cascaded error (if any) comes from AI
    REVIEW_ERROR_SOURCE_CHOICES = [("manual", "Manual"), ("", "None")]
    error_source = models.CharField(
        max_length=10,
        default="",
        blank=True,
        choices=REVIEW_ERROR_SOURCE_CHOICES,
        db_index=True,
        help_text=(
            "'manual' if the reviewer authored any of error_*_category on "
            "this row; otherwise empty (the cascaded error came from AI)."
        ),
    )

    class Meta:
        db_table = "first_reviews"
        verbose_name = "First Review"
        verbose_name_plural = "First Reviews"
        unique_together = ["job", "segment_order", "ai_processing_result"]
        ordering = ["job", "segment_order"]

    def __str__(self):
        return f"First Review - Job {self.job.id}, Segment {self.segment_order}"

    def save(self, *args, **kwargs):
        """Custom save method to validate data based on action and auto-set segment_status

        Segment action logic:
        - If any individual error action is set (not pending), derive segment action
        - "edit" action means the error details were modified (category, severity, rationale)
        - If ALL individual actions are 'reject', segment action = 'reject' (nothing flows to translator)
        - If any individual action is 'edit', segment action = 'edit'
        - If any individual action is 'accept' (even mixed with rejects), segment action = 'accept'
          because the accepted errors still need to flow to the translator stage
        - If edited_target is provided along with accepts, segment action = 'edit'
        - If action is set directly (legacy), use it
        """
        # Check if any individual error actions are set
        individual_actions = [self.action_1, self.action_2, self.action_3]
        non_pending_actions = [a for a in individual_actions if a and a != "pending"]

        # If individual actions exist, derive segment action from them
        if non_pending_actions:
            # Check for different action types
            has_accepted = any(a == "accept" for a in non_pending_actions)
            has_edited = any(a == "edit" for a in non_pending_actions)

            if all(a == "reject" for a in non_pending_actions):
                # If ALL errors are rejected, segment is rejected - nothing flows downstream
                self.action = "reject"
            elif has_edited:
                # If any error was edited (modified error details), mark as edit
                self.action = "edit"
            elif has_accepted:
                # At least some errors accepted (possibly mixed with rejects)
                # Segment must flow to translator for the accepted/edited errors
                if self.edited_target:
                    self.action = "edit"
                else:
                    self.action = "accept"
        
        # Auto-set segment_status based on action
        if self.action and self.action != "pending":
            self.segment_status = "completed"
        elif self.action == "pending":
            self.segment_status = "pending"

        # Origin of the error on this row.
        # Rule: "manual" only when the AI row had NO error AND the reviewer
        # introduced one here. If the AI row already flagged this segment,
        # the error stays attributed to "ai" regardless of reviewer action
        # (the reviewer is operating on the AI's pre-filled error fields).
        has_row_errors = bool(
            self.error_1_category
            or self.error_2_category
            or self.error_3_category
        )
        ai_had_error = bool(
            self.ai_processing_result and self.ai_processing_result.has_error
        )
        self.error_source = "manual" if (has_row_errors and not ai_had_error) else ""

        super().save(*args, **kwargs)

    def get_final_target_text(self):
        """Get the final target text based on action"""
        if self.action == "edit":
            return self.edited_target
        elif self.action == "accept":
            # Use AI's edited target if available, else original target
            if self.ai_processing_result:
                return (
                    self.ai_processing_result.edited_target
                    or self.ai_processing_result.original_target
                )
            return None
        elif self.action == "pending":
            # For pending reviews, return AI's edited target if available, else original target
            if self.ai_processing_result:
                return (
                    self.ai_processing_result.edited_target
                    or self.ai_processing_result.original_target
                )
            return None
        else:  # reject
            # Return original target text
            if self.ai_processing_result:
                return self.ai_processing_result.original_target
            return None

    def _ai_error_or_none(self, n: int, field: str):
        """Read ``error_{n}_{field}`` from the AI result, returning None if the
        slot is TM-suppressed.

        Centralizes the suppression check so every downstream consumer that
        reaches the AI fall-through path (R1 list, Translator, R2, Arbitrator,
        scorecard, analytics — all go through get_final_error_*) honors the
        TM-suppression flag without each having to know about it.
        """
        ai = self.ai_processing_result
        if ai is None:
            return None
        if getattr(ai, f"error_{n}_is_tm_suppressed", False):
            return None
        return getattr(ai, f"error_{n}_{field}", None)

    def get_final_error_1_category(self):
        """Get final error 1 category (reviewer's if provided, else AI's —
        unless the AI slot was TM-suppressed, in which case it's hidden)."""
        if self.error_1_category:
            return self.error_1_category
        return self._ai_error_or_none(1, "category")

    def get_final_error_1_severity(self):
        """Get final error 1 severity (reviewer's if provided, else AI's —
        unless the AI slot was TM-suppressed)."""
        if self.error_1_severity:
            return self.error_1_severity
        return self._ai_error_or_none(1, "severity")

    def get_final_error_2_category(self):
        """Get final error 2 category (reviewer's if provided, else AI's —
        unless the AI slot was TM-suppressed)."""
        if self.error_2_category:
            return self.error_2_category
        return self._ai_error_or_none(2, "category")

    def get_final_error_2_severity(self):
        """Get final error 2 severity (reviewer's if provided, else AI's —
        unless the AI slot was TM-suppressed)."""
        if self.error_2_severity:
            return self.error_2_severity
        return self._ai_error_or_none(2, "severity")

    def get_final_error_3_category(self):
        """Get final error 3 category (reviewer's if provided, else AI's —
        unless the AI slot was TM-suppressed)."""
        if self.error_3_category:
            return self.error_3_category
        return self._ai_error_or_none(3, "category")

    def get_final_error_3_severity(self):
        """Get final error 3 severity (reviewer's if provided, else AI's —
        unless the AI slot was TM-suppressed)."""
        if self.error_3_severity:
            return self.error_3_severity
        return self._ai_error_or_none(3, "severity")


class Translation(models.Model):
    """
    Model to store translator states and actions for each segment

    Only segments that were accepted or edited in FirstReview are sent to translator.
    Translator can only accept or reject the first review result (no editing).
    """

    TRANSLATION_ACTION_CHOICES = [
        ("pending", "Pending Translation"),
        ("accept", "Accept"),
        ("reject", "Reject"),
    ]

    ERROR_CATEGORY_CHOICES = [
        ("accuracy", "Accuracy"),
        ("fluency", "Fluency"),
        ("terminology", "Terminology"),
        ("style", "Style"),
        ("other", "Other"),
    ]

    SEVERITY_CHOICES = [
        ("critical", "Critical"),
        ("major", "Major"),
        ("minor", "Minor"),
    ]

    SEGMENT_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
    ]

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="translations",
        help_text="Job this translation belongs to",
    )

    segment_order = models.IntegerField(help_text="Order of the segment in the job")

    # Reference to First Review Result
    first_review = models.ForeignKey(
        FirstReview,
        on_delete=models.CASCADE,
        related_name="translations",
        null=False,
        blank=False,
        help_text="First review result this translation is based on",
    )

    translator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="translations",
        help_text="User who performed the translation",
    )

    # Translator action
    action = models.CharField(
        max_length=10,
        choices=TRANSLATION_ACTION_CHOICES,
        default="pending",
        help_text="Action taken by translator (accept/reject)",
    )

    # Segment status
    segment_status = models.CharField(
        max_length=10,
        choices=SEGMENT_STATUS_CHOICES,
        default="pending",
        help_text="Status of the translation segment (pending/completed)",
    )

    # Comment field for translator feedback
    comment = models.TextField(
        null=True, blank=True, help_text="Translator comment (visible to next reviewer)"
    )

    # Individual error actions (accept/reject for each error separately)
    ERROR_ACTION_CHOICES = [
        ("pending", "Pending"),
        ("accept", "Accept"),
        ("reject", "Reject"),
    ]

    action_1 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for first error (accept/reject)",
    )

    action_2 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for second error (accept/reject)",
    )

    action_3 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for third error (accept/reject)",
    )

    # Per-error comments
    comment_1 = models.TextField(
        null=True, blank=True, help_text="Comment for first error"
    )
    comment_2 = models.TextField(
        null=True, blank=True, help_text="Comment for second error"
    )
    comment_3 = models.TextField(
        null=True, blank=True, help_text="Comment for third error"
    )

    # Timestamps
    translated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Soft delete
    is_deleted = models.BooleanField(default=False)

    class Meta:
        db_table = "lqa_translations"
        unique_together = ["job", "segment_order", "first_review"]
        ordering = ["job", "segment_order", "translated_at"]
        indexes = [
            models.Index(fields=["job", "segment_order"]),
            models.Index(fields=["translator"]),
            models.Index(fields=["action"]),
        ]

    def __str__(self):
        return f"Translation {self.id} - Job {self.job.id} - Segment {self.segment_order} - {self.action}"

    def clean(self):
        """Validate model data"""
        # No validation required - translator can only accept or reject

    def save(self, *args, **kwargs):
        """Override save to run validation and auto-set segment_status based on action
        
        Segment action logic for translator:
        - If any individual error action is 'reject', segment action = 'reject'
        - If all individual actions are 'accept', segment action = 'accept'
        """
        self.clean()
        
        # Check if any individual error actions are set
        individual_actions = [self.action_1, self.action_2, self.action_3]
        non_pending_actions = [a for a in individual_actions if a and a != "pending"]
        
        # If individual actions exist, derive segment action from them
        if non_pending_actions:
            if any(a == "reject" for a in non_pending_actions):
                self.action = "reject"
            elif all(a == "accept" for a in non_pending_actions):
                self.action = "accept"
        
        # Auto-set segment_status based on action
        if self.action and self.action != "pending":
            self.segment_status = "completed"
        elif self.action == "pending":
            self.segment_status = "pending"
        super().save(*args, **kwargs)

    def get_final_target_text(self):
        """Get the final target text based on action"""
        if self.action == "accept":
            # Use first review's final target text
            return self.first_review.get_final_target_text()
        elif self.action == "pending":
            # For pending translations, return first review's final target text
            return self.first_review.get_final_target_text()
        else:  # reject
            # Return first review's final target text (translator doesn't edit)
            return self.first_review.get_final_target_text()

    def get_final_error_1_category(self):
        """Get final error 1 category from first review (translator doesn't edit)"""
        return (
            self.first_review.get_final_error_1_category()
            if self.first_review
            else None
        )

    def get_final_error_1_severity(self):
        """Get final error 1 severity from first review (translator doesn't edit)"""
        return (
            self.first_review.get_final_error_1_severity()
            if self.first_review
            else None
        )

    def get_final_error_2_category(self):
        """Get final error 2 category from first review (translator doesn't edit)"""
        return (
            self.first_review.get_final_error_2_category()
            if self.first_review
            else None
        )

    def get_final_error_2_severity(self):
        """Get final error 2 severity from first review (translator doesn't edit)"""
        return (
            self.first_review.get_final_error_2_severity()
            if self.first_review
            else None
        )

    def get_final_error_3_category(self):
        """Get final error 3 category from first review (translator doesn't edit)"""
        return (
            self.first_review.get_final_error_3_category()
            if self.first_review
            else None
        )

    def get_final_error_3_severity(self):
        """Get final error 3 severity from first review (translator doesn't edit)"""
        return (
            self.first_review.get_final_error_3_severity()
            if self.first_review
            else None
        )


class Reviewer2(models.Model):
    """
    Model to store reviewer2 states and actions for each segment

    Only segments that were rejected in Translation are sent to reviewer2.
    Reviewer2 can accept, reject, or edit the translation result.
    """

    REVIEWER2_ACTION_CHOICES = [
        ("pending", "Pending Review"),
        ("accept", "Accept"),
        ("reject", "Reject"),
        ("edit", "Edit"),
    ]

    ERROR_CATEGORY_CHOICES = [
        ("accuracy", "Accuracy"),
        ("fluency", "Fluency"),
        ("terminology", "Terminology"),
        ("style", "Style"),
        ("other", "Other"),
    ]

    SEVERITY_CHOICES = [
        ("critical", "Critical"),
        ("major", "Major"),
        ("minor", "Minor"),
    ]

    SEGMENT_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
    ]

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="reviewer2_reviews",
        help_text="Job this reviewer2 review belongs to",
    )

    segment_order = models.IntegerField(help_text="Order of the segment in the job")

    # Reference to Translation Result
    translation = models.ForeignKey(
        Translation,
        on_delete=models.CASCADE,
        related_name="reviewer2_reviews",
        null=False,
        blank=False,
        help_text="Translation result this reviewer2 review is based on",
    )

    reviewer2 = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewer2_reviews",
        help_text="User who performed the reviewer2 review",
    )

    # Reviewer2 action
    action = models.CharField(
        max_length=10,
        choices=REVIEWER2_ACTION_CHOICES,
        default="pending",
        help_text="Action taken by reviewer2 (accept/reject/edit)",
    )

    # Segment status
    segment_status = models.CharField(
        max_length=10,
        choices=SEGMENT_STATUS_CHOICES,
        default="pending",
        help_text="Status of the reviewer2 segment (pending/completed)",
    )

    # Reviewer2's edited content (if action is 'edit')
    reviewer2_edited_target = models.TextField(
        null=True,
        blank=True,
        help_text="Reviewer2-edited target text (only if action is edit)",
    )

    reviewer2_rationale = models.TextField(
        null=True, blank=True, help_text="Reviewer2 rationale for changes"
    )

    # Comments field for reviewer2 feedback
    comments = models.TextField(
        null=True, blank=True, help_text="Reviewer2 comments (visible to next stage)"
    )

    # Reviewer2's error corrections/edits
    reviewer2_error_1_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Reviewer2 corrected first error category",
    )

    reviewer2_error_1_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Reviewer2 corrected first error severity",
    )

    reviewer2_error_2_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Reviewer2 corrected second error category",
    )

    reviewer2_error_2_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Reviewer2 corrected second error severity",
    )

    reviewer2_error_3_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Reviewer2 corrected third error category",
    )

    reviewer2_error_3_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Reviewer2 corrected third error severity",
    )

    # Individual error actions (accept/reject for each error separately)
    ERROR_ACTION_CHOICES = [
        ("pending", "Pending"),
        ("accept", "Accept"),
        ("reject", "Reject"),
    ]

    action_1 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for first error (accept/reject)",
    )

    action_2 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for second error (accept/reject)",
    )

    action_3 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for third error (accept/reject)",
    )

    # Per-error comments
    comment_1 = models.TextField(
        null=True, blank=True, help_text="Comment for first error"
    )
    comment_2 = models.TextField(
        null=True, blank=True, help_text="Comment for second error"
    )
    comment_3 = models.TextField(
        null=True, blank=True, help_text="Comment for third error"
    )

    # Timestamps
    reviewed_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Soft delete
    is_deleted = models.BooleanField(default=False)

    # Origin of the error on this Reviewer2 row (see FirstReview.error_source).
    REVIEW_ERROR_SOURCE_CHOICES = [("manual", "Manual"), ("", "None")]
    error_source = models.CharField(
        max_length=10,
        default="",
        blank=True,
        choices=REVIEW_ERROR_SOURCE_CHOICES,
        db_index=True,
        help_text=(
            "'manual' if Reviewer2 authored any of reviewer2_error_*_category "
            "on this row; otherwise empty (the error cascades from upstream)."
        ),
    )

    class Meta:
        db_table = "lqa_reviewer2_reviews"
        unique_together = ["job", "segment_order", "translation"]
        ordering = ["job", "segment_order", "reviewed_at"]
        indexes = [
            models.Index(fields=["job", "segment_order"]),
            models.Index(fields=["reviewer2"]),
            models.Index(fields=["action"]),
            models.Index(fields=["reviewed_at"]),
            models.Index(fields=["job", "error_source"]),
        ]
        verbose_name = "Reviewer2 Review"
        verbose_name_plural = "Reviewer2 Reviews"

    def clean(self):
        """Validate the model instance"""
        # No validation required for edit action - reviewer2_edited_target is optional

    def save(self, *args, **kwargs):
        """Override save to call clean and auto-set segment_status based on action
        
        Segment action logic for reviewer2:
        - If any individual error action is 'reject', segment action = 'reject'
        - If all individual actions are 'accept', segment action = 'accept'
        - If edited_target is set, action = 'edit'
        """
        self.clean()
        
        # Check if any individual error actions are set
        individual_actions = [self.action_1, self.action_2, self.action_3]
        non_pending_actions = [a for a in individual_actions if a and a != "pending"]
        
        # If individual actions exist, derive segment action from them
        if non_pending_actions:
            if any(a == "reject" for a in non_pending_actions):
                self.action = "reject"
            elif all(a == "accept" for a in non_pending_actions):
                self.action = "accept"
            # If edited target is provided, mark as edit
            if self.reviewer2_edited_target and self.action != "edit":
                self.action = "edit"
        
        # Auto-set segment_status based on action
        if self.action and self.action != "pending":
            self.segment_status = "completed"
        elif self.action == "pending":
            self.segment_status = "pending"

        # Origin of the error on this row (see FirstReview.save for the rule).
        # Walk up: Reviewer2 → Translation → FirstReview → AIProcessingResult.
        has_row_errors = bool(
            self.reviewer2_error_1_category
            or self.reviewer2_error_2_category
            or self.reviewer2_error_3_category
        )
        ai_result = None
        if self.translation and self.translation.first_review:
            ai_result = self.translation.first_review.ai_processing_result
        ai_had_error = bool(ai_result and ai_result.has_error)
        self.error_source = "manual" if (has_row_errors and not ai_had_error) else ""

        super().save(*args, **kwargs)

    def get_final_target_text(self):
        """Get final target text (reviewer2's if edit, else translation's final)"""
        if self.action == "edit" and self.reviewer2_edited_target:
            return self.reviewer2_edited_target
        return self.translation.get_final_target_text() if self.translation else None

    def get_final_error_1_category(self):
        """Get final error 1 category (reviewer2's if provided, else translation's)"""
        if self.reviewer2_error_1_category:
            return self.reviewer2_error_1_category
        return (
            self.translation.get_final_error_1_category() if self.translation else None
        )

    def get_final_error_1_severity(self):
        """Get final error 1 severity (reviewer2's if provided, else translation's)"""
        if self.reviewer2_error_1_severity:
            return self.reviewer2_error_1_severity
        return (
            self.translation.get_final_error_1_severity() if self.translation else None
        )

    def get_final_error_2_category(self):
        """Get final error 2 category (reviewer2's if provided, else translation's)"""
        if self.reviewer2_error_2_category:
            return self.reviewer2_error_2_category
        return (
            self.translation.get_final_error_2_category() if self.translation else None
        )

    def get_final_error_2_severity(self):
        """Get final error 2 severity (reviewer2's if provided, else translation's)"""
        if self.reviewer2_error_2_severity:
            return self.reviewer2_error_2_severity
        return (
            self.translation.get_final_error_2_severity() if self.translation else None
        )

    def get_final_error_3_category(self):
        """Get final error 3 category (reviewer2's if provided, else translation's)"""
        if self.reviewer2_error_3_category:
            return self.reviewer2_error_3_category
        return (
            self.translation.get_final_error_3_category() if self.translation else None
        )

    def get_final_error_3_severity(self):
        """Get final error 3 severity (reviewer2's if provided, else translation's)"""
        if self.reviewer2_error_3_severity:
            return self.reviewer2_error_3_severity
        return (
            self.translation.get_final_error_3_severity() if self.translation else None
        )


class Arbitrator(models.Model):
    """
    Model to store arbitrator decisions for each segment

    Only segments that were edited by Reviewer2 are sent to arbitrator.
    R2-rejected (Hold Decision) is final at R2 — no new dispute to arbitrate.
    Arbitrator can accept the reviewer2 decision or override it with their own decision.
    """

    ARBITRATOR_ACTION_CHOICES = [
        ("pending", "Pending Arbitration"),
        ("accept", "Accept"),
        ("reject", "Reject"),
        ("edit", "Edit"),
    ]

    ERROR_CATEGORY_CHOICES = [
        ("accuracy", "Accuracy"),
        ("fluency", "Fluency"),
        ("terminology", "Terminology"),
        ("style", "Style"),
        ("other", "Other"),
    ]

    SEVERITY_CHOICES = [
        ("critical", "Critical"),
        ("major", "Major"),
        ("minor", "Minor"),
    ]

    SEGMENT_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
    ]

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="arbitrator_decisions",
        help_text="Job this arbitrator decision belongs to",
    )

    segment_order = models.IntegerField(help_text="Order of the segment in the job")

    # Reference to Reviewer2 Result
    reviewer2_review = models.ForeignKey(
        Reviewer2,
        on_delete=models.CASCADE,
        related_name="arbitrator_decisions",
        null=False,
        blank=False,
        help_text="Reviewer2 review this arbitrator decision is based on",
    )

    arbitrator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="arbitrator_decisions",
        help_text="User who performed the arbitration",
    )

    # Arbitrator action
    action = models.CharField(
        max_length=20,
        choices=ARBITRATOR_ACTION_CHOICES,
        default="pending",
        help_text="Action taken by arbitrator (accept/reject/edit)",
    )

    # Segment status
    segment_status = models.CharField(
        max_length=10,
        choices=SEGMENT_STATUS_CHOICES,
        default="pending",
        help_text="Status of the arbitrator segment (pending/completed)",
    )

    # Arbitrator's edited content (if action is 'edit')
    arbitrator_edited_target = models.TextField(
        null=True,
        blank=True,
        help_text="Arbitrator-edited target text (only if action is edit)",
    )

    arbitrator_rationale = models.TextField(
        null=True, blank=True, help_text="Arbitrator rationale for decision"
    )

    # Comments field for arbitrator feedback
    comments = models.TextField(
        null=True, blank=True, help_text="Arbitrator comments (final decision notes)"
    )

    # Arbitrator's error corrections/edits (only if override)
    arbitrator_error_1_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Arbitrator corrected first error category",
    )

    arbitrator_error_1_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Arbitrator corrected first error severity",
    )

    arbitrator_error_2_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Arbitrator corrected second error category",
    )

    arbitrator_error_2_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Arbitrator corrected second error severity",
    )

    arbitrator_error_3_category = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Arbitrator corrected third error category",
    )

    arbitrator_error_3_severity = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Arbitrator corrected third error severity",
    )

    # Individual error actions (accept/reject for each error separately)
    ERROR_ACTION_CHOICES = [
        ("pending", "Pending"),
        ("accept", "Accept"),
        ("reject", "Reject"),
    ]

    action_1 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for first error (accept/reject)",
    )

    action_2 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for second error (accept/reject)",
    )

    action_3 = models.CharField(
        max_length=10,
        choices=ERROR_ACTION_CHOICES,
        default="pending",
        help_text="Action for third error (accept/reject)",
    )

    # Per-error comments
    comment_1 = models.TextField(
        null=True, blank=True, help_text="Comment for first error"
    )
    comment_2 = models.TextField(
        null=True, blank=True, help_text="Comment for second error"
    )
    comment_3 = models.TextField(
        null=True, blank=True, help_text="Comment for third error"
    )

    # Timestamps
    arbitrated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Soft delete
    is_deleted = models.BooleanField(default=False)

    # Origin of the error on this Arbitrator row (see FirstReview.error_source).
    REVIEW_ERROR_SOURCE_CHOICES = [("manual", "Manual"), ("", "None")]
    error_source = models.CharField(
        max_length=10,
        default="",
        blank=True,
        choices=REVIEW_ERROR_SOURCE_CHOICES,
        db_index=True,
        help_text=(
            "'manual' if the Arbitrator authored any of "
            "arbitrator_error_*_category on this row; otherwise empty (the "
            "error cascades from upstream)."
        ),
    )

    class Meta:
        db_table = "lqa_arbitrator_decisions"
        unique_together = ["job", "segment_order", "reviewer2_review"]
        ordering = ["job", "segment_order", "arbitrated_at"]
        indexes = [
            models.Index(fields=["job", "segment_order"]),
            models.Index(fields=["arbitrator"]),
            models.Index(fields=["action"]),
            models.Index(fields=["arbitrated_at"]),
            models.Index(fields=["job", "error_source"]),
        ]
        verbose_name = "Arbitrator Decision"
        verbose_name_plural = "Arbitrator Decisions"

    def clean(self):
        """Validate the model instance"""
        if self.action == "override":
            if not self.override_action:
                raise ValidationError(
                    "override_action is required when action is 'override'"
                )

            if self.override_action == "edit" and not self.arbitrator_edited_target:
                raise ValidationError(
                    "arbitrator_edited_target is required when override_action is 'edit'"
                )

    def save(self, *args, **kwargs):
        """Override save to call clean and auto-set segment_status based on action
        
        Segment action logic for arbitrator:
        - If any individual error action is 'reject', segment action = 'reject'
        - If all individual actions are 'accept', segment action = 'accept'
        - If edited_target is set, action = 'edit'
        """
        self.clean()
        
        # Check if any individual error actions are set
        individual_actions = [self.action_1, self.action_2, self.action_3]
        non_pending_actions = [a for a in individual_actions if a and a != "pending"]
        
        # If individual actions exist, derive segment action from them
        if non_pending_actions:
            if any(a == "reject" for a in non_pending_actions):
                self.action = "reject"
            elif all(a == "accept" for a in non_pending_actions):
                self.action = "accept"
            # If edited target is provided, mark as edit
            if self.arbitrator_edited_target and self.action != "edit":
                self.action = "edit"
        
        # Auto-set segment_status based on action
        if self.action and self.action != "pending":
            self.segment_status = "completed"
        elif self.action == "pending":
            self.segment_status = "pending"

        # Origin of the error on this row (see FirstReview.save for the rule).
        # Walk up: Arbitrator → Reviewer2 → Translation → FirstReview → AI.
        has_row_errors = bool(
            self.arbitrator_error_1_category
            or self.arbitrator_error_2_category
            or self.arbitrator_error_3_category
        )
        ai_result = None
        r2 = self.reviewer2_review
        if r2 and r2.translation and r2.translation.first_review:
            ai_result = r2.translation.first_review.ai_processing_result
        ai_had_error = bool(ai_result and ai_result.has_error)
        self.error_source = "manual" if (has_row_errors and not ai_had_error) else ""

        super().save(*args, **kwargs)

    def get_final_target_text(self):
        """Get final target text (arbitrator's if edit/reject, else reviewer2's final)"""
        if self.action in ["edit", "reject"] and self.arbitrator_edited_target:
            return self.arbitrator_edited_target
        return (
            self.reviewer2_review.get_final_target_text()
            if self.reviewer2_review
            else None
        )

    def get_final_error_1_category(self):
        """Get final error 1 category (arbitrator's if edit, else reviewer2's)"""
        if self.action == "edit" and self.arbitrator_error_1_category:
            return self.arbitrator_error_1_category
        return (
            self.reviewer2_review.get_final_error_1_category()
            if self.reviewer2_review
            else None
        )

    def get_final_error_1_severity(self):
        """Get final error 1 severity (arbitrator's if edit, else reviewer2's)"""
        if self.action == "edit" and self.arbitrator_error_1_severity:
            return self.arbitrator_error_1_severity
        return (
            self.reviewer2_review.get_final_error_1_severity()
            if self.reviewer2_review
            else None
        )

    def get_final_error_2_category(self):
        """Get final error 2 category (arbitrator's if edit, else reviewer2's)"""
        if self.action == "edit" and self.arbitrator_error_2_category:
            return self.arbitrator_error_2_category
        return (
            self.reviewer2_review.get_final_error_2_category()
            if self.reviewer2_review
            else None
        )

    def get_final_error_2_severity(self):
        """Get final error 2 severity (arbitrator's if edit, else reviewer2's)"""
        if self.action == "edit" and self.arbitrator_error_2_severity:
            return self.arbitrator_error_2_severity
        return (
            self.reviewer2_review.get_final_error_2_severity()
            if self.reviewer2_review
            else None
        )

    def get_final_error_3_category(self):
        """Get final error 3 category (arbitrator's if edit, else reviewer2's)"""
        if self.action == "edit" and self.arbitrator_error_3_category:
            return self.arbitrator_error_3_category
        return (
            self.reviewer2_review.get_final_error_3_category()
            if self.reviewer2_review
            else None
        )

    def get_final_error_3_severity(self):
        """Get final error 3 severity (arbitrator's if edit, else reviewer2's)"""
        if self.action == "edit" and self.arbitrator_error_3_severity:
            return self.arbitrator_error_3_severity
        return (
            self.reviewer2_review.get_final_error_3_severity()
            if self.reviewer2_review
            else None
        )


class AIProcessingQueue(models.Model):
    """
    Model for managing AI processing queue - ensures only one job runs at a time
    """

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
    ]

    PRIORITY_CHOICES = [
        (1, "High"),
        (2, "Normal"),
        (3, "Low"),
    ]

    # Core relationships
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="ai_processing_queue_entries",
        help_text="Job to be processed",
    )

    # Queue management
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        help_text="Current status in the queue",
    )

    priority = models.IntegerField(
        choices=PRIORITY_CHOICES,
        default=2,
        help_text="Priority level (1=High, 2=Normal, 3=Low)",
    )

    position = models.IntegerField(
        default=0, help_text="Position in the queue (lower number = higher priority)"
    )

    # Task tracking
    celery_task_id = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Celery task ID when processing starts",
    )

    # Timestamps
    created_at = models.DateTimeField(
        auto_now_add=True, help_text="When this job was added to the queue"
    )

    started_at = models.DateTimeField(
        blank=True, null=True, help_text="When processing started"
    )

    completed_at = models.DateTimeField(
        blank=True, null=True, help_text="When processing completed"
    )

    # Error tracking
    error_message = models.TextField(
        blank=True, null=True, help_text="Error message if processing failed"
    )

    # Retry mechanism
    retry_count = models.IntegerField(
        default=0, help_text="Number of times this job has been retried"
    )

    max_retries = models.IntegerField(
        default=3, help_text="Maximum number of retries allowed"
    )

    # Segment tracking (cached from job for quick access)
    total_segments_count = models.IntegerField(
        default=0,
        help_text="Total number of segments to be processed (cached from job)",
    )

    # Resume checkpoint fields — DB fallback if Redis is flushed.
    # Written every 500 completions; Redis is primary (written every 50).
    a1_checkpoint = models.IntegerField(
        default=0,
        help_text="Count of Agent-1 segments completed (DB fallback for resume)",
    )
    a2_checkpoint = models.IntegerField(
        default=0,
        help_text="Count of Agent-2 segments completed (DB fallback for resume)",
    )
    a2_total = models.IntegerField(
        default=0,
        help_text="Total error segments Agent-2 needs to review",
    )

    class Meta:
        db_table = "lqa_ai_processing_queue"
        ordering = ["position", "created_at"]
        indexes = [
            models.Index(fields=["status", "position"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["job"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["job"],
                condition=models.Q(status__in=["pending", "processing"]),
                name="unique_active_job_in_queue",
            )
        ]

    def __str__(self):
        return f"Queue Entry: {self.job.name} (Status: {self.status}, Position: {self.position})"

    @classmethod
    def add_job_to_queue(cls, job):
        """
        Add a job to the AI processing queue
        Jobs are assigned the next available position (order) number

        Args:
            job: Job instance to add

        Returns:
            AIProcessingQueue: The created queue entry
        """
        # Check if job is already in queue
        existing_entry = cls.objects.filter(
            job=job, status__in=["pending", "processing"]
        ).first()

        if existing_entry:
            return existing_entry

        # Get the next position in queue (auto-increment)
        max_position = (
            cls.objects.filter(status="pending").aggregate(
                max_pos=models.Max("position")
            )["max_pos"]
            or 0
        )

        # Get total segments count from job's translation file (source of truth)
        total_segments = cls._get_total_segments_from_job(job)

        queue_entry = cls.objects.create(
            job=job,
            priority=2,  # Default priority (not used for ordering)
            position=max_position + 1,  # This is the order number
            status="pending",
            total_segments_count=total_segments,  # Cache segment count
        )

        # Update job status
        job.ai_processing_status = "queued"
        job.save()

        return queue_entry

    @classmethod
    def add_job_to_queue_with_order(cls, job, order: int):
        """
        Add a job to the AI processing queue with a specific order/position

        Args:
            job: Job instance to add
            order: Desired position/order number (1, 2, 3...)

        Returns:
            AIProcessingQueue: The created queue entry
        """
        # Check if job is already in queue
        existing_entry = cls.objects.filter(
            job=job, status__in=["pending", "processing"]
        ).first()

        if existing_entry:
            return existing_entry

        # Get total segments count from job's translation file (source of truth)
        total_segments = cls._get_total_segments_from_job(job)

        queue_entry = cls.objects.create(
            job=job,
            priority=2,  # Default priority (not used for ordering)
            position=order,  # Custom order specified by user
            status="pending",
            total_segments_count=total_segments,  # Cache segment count
        )

        # Update job status
        job.ai_processing_status = "queued"
        job.save()

        return queue_entry

    @classmethod
    def _get_total_segments_from_job(cls, job):
        """
        Get total segment count from job's translation file

        Args:
            job: Job instance

        Returns:
            int: Total number of segments
        """
        try:
            from pathlib import Path

            import pandas as pd
            from django.core.files.storage import default_storage

            # Try to get file from file_upload first
            file_obj = None
            if job.file_upload and job.file_upload.file_source:
                file_obj = job.file_upload.file_source
            elif job.lqa_translation_uploads.exists():
                lqa_upload = job.lqa_translation_uploads.first()
                if lqa_upload and lqa_upload.uploaded_file:
                    file_obj = lqa_upload.uploaded_file.file

            if not file_obj:
                # Fallback to LQASegment count if no file
                from apps.lqa.models import LQASegment

                return LQASegment.objects.filter(job=job).count()

            # Read the file to count rows
            file_path = default_storage.path(file_obj.name)
            file_ext = Path(file_path).suffix.lower()

            if file_ext == ".parquet":
                df = pd.read_parquet(file_path)
            elif file_ext == ".csv":
                df = pd.read_csv(file_path)
            elif file_ext in [".xlsx", ".xls"]:
                df = pd.read_excel(file_path)
            elif file_ext == ".json":
                # M-Editor InputBatchFile — segment count is the number
                # of entries in the `segments` array, extracted by the
                # v2 parser as DataFrame rows.
                from apps.lqa.processors.v2.generic_parser import GenericFileParser
                df = GenericFileParser(file_path, file_type="json").parse()
            elif file_ext in [".xliff", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                # Use FileParserService for XLIFF files
                from apps.lqa.services.file_parser_service import FileParserService
                file_type_map = {
                    ".xliff": "xliff",
                    ".mqxliff": "mqxliff",
                    ".sdlxliff": "sdlxliff",
                    ".mxliff": "mxliff",
                    ".xtmxliff": "xtmxliff",
                }
                file_type = file_type_map.get(file_ext)
                if file_type:
                    parse_file, _, _ = FileParserService.get_file_processor(file_type)
                    df = parse_file(file_path)
                else:
                    # Fallback to LQASegment count
                    from apps.lqa.models import LQASegment
                    return LQASegment.objects.filter(job=job).count()
            else:
                # Unknown file type, fallback to LQASegment
                from apps.lqa.models import LQASegment

                return LQASegment.objects.filter(job=job).count()

            return len(df)

        except Exception as e:
            # If file reading fails, fallback to LQASegment count
            import logging

            logger = logging.getLogger(__name__)
            logger.warning(
                f"Could not read file for job {job.id}, falling back to LQASegment count: {str(e)}"
            )

            from apps.lqa.models import LQASegment

            return LQASegment.objects.filter(job=job).count()

    @classmethod
    def get_next_job(cls):
        """
        Get the next job to process from the queue
        Jobs are processed in order by position (1, 2, 3...)

        Returns:
            AIProcessingQueue or None: Next job to process
        """
        return (
            cls.objects.filter(status="pending")
            .order_by("position", "created_at")
            .first()
        )

    @classmethod
    def start_processing(cls, queue_entry, celery_task_id):
        """
        Mark a queue entry as processing

        Args:
            queue_entry: AIProcessingQueue instance
            celery_task_id: Celery task ID
        """
        # Update total segments count if not already cached
        if queue_entry.total_segments_count == 0:
            total_segments = cls._get_total_segments_from_job(queue_entry.job)
            queue_entry.total_segments_count = total_segments

        queue_entry.status = "processing"
        queue_entry.started_at = timezone.now()
        queue_entry.celery_task_id = celery_task_id
        queue_entry.save()

        # Update job status
        queue_entry.job.ai_processing_status = "in-progress"
        queue_entry.job.save()

    @classmethod
    def complete_processing(cls, queue_entry, success=True, error_message=None):
        """
        Mark a queue entry as completed or failed

        Args:
            queue_entry: AIProcessingQueue instance
            success: Whether processing was successful
            error_message: Error message if failed
        """
        queue_entry.status = "completed" if success else "failed"
        queue_entry.completed_at = timezone.now()

        if error_message:
            queue_entry.error_message = error_message

        queue_entry.save()

        # Update job status
        if success:
            queue_entry.job.ai_processing_status = "completed"

            # Move job to next stage automatically
            cls._assign_to_next_stage(queue_entry.job)
        else:
            queue_entry.job.ai_processing_status = "failed"

            # Log the failure to FailedAIProcessing table
            cls._log_processing_failure(queue_entry, error_message)

        queue_entry.job.save()

    @classmethod
    def _assign_to_next_stage(cls, job):
        """
        Automatically assign job to next stage after AI processing completes
        Uses StageCompletionService for consistent logic

        Args:
            job: Job instance
        """
        try:
            from apps.lqa.services.stage_completion_service import (
                StageCompletionService,
            )

            StageCompletionService.complete_ai_processing_stage(job)

        except Exception as e:
            import logging

            logger = logging.getLogger(__name__)
            logger.error(f"Error assigning job {job.id} to next stage: {str(e)}")
            # Don't fail the completion if stage assignment fails
            # Job will stay in current status

    @classmethod
    def _log_processing_failure(cls, queue_entry, error_message):
        """
        Log a processing failure to the FailedAIProcessing table

        Args:
            queue_entry: AIProcessingQueue instance
            error_message: Error message
        """
        try:
            segments = LQASegment.objects.filter(job=queue_entry.job)
            segments_total = segments.count()
            segments_processed = segments.filter(is_processed=True).count()
            segments_failed = segments.filter(processing_status="error").count()

            # Calculate processing duration
            processing_duration = None
            if queue_entry.started_at and queue_entry.completed_at:
                duration = queue_entry.completed_at - queue_entry.started_at
                processing_duration = duration.total_seconds() / 60  # in minutes

            # Determine failure type based on error message
            failure_type = "unknown"
            error_lower = (error_message or "").lower()

            if (
                "sigsegv" in error_lower
                or "signal 11" in error_lower
                or "segmentation" in error_lower
            ):
                failure_type = "sigsegv"
            elif "timeout" in error_lower:
                failure_type = "timeout"
            elif "model" in error_lower and (
                "not assigned" in error_lower or "missing" in error_lower
            ):
                failure_type = "missing_model"
            elif "model" in error_lower or "api" in error_lower:
                failure_type = "model_error"
            elif "celery" in error_lower or "worker" in error_lower:
                failure_type = "celery_error"
            elif "data" in error_lower or "parsing" in error_lower:
                failure_type = "data_error"

            # Create the failed processing record
            FailedAIProcessing.log_failure(
                job=queue_entry.job,
                error_message=error_message or "Unknown error",
                failure_type=failure_type,
                queue_entry=queue_entry,
                celery_task_id=queue_entry.celery_task_id,
                segments_total=segments_total,
                segments_processed=segments_processed,
                segments_failed=segments_failed,
                processing_duration=processing_duration,
                retry_count=queue_entry.retry_count,
            )

        except Exception as e:
            # Don't fail the queue update if logging fails
            import logging

            logger = logging.getLogger(__name__)
            logger.error(f"Failed to log AI processing failure: {str(e)}")

    @classmethod
    def get_queue_status(cls):
        """
        Get overall queue status

        Returns:
            dict: Queue status information
        """
        stats = cls.objects.aggregate(
            total_pending=models.Count("id", filter=models.Q(status="pending")),
            total_processing=models.Count("id", filter=models.Q(status="processing")),
            total_completed=models.Count("id", filter=models.Q(status="completed")),
            total_failed=models.Count("id", filter=models.Q(status="failed")),
        )

        current_processing = (
            cls.objects.filter(status="processing")
            .select_related("job__project", "job__source_language", "job__target_language")
            .first()
        )

        # Get segment statistics for currently processing job
        current_processing_data = None
        if current_processing:
            # Get progress from Celery task state with DB fallback

            # Initialize with cached values from DB as fallback
            total_segments = current_processing.total_segments_count or 0
            completed = 0
            pending = total_segments
            percentage = 0
            eta_minutes = None
            agent1_progress = {"completed": 0, "total": total_segments}
            agent2_progress = {"completed": 0, "total": 0}

            # Try to get real-time progress from Celery
            if current_processing.celery_task_id:
                try:
                    task_result = AsyncResult(current_processing.celery_task_id)

                    # Calculate how long ago the job started
                    now = timezone.now()
                    time_since_start = (
                        now - current_processing.started_at
                    ).total_seconds()

                    # If job just started (< 5 seconds ago), ignore any cached data
                    job_just_started = time_since_start < 5

                    # Check if task is still pending (just started)
                    if task_result.state == "PENDING" or job_just_started:
                        # Use Redis checkpoint as baseline so resumed jobs show
                        # realistic progress instead of resetting to 0.
                        from django.core.cache import cache as _cache
                        job_obj = current_processing.job
                        a1_done = len(_cache.get(f"lqa:job:{job_obj.id}:a1_done") or [])
                        a2_done = len(_cache.get(f"lqa:job:{job_obj.id}:a2_done") or [])
                        a2_total_count = current_processing.a2_total or 0
                        completed = a1_done
                        pending = max(total_segments - completed, 0)
                        percentage = int(completed / total_segments * 100) if total_segments > 0 else 0
                        eta_minutes = None
                        agent1_progress = {"completed": a1_done, "total": total_segments}
                        agent2_progress = {"completed": a2_done, "total": a2_total_count}

                    # Check if task has progress meta data
                    elif task_result.state == "PROGRESS" and task_result.info:
                        meta = task_result.info

                        # Check if this is stale data (task reports 100% but is actually running)
                        current_step = meta.get("current_step", "")

                        # If current step indicates completion but task is still PROGRESS,
                        # this is stale data from a previous run
                        if "completed" in current_step.lower() and job_just_started:
                            # Ignore stale completion data for jobs that just started
                            total_segments = 0
                            completed = 0
                            pending = 0
                            percentage = 0
                        # Get ALL data from Celery meta (single source of truth)
                        elif "segments" in meta:
                            segments = meta["segments"]
                            total_segments = segments.get("total", 0)
                            completed = segments.get("processed", 0)

                            # Calculate everything from Celery's data
                            pending = total_segments - completed

                            # Calculate percentage (show real percentage from Celery)
                            if total_segments > 0:
                                percentage = int((completed / total_segments) * 100)
                            else:
                                percentage = 0

                            # Extract agent1/agent2 progress from Celery meta
                            if "agent1" in meta:
                                agent1_progress = meta["agent1"]
                            if "agent2" in meta:
                                agent2_progress = meta["agent2"]
                        else:
                            # No segment data in Celery, use percentage from meta
                            percentage = meta.get("percentage", 0)

                        # Calculate ETA from Celery meta if available
                        if "eta_minutes" in meta:
                            eta_minutes = meta.get("eta_minutes")
                            # Only ensure it's not negative (which would be a data error)
                            if eta_minutes is not None and eta_minutes < 0:
                                eta_minutes = None
                        elif (
                            current_processing.started_at
                            and completed > 0
                            and pending > 0
                        ):
                            # Calculate ETA ourselves (REMAINING time)
                            now = timezone.now()
                            elapsed_time = (
                                now - current_processing.started_at
                            ).total_seconds() / 60  # in minutes

                            # Only calculate ETA after sufficient processing time and progress
                            # This prevents wildly inaccurate estimates in the first few seconds
                            min_elapsed_time = 0.5  # At least 30 seconds
                            min_completed_segments = max(
                                3, int(total_segments * 0.05)
                            )  # At least 5% or 3 segments

                            if (
                                elapsed_time >= min_elapsed_time
                                and completed >= min_completed_segments
                            ):
                                processing_rate = (
                                    completed / elapsed_time
                                )  # segments per minute

                                if processing_rate > 0:
                                    remaining_time_minutes = pending / processing_rate
                                    eta_minutes = round(remaining_time_minutes, 1)

                                    # Sanity check: if ETA is very small (< 0.1 min), round to 0
                                    if eta_minutes < 0.1:
                                        eta_minutes = 0.1
                                else:
                                    # No progress yet, can't calculate ETA
                                    eta_minutes = None
                            else:
                                # Not enough data yet, don't show ETA
                                eta_minutes = None

                    elif task_result.state == "SUCCESS":
                        # Task completed successfully - auto-complete the queue entry
                        import logging

                        logger = logging.getLogger(__name__)

                        # Get final counts from Celery result
                        result_data = task_result.result or {}

                        # If the job was paused or model_failed, do NOT auto-complete
                        # the queue entry — the job is still alive and waiting for user action.
                        job_ai_status = getattr(current_processing.job, "ai_processing_status", None)
                        if job_ai_status in ("paused", "model_failed"):
                            # Show checkpoint progress so the UI reflects where it paused
                            from django.core.cache import cache as _cache
                            _job_id = current_processing.job.id
                            a1_done = len(_cache.get(f"lqa:job:{_job_id}:a1_done") or [])
                            a2_done = len(_cache.get(f"lqa:job:{_job_id}:a2_done") or [])
                            # Fall back to DB checkpoint if Redis expired
                            if a1_done == 0 and a2_done == 0:
                                a1_done = current_processing.a1_checkpoint or 0
                                a2_done = current_processing.a2_checkpoint or 0
                            a2_total_count = current_processing.a2_total or 0
                            completed = a1_done
                            pending = max(total_segments - completed, 0)
                            if a2_done > 0:
                                percentage = 50 + int(a2_done / max(a2_total_count, 1) * 45)
                            elif a1_done > 0:
                                percentage = 10 + int(a1_done / max(total_segments, 1) * 40)
                            percentage = min(percentage, 95)
                            agent1_progress = {"completed": a1_done, "total": total_segments}
                            agent2_progress = {"completed": a2_done, "total": a2_total_count}
                        else:
                            if (
                                isinstance(result_data, dict)
                                and "total_segments_processed" in result_data
                            ):
                                total_segments = result_data.get(
                                    "total_segments_processed", 0
                                )
                                completed = total_segments
                            else:
                                # Try to get from meta if available
                                result_info = task_result.info or {}
                                if "segments" in result_info:
                                    segments = result_info["segments"]
                                    total_segments = segments.get("total", 0)
                                    completed = segments.get("processed", 0)
                                else:
                                    total_segments = 0
                                    completed = 0

                            # Now show 100% since task is truly complete
                            pending = 0
                            percentage = 100
                            eta_minutes = 0

                            # Auto-complete the queue entry if not already done
                            if current_processing.status == "processing":
                                logger.info(
                                    f"Celery task SUCCESS - auto-completing job {current_processing.job.id}"
                                )
                                cls.complete_processing(current_processing, success=True)

                                # Import locally to avoid circular import
                                from apps.lqa.services.queue_service import QueueService

                                QueueService._process_next_job()

                                # Return updated stats showing job completed
                                return {
                                    "total_pending": stats["total_pending"] or 0,
                                    "total_processing": 0,  # Job just completed
                                    "total_completed": (stats["total_completed"] or 0) + 1,
                                    "total_failed": stats["total_failed"] or 0,
                                    "current_processing": None,  # No longer processing
                                    "next_in_queue": cls.objects.filter(
                                        status="pending"
                                    ).count(),
                                }

                    elif task_result.state == "MODEL_FAILED":
                        # Model auth/quota failure — job is waiting for model switch
                        meta = task_result.info or {}
                        percentage = 0  # keep existing progress unknown

                    elif task_result.state == "FAILURE":
                        # Task failed - auto-complete the queue entry if not already done
                        import logging

                        logger = logging.getLogger(__name__)

                        if current_processing.status == "processing":
                            error_msg = (
                                str(task_result.info)
                                if task_result.info
                                else "Task failed"
                            )
                            logger.error(
                                f"Celery task FAILURE - auto-completing job {current_processing.job.id}"
                            )
                            cls.complete_processing(
                                current_processing,
                                success=False,
                                error_message=error_msg,
                            )

                            # Import locally to avoid circular import
                            from apps.lqa.services.queue_service import QueueService

                            QueueService._process_next_job()

                            # Return None to indicate job completed and removed from queue
                            return {
                                "total_pending": stats["total_pending"] or 0,
                                "total_processing": 0,  # Job just failed
                                "total_completed": stats["total_completed"] or 0,
                                "total_failed": (stats["total_failed"] or 0) + 1,
                                "current_processing": None,  # No longer processing
                                "next_in_queue": cls.objects.filter(
                                    status="pending"
                                ).count(),
                            }

                except Exception as e:
                    # If Celery task not found or error, use default values
                    import logging

                    logger = logging.getLogger(__name__)
                    logger.warning(
                        f"Could not fetch Celery task progress for {current_processing.celery_task_id}: {str(e)}"
                    )

            job = current_processing.job
            # Attach model names to the agent progress dicts so the FE can show
            # which model each agent is running. Tolerant of dict-or-other shape.
            if isinstance(agent1_progress, dict):
                agent1_progress = {**agent1_progress, "model_name": job.ai1_model_name}
            if isinstance(agent2_progress, dict):
                agent2_progress = {**agent2_progress, "model_name": job.ai2_model_name}
            current_processing_data = {
                "job_id": job.id,
                "job_name": job.name,
                "project_name": (
                    job.project.project_name if job.project else None
                ),
                "language_pair": (
                    f"{job.source_language.code} - {job.target_language.code}"
                    if job.source_language and job.target_language
                    else None
                ),
                "started_at": current_processing.started_at,
                "position": current_processing.position,
                "total_segments": total_segments,
                "completed_segments": completed,
                "pending_segments": pending,
                "percentage": percentage,
                "eta_minutes": eta_minutes,
                "agent1": agent1_progress,
                "agent2": agent2_progress,
                # AI processing status from Job model (paused / model_failed / in-progress / etc.)
                "ai_processing_status": getattr(job, "ai_processing_status", None),
                "ai_failure_reason": getattr(job, "ai_failure_reason", None),
                "ai_failure_model": getattr(job, "ai_failure_model", None),
            }

        return {
            "total_pending": stats["total_pending"] or 0,
            "total_processing": stats["total_processing"] or 0,
            "total_completed": stats["total_completed"] or 0,
            "total_failed": stats["total_failed"] or 0,
            "current_processing": current_processing_data,
            "next_in_queue": cls.objects.filter(status="pending").count(),
        }

    @classmethod
    def cleanup_old_entries(cls, days=7):
        """
        Clean up old completed/failed entries

        Args:
            days: Number of days to keep completed/failed entries
        """
        cutoff_date = timezone.now() - timezone.timedelta(days=days)

        old_entries = cls.objects.filter(
            status__in=["completed", "failed"], completed_at__lt=cutoff_date
        )

        count = old_entries.count()
        old_entries.delete()

        return count


class FailedAIProcessing(models.Model):
    """
    Model to store failed AI processing attempts for tracking and analysis
    """

    FAILURE_TYPE_CHOICES = [
        ("celery_error", "Celery Error"),
        ("sigsegv", "Segmentation Fault"),
        ("timeout", "Timeout"),
        ("model_error", "AI Model Error"),
        ("missing_model", "Missing AI Model"),
        ("data_error", "Data Processing Error"),
        ("unknown", "Unknown Error"),
    ]

    # Job relationship
    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="failed_ai_processing_records",
        help_text="Job that failed AI processing",
    )

    # Queue entry relationship (optional)
    queue_entry = models.ForeignKey(
        "AIProcessingQueue",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="failed_records",
        help_text="Queue entry associated with this failure",
    )

    # Failure details
    failure_type = models.CharField(
        max_length=50,
        choices=FAILURE_TYPE_CHOICES,
        default="unknown",
        help_text="Type of failure that occurred",
    )

    error_message = models.TextField(help_text="Detailed error message or stack trace")

    celery_task_id = models.CharField(
        max_length=255, blank=True, null=True, help_text="Celery task ID if available"
    )

    # Processing context
    segments_total = models.IntegerField(
        default=0, help_text="Total number of segments in the job"
    )

    segments_processed = models.IntegerField(
        default=0, help_text="Number of segments processed before failure"
    )

    segments_failed = models.IntegerField(
        default=0, help_text="Number of segments that failed"
    )

    processing_duration = models.FloatField(
        null=True,
        blank=True,
        help_text="Duration of processing before failure (in minutes)",
    )

    # Retry information
    retry_count = models.IntegerField(
        default=0, help_text="Number of times this job has been retried"
    )

    is_retried = models.BooleanField(
        default=False, help_text="Whether this failure was retried"
    )

    retry_succeeded = models.BooleanField(
        default=False, help_text="Whether the retry was successful"
    )

    # Timestamps
    failed_at = models.DateTimeField(
        auto_now_add=True, help_text="When the failure occurred"
    )

    retried_at = models.DateTimeField(
        null=True, blank=True, help_text="When the retry was attempted"
    )

    # Additional context
    system_info = models.JSONField(
        default=dict,
        blank=True,
        help_text="System information at time of failure (optional)",
    )

    class Meta:
        db_table = "lqa_failed_ai_processing"
        ordering = ["-failed_at"]
        indexes = [
            models.Index(fields=["job", "-failed_at"]),
            models.Index(fields=["failure_type", "-failed_at"]),
            models.Index(fields=["is_retried", "-failed_at"]),
        ]
        verbose_name = "Failed AI Processing"
        verbose_name_plural = "Failed AI Processing Records"

    def __str__(self):
        return f"Failed AI Processing: Job {self.job.id} - {self.failure_type} at {self.failed_at}"

    @classmethod
    def log_failure(cls, job, error_message, failure_type="unknown", **kwargs):
        """
        Log a failed AI processing attempt

        Args:
            job: Job instance that failed
            error_message: Error message or stack trace
            failure_type: Type of failure
            **kwargs: Additional context (celery_task_id, segments_total, etc.)

        Returns:
            FailedAIProcessing instance
        """
        return cls.objects.create(
            job=job, error_message=error_message, failure_type=failure_type, **kwargs
        )
