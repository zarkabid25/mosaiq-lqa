from django.contrib.auth import get_user_model
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.ai_providers.models import AIProvider
from apps.common.identifiers import assign_uuid_if_missing, assign_slug_if_missing
from apps.common.managers import SoftDeleteManager, AllObjectsManager
from apps.languages.models import Language
from apps.projects.models import Project
from apps.quality.models import QualityFramework
from apps.style_guide.models import StyleGuideConfig
from apps.term_base.models import TermBaseConfig
from apps.translation_memory.models import TranslationMemoryConfig

User = get_user_model()


class Job(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("ready", "Ready to Start"),
        ("running", "Running"),
        ("ai1_processing", "AI1 Processing"),
        ("ai2_processing", "AI2 Processing"),
        ("ai_completed", "AI Processing Completed"),
        ("ai_failed", "AI Processing Failed"),
        ("reviewer1", "Reviewer 1"),
        ("translator", "Translator"),
        ("reviewer2", "Reviewer 2"),
        ("arbitrator", "Arbitrator"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
        ("paused", "Paused"),
    ]

    STAGE_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("getting_ready", "Getting Ready"),
        ("assigned", "Assigned"),
        ("in-progress", "In Progress"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("skipped", "Skipped"),
        ("paused", "Paused"),
        ("model_failed", "Model Failed"),
    ]

    STAGE_CHOICES = [
        ("ai1_processing", "AI1 Processing"),
        ("ai2_processing", "AI2 Processing"),
        ("reviewer", "Reviewer"),
        ("translator", "Translator"),
        ("arbitrator", "Arbitrator"),
    ]

    # In your Job model — REPLACE the old JOB_CREATION_STEPS with this:
    JOB_CREATION_STEPS = [
        ("file_uploaded", "File & Columns"),
        ("job_detailed_completed", "Basic Information"),
        ("term_base_completed", "Term Base"),
        ("style_guide_completed", "Style Guide"),
        ("quality_framework_completed", "Quality Framework"),
        ("workflow_completed", "Team Assignment"),
        ("ai_configuration_completed", "AI Agents"),
    ]
    # And fix default:
    current_step = models.CharField(
        max_length=200,
        choices=JOB_CREATION_STEPS,
        default="job_detailed_completed",
        help_text=(
            "Current step in the job creation process. Also written by "
            "the AI pipeline (apps/lqa/tasks.ai_processing_task) with "
            "live phase strings like 'Agent-1 processing N/M segments' "
            "or 'Agent-1 done. K errors found. Starting Agent-2 review' "
            "so the M-Editor status translator can distinguish ai_1 vs "
            "ai_2 phase. Widened from 50 → 200 to fit those phase "
            "strings; the `choices` are only hints for the wizard."
        ),
    )

    # Add this new field to track completed steps properly
    completed_steps = ArrayField(
        models.CharField(max_length=50),
        default=list,
        blank=True,
        help_text="List of completed step keys",
    )
    initial_row_number = models.IntegerField(default=0)
    final_row_number = models.IntegerField(default=0)
    percentage = models.FloatField(
        default=0,
        help_text="Percentage of segments to process (1-100). Used when all_segment=False as alternative to row range.",
    )
    number_of_words = models.IntegerField(
        default=0,
        help_text="Max number of words to process. Segments are included until this word limit is reached.",
    )
    all_segment = models.BooleanField(default=False, null=True, blank=True)
    wizard_progress = models.IntegerField(default=0, help_text="Wizard completion %")
    is_draft = models.BooleanField(default=True, help_text="Is this a draft job")
    skip_term_base = models.BooleanField(
        default=False, help_text="User skipped term base selection"
    )
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, related_name="user", null=True, blank=True
    )

    # Job team members (optional)
    reviewer = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="reviewer_jobs",
        null=True,
        blank=True,
        help_text="User assigned as reviewer for this job",
    )

    translator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="translator_jobs",
        null=True,
        blank=True,
        help_text="User assigned as translator for this job",
    )

    arbitrator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="arbitrator_jobs",
        null=True,
        blank=True,
        help_text="User assigned as arbitrator for this job",
    )

    source_language = models.ForeignKey(
        Language,
        on_delete=models.SET_NULL,
        related_name="job_source_language",
        null=True,
        blank=True,
    )
    target_language = models.ForeignKey(
        Language,
        on_delete=models.SET_NULL,
        related_name="job_target_language",
        null=True,
        blank=True,
    )

    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        related_name="jobs",
        help_text="Project that this job belongs to",
        null=True,
        blank=True,
    )

    # Style Guide and Term Base Configuration
    style_guide = models.ForeignKey(
        StyleGuideConfig,
        on_delete=models.SET_NULL,
        related_name="jobs",
        null=True,
        blank=True,
        help_text="Style guide configuration for this job",
    )

    term_base = models.ForeignKey(
        TermBaseConfig,
        on_delete=models.SET_NULL,
        related_name="jobs",
        null=True,
        blank=True,
        help_text="Term base configuration for this job",
    )

    translation_memory = models.ForeignKey(
        TranslationMemoryConfig,
        on_delete=models.SET_NULL,
        related_name="jobs",
        null=True,
        blank=True,
        help_text="Translation Memory ('References') for AI consistency on this job",
    )

    quality_framework = models.ForeignKey(
        QualityFramework,
        on_delete=models.SET_NULL,
        related_name="jobs",
        null=True,
        blank=True,
        help_text="Quality framework applied to this job",
    )

    # AI provider and model configuration for dual AI agents
    # Provider FK - used to get API key
    ai1_provider = models.ForeignKey(
        AIProvider,
        on_delete=models.SET_NULL,
        related_name="jobs_as_ai1_provider",
        null=True,
        blank=True,
        help_text="First AI provider for this job",
    )

    ai2_provider = models.ForeignKey(
        AIProvider,
        on_delete=models.SET_NULL,
        related_name="jobs_as_ai2_provider",
        null=True,
        blank=True,
        help_text="Second AI provider for this job",
    )

    # Model names - stored as strings (e.g., "gpt-4", "claude-opus-4.5")
    ai1_model_name = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="First AI model name (e.g., 'gpt-4', 'claude-opus-4.5')",
    )

    ai2_model_name = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Second AI model name (e.g., 'gpt-4', 'claude-opus-4.5')",
    )

    # File upload and column configuration
    file_upload = models.ForeignKey(
        "lqa.FileUpload",
        on_delete=models.SET_NULL,
        related_name="jobs",
        null=True,
        blank=True,
        help_text="File upload from LQA module",
    )

    source_column = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Source column name for translation",
    )

    target_column = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Target column name for translation",
    )

    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(null=True, blank=True)

    uuid = models.CharField(
        max_length=8,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
        editable=False,
        help_text="Opaque 8-char base62 public identifier (auto-generated).",
    )
    result_file_uuid = models.CharField(
        max_length=8,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
        editable=False,
        help_text=(
            "Opaque 8-char base62 identifier for the AI result file. "
            "Independent of `uuid` so the M-Editor `response_file_id` is "
            "visually + semantically distinct from `jobId`. Set at "
            "M-Editor job-creation time; null for internal-flow jobs."
        ),
    )
    slug = models.SlugField(
        max_length=120,
        unique=True,
        null=True,
        blank=True,
        help_text="Human-readable URL-safe slug (auto-generated from name).",
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        help_text="Status of the job",
    )

    stages = models.CharField(
        max_length=20,
        choices=STAGE_CHOICES,
        default="ai1_processing",
        help_text="Current stage of the job processing",
    )

    # Individual stage statuses
    ai_processing_status = models.CharField(
        max_length=20,
        choices=STAGE_STATUS_CHOICES,
        default="pending",
        help_text="Status of AI Processing stage",
    )

    reviewer_1_status = models.CharField(
        max_length=20,
        choices=STAGE_STATUS_CHOICES,
        default="pending",
        help_text="Status of Reviewer 1 stage",
    )

    translator_status = models.CharField(
        max_length=20,
        choices=STAGE_STATUS_CHOICES,
        default="pending",
        help_text="Status of Translator stage",
    )

    reviewer_2_status = models.CharField(
        max_length=20,
        choices=STAGE_STATUS_CHOICES,
        default="pending",
        help_text="Status of Reviewer 2 stage",
    )

    arbitrator_status = models.CharField(
        max_length=20,
        choices=STAGE_STATUS_CHOICES,
        default="pending",
        help_text="Status of Arbitrator stage",
    )

    total_words_count = models.IntegerField(
        null=True, blank=True, help_text="Total word count of source text in the job"
    )

    # Cost tracking — estimated vs actual
    estimated_cost = models.DecimalField(
        max_digits=10, decimal_places=4, null=True, blank=True,
        help_text="Estimated cost in USD before processing (from cost estimation API)",
    )
    actual_cost = models.DecimalField(
        max_digits=10, decimal_places=4, null=True, blank=True,
        help_text="Actual cost in USD after processing (calculated from token usage)",
    )
    actual_input_tokens = models.IntegerField(
        null=True, blank=True,
        help_text="Total input tokens consumed during AI processing",
    )
    actual_output_tokens = models.IntegerField(
        null=True, blank=True,
        help_text="Total output tokens consumed during AI processing",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # AI Processing Task ID for monitoring
    ai_processing_task_id = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Celery task ID for AI processing monitoring",
    )

    # Concurrency for async LLM calls (asyncio.Semaphore value).
    # Critical for performance — higher = more parallel LLM calls.
    # getattr(job, "ai_batch_size", 50) already references this field;
    # without it every job fell back to 50 (causing 4h runtimes).
    ai_batch_size = models.IntegerField(
        default=700,
        help_text="Max concurrent LLM calls per agent pass (asyncio.Semaphore). Higher = faster but uses more API quota.",
    )

    # Stores last AI failure reason (model name + error) for model_failed status
    ai_failure_reason = models.TextField(
        null=True,
        blank=True,
        help_text="Reason for last AI model failure (model name, error message)",
    )
    ai_failure_model = models.CharField(
        max_length=200,
        null=True,
        blank=True,
        help_text="The exact model name that failed (e.g. 'claude-3-opus-20240229')",
    )

    processing_log_report = models.FileField(
        upload_to="job_reports/",
        null=True,
        blank=True,
        help_text="Path to the generated processing log report file",
    )

    last_audible_synced_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text=(
            "Timestamp of the last successful outbound sync to the MQM Audible "
            "partner. Stamped by mqm_audible_apis.tasks._handle_partner_response "
            "on 2xx for job-scoped notifications. Used by the MQM Audible "
            "dashboard to drive the 'Last synced' + 'Connected' chips."
        ),
    )

    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deleted_jobs",
    )

    class Meta:
        db_table = "jobs"
        verbose_name = "Job"
        verbose_name_plural = "Jobs"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        assign_slug_if_missing(self, self.name)
        super().save(*args, **kwargs)

    # Managers
    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    def soft_delete(self, deleted_by=None):
        """Soft delete job"""
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.deleted_by = deleted_by
        self.status = "deleted"
        self.save()

        for config in self.job_agent_config.all():
            config.is_deleted = True
            config.deleted_at = timezone.now()
            config.save()

    def restore(self):
        """Restore soft deleted job"""
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None
        self.save()

        # Restore associated job agent configs
        for config in self.job_agent_config.all():
            config.is_deleted = False
            config.deleted_at = None
            config.save()

    def get_stage_status(self, stage_name):
        """Get status of a specific stage"""
        status_field = f"{stage_name}_status"
        if hasattr(self, status_field):
            return getattr(self, status_field)
        return None

    def set_stage_status(self, stage_name, status):
        """Set status of a specific stage"""
        status_field = f"{stage_name}_status"
        if hasattr(self, status_field):
            setattr(self, status_field, status)
            self.save()
            return True
        return False

    def get_all_stage_statuses(self):
        """Get all stage statuses as a dictionary"""
        return {
            "ai_processing": self.ai_processing_status,
            "reviewer_1": self.reviewer_1_status,
            "translator": self.translator_status,
            "reviewer_2": self.reviewer_2_status,
            "arbitrator": self.arbitrator_status,
        }

    def is_stage_completed(self, stage_name):
        """Check if a specific stage is completed"""
        return self.get_stage_status(stage_name) == "completed"

    def is_stage_failed(self, stage_name):
        """Check if a specific stage has failed"""
        return self.get_stage_status(stage_name) == "failed"

    def is_stage_in_progress(self, stage_name):
        """Check if a specific stage is in progress"""
        return self.get_stage_status(stage_name) == "in-progress"

    def get_current_stage_status(self):
        """Get status of the current stage"""
        stage_mapping = {
            "ai1_processing": "ai_processing",
            "ai2_processing": "ai_processing",
            "reviewer1": "reviewer_1",
            "Reviewer 1": "reviewer_1",
            "translator": "translator",
            "Translator": "translator",
            "reviewer2": "reviewer_2",
            "Reviewer 2": "reviewer_2",
            "arbitrator": "arbitrator",
            "Arbitrator": "arbitrator",
        }
        current_stage = stage_mapping.get(self.stages, self.stages)
        return self.get_stage_status(current_stage)

    def move_to_next_stage(self):
        """Move to the next stage in the workflow"""
        stage_flow = [
            "ai1_processing",
            "ai2_processing",
            "reviewer1",
            "translator",
            "reviewer2",
            "arbitrator",
        ]

        try:
            current_index = stage_flow.index(self.stages)
            if current_index < len(stage_flow) - 1:
                # Mark current stage as completed
                self.set_stage_status(self.stages, "completed")
                # Move to next stage
                self.stages = stage_flow[current_index + 1]
                # Set next stage to in-progress
                self.set_stage_status(self.stages, "in-progress")
                self.save()
                return True
        except ValueError:
            pass
        return False

    def _is_job_detailed_step_complete(self):
        """
        Check if the 'Basic Information' (job_detailed_completed) step is fully completed.
        Requires:
        - source & target language
        - source & target column
        - AND either:
            - all_segment=True
            - OR both initial_row_number and final_row_number are valid
            - OR percentage is valid (1-100)
            - OR number_of_words is valid (> 0)
        """
        base_required = all(
            [
                self.source_language_id,
                self.target_language_id,
                self.source_column,
                self.target_column,
            ]
        )

        if not base_required:
            return False

        # Now check segment selection
        if self.all_segment:
            return True

        # Valid row range
        if (
            self.initial_row_number is not None
            and self.final_row_number is not None
            and self.initial_row_number > 0
            and self.final_row_number >= self.initial_row_number
        ):
            return True

        # Valid percentage
        if self.percentage and 0 < self.percentage <= 100:
            return True

        # Valid number of words
        if self.number_of_words and self.number_of_words > 0:
            return True

        return False

    def update_wizard_state(self):
        # Get data from serializer context if available
        data = (
            getattr(self, "_incoming_data", {})
            if hasattr(self, "_incoming_data")
            else {}
        )

        steps = [
            ("file_uploaded", bool(self.file_upload_id)),
            ("job_detailed_completed", self._is_job_detailed_step_complete()),
            ("term_base_completed", bool(self.term_base_id) or self.skip_term_base),
            ("style_guide_completed", bool(self.style_guide_id)),
            ("quality_framework_completed", bool(self.quality_framework_id)),
            (
                "workflow_completed",
                bool(self.reviewer_id or self.translator_id or self.arbitrator_id),
            ),
            (
                "ai_configuration_completed",
                bool(self.ai1_model_name and self.ai2_model_name),
            ),
        ]

        self.completed_steps = [key for key, done in steps if done]
        all_keys = [s[0] for s in self.JOB_CREATION_STEPS]

        total_steps = len(steps)
        completed_count = len(self.completed_steps)

        # Required steps (excluding optional style_guide_completed and workflow_completed)
        required_steps = [
            "file_uploaded",
            "job_detailed_completed",
            "term_base_completed",
            "quality_framework_completed",
            "ai_configuration_completed",
        ]
        required_completed = all(
            step in self.completed_steps for step in required_steps
        )

        if required_completed:
            self.is_draft = False
            self.status = "ready"
            self.current_step = "completed"
            self.wizard_progress = 100
        else:
            self.is_draft = True
            self.status = "pending"
            try:
                next_idx = (
                    self.completed_steps
                    and (all_keys.index(self.completed_steps[-1]) + 1)
                    or 0
                )
                self.current_step = (
                    all_keys[next_idx] if next_idx < len(all_keys) else all_keys[-1]
                )
            except:
                self.current_step = "file_uploaded"
            self.wizard_progress = int((completed_count / total_steps) * 100)

        self.save(
            update_fields=[
                "completed_steps",
                "current_step",
                "is_draft",
                "status",
                "wizard_progress",
            ]
        )

    def set_current_stage_status(self, status):
        """Set status of the current stage"""
        stage_mapping = {
            "ai1_processing": "ai_processing",
            "ai2_processing": "ai_processing",
            "reviewer1": "reviewer_1",
            "Reviewer 1": "reviewer_1",
            "translator": "translator",
            "Translator": "translator",
            "reviewer2": "reviewer_2",
            "Reviewer 2": "reviewer_2",
            "arbitrator": "arbitrator",
            "Arbitrator": "arbitrator",
        }
        current_stage = stage_mapping.get(self.stages, self.stages)
        return self.set_stage_status(current_stage, status)

    def can_submit(self):
        """Check if job is ready for final submission"""
        required = [
            self.source_language_id,
            self.target_language_id,
            self.file_upload_id,
            self.source_column,
            self.target_column,
            self.ai1_provider_id,
            self.ai1_model_name,
            self.ai2_provider_id,
            self.ai2_model_name,
            self.quality_framework_id,  # ← NOW REQUIRED
        ]
        return all(required) and self.project_id and self.name


class JobAgentConfig(models.Model):
    """
    Configuration model for Job Agent.

    This model stores the configuration settings for the Job Agent, including
    the agent's name, description, and any specific settings required for its operation.
    """

    job = models.ForeignKey(
        Job,
        on_delete=models.SET_NULL,
        related_name="job_agent_config",
        help_text="Job associated with this Job Agent configuration",
        null=True,
        blank=True,
    )

    provider = models.ForeignKey(
        AIProvider,
        on_delete=models.SET_NULL,
        related_name="job_agent_provider",
        null=True,
        blank=True,
        help_text="AI provider that offers this Job Agent",
    )

    model_name = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="AI model name used by this Job Agent (e.g., 'gpt-4', 'claude-opus-4.5')",
    )

    agent_type = models.CharField(
        max_length=20,
        choices=[
            ("primary", "Primary"),
            ("secondary", "Secondary"),
            ("tertiary", "Tertiary"),
            ("custom", "Custom"),
        ],
        default="primary",
        help_text="Type of agent (Primary, Secondary, etc.)",
    )

    settings = models.JSONField(
        default=dict, help_text="Configuration settings for the Job Agent"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deleted_job_agent_configs",
    )

    def clean(self):
        """Custom validation"""
        super().clean()

        # Check if there's already a primary agent for this job
        if self.agent_type == "primary":
            existing_configs = JobAgentConfig.objects.filter(job=self.job)
            if existing_configs.exists() and existing_configs.first().id != self.id:
                raise ValidationError("A job can only have one primary agent")

    class Meta:
        db_table = "job_agent_configs"
        verbose_name = "Job Agent Configuration"
        verbose_name_plural = "Job Agent Configurations"

    # Managers
    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    def save(self, *args, **kwargs):
        """Override save to perform validation"""
        self.full_clean()
        super().save(*args, **kwargs)


class JobLog(models.Model):
    LOG_LEVELS = [
        ("DEBUG", "Debug"),
        ("INFO", "Info"),
        ("WARNING", "Warning"),
        ("ERROR", "Error"),
        ("CRITICAL", "Critical"),
    ]

    STEP_CHOICES = [
        ("config", "Configuration Loading"),
        ("parsing", "File Parsing"),
        ("filtering", "Applying Filters"),
        ("termbase", "Termbase Processing"),
        ("style_guide", "Style Guide Loading"),
        ("agent1", "First LQA Pass"),
        ("agent2", "Review Pass"),
        ("output", "Output Generation"),
        ("finalize", "Finalization"),
        ("error_recovery", "Error Recovery"),
        ("cleanup", "Cleanup"),
        # Lifecycle events
        ("job_initiated", "Job Initiated"),
        ("job_queued", "Job Queued"),
        ("job_started", "Job Processing Started"),
        ("job_paused", "Job Paused"),
        ("job_resumed", "Job Resumed"),
        ("job_completed", "Job Completed"),
        ("job_failed", "Job Failed"),
        ("job_cancelled", "Job Cancelled"),
        ("model_switched", "AI Model Switched"),
        ("checkpoint_saved", "Checkpoint Saved"),
        ("progress_saved", "Progress Saved to DB"),
        ("report_generated", "Report Generated"),
    ]

    job = models.ForeignKey(
        "Job", on_delete=models.SET_NULL, null=True, blank=True, related_name="logs"
    )

    level = models.CharField(max_length=10, choices=LOG_LEVELS)
    message = models.TextField()
    step = models.CharField(max_length=50, choices=STEP_CHOICES, blank=True)
    details = models.JSONField(default=dict, blank=True)

    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acted_logs",
        help_text="User who triggered this action (start, pause, resume, etc.)",
    )
    agent_identifier = models.CharField(
        max_length=20,
        blank=True,
        default="",
        help_text="Which AI agent: agent1, agent2, or system",
    )

    # Soft delete fields
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deleted_logs",
    )

    # Audit fields
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_logs",
    )

    # Managers
    objects = SoftDeleteManager()  # Default manager excludes deleted
    all_objects = AllObjectsManager()  # Includes deleted records

    class Meta:
        db_table = "job_logs"
        verbose_name = "Job Log"
        verbose_name_plural = "Job Logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["job", "level", "is_deleted"]),
            models.Index(fields=["step", "is_deleted"]),
            models.Index(fields=["created_at", "is_deleted"]),
            models.Index(fields=["is_deleted", "deleted_at"]),
        ]

    def __str__(self):
        job_name = self.job.name if self.job else "Unknown Job"
        return f"[{self.level}] {job_name} - {self.step}: {self.message[:50]}"

    def soft_delete(self, deleted_by=None):
        """Soft delete the log entry"""
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.deleted_by = deleted_by
        self.save()

    def restore(self):
        """Restore a soft-deleted log entry"""
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None
        self.save()

    def hard_delete(self):
        """Permanently delete the log entry"""
        super().delete()

    @property
    def is_soft_deleted(self):
        return self.is_deleted

    @property
    def job_name(self):
        return self.job.name if self.job else "Deleted Job"
