from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone

from apps.common.identifiers import assign_uuid_if_missing


class QualityFramework(models.Model):
    SCORING_MODEL_CHOICES = [
        ("EPT", "EPT"),  # Model B — Pure EPT (no percent)
        ("PERCENTAGE", "PERCENTAGE"),  # Model A — Linear Percent
    ]

    REPEATED_ERROR_SEVERITY_POLICY_CHOICES = [
        ("neutral", "Neutral"),
        ("original", "Original severity"),
    ]

    NORMALIZATION_TYPE_CHOICES = [
        ("per_1000_words", "per_1000_words"),
        ("per_100_segments", "per_100_segments"),
        ("none", "none"),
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
    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="quality_frameworks",
        help_text="Client that owns this framework",
    )
    name = models.CharField(max_length=255)
    description = models.TextField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    severity_weights = models.JSONField(
        default=dict, help_text="Mapping of severity levels to weights"
    )
    repeated_error_severity_policy = models.CharField(
        max_length=16,
        choices=REPEATED_ERROR_SEVERITY_POLICY_CHOICES,
        default="neutral",
        help_text="How repeated instances of the same error should be scored",
    )
    scoring_model = models.CharField(
        max_length=20, choices=SCORING_MODEL_CHOICES, default="EPT"
    )
    normalization_type = models.CharField(
        max_length=32, choices=NORMALIZATION_TYPE_CHOICES, default="per_1000_words"
    )
    normalization_factor = models.PositiveIntegerField(default=1000)
    pass_threshold = models.FloatField(
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)]
    )
    max_ept = models.FloatField(null=True, blank=True)
    is_default = models.BooleanField(default=False)

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "quality_frameworks"
        constraints = [
            models.UniqueConstraint(
                fields=["client"],
                condition=models.Q(is_default=True),
                name="unique_default_framework_per_client",
            )
        ]
        indexes = [
            models.Index(fields=["client", "is_default"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.client_id})"

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)


class JobQualitySnapshot(models.Model):
    job = models.OneToOneField(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="quality_snapshot",
        help_text="Snapshot of the quality framework applied at creation time",
    )
    framework_snapshot = models.JSONField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "job_quality_snapshot"

    def __str__(self) -> str:
        return f"JobQualitySnapshot(job_id={self.job_id})"


class QualityResult(models.Model):
    STAGE_CHOICES = [
        ("ai_processing", "ai_processing"),
        ("reviewer_1", "reviewer_1"),
        ("translator", "translator"),
        ("reviewer_2", "reviewer_2"),
        ("arbitrator", "arbitrator"),
    ]

    job = models.ForeignKey(
        "jobs.Job", on_delete=models.CASCADE, related_name="quality_results"
    )
    framework = models.ForeignKey(
        QualityFramework, on_delete=models.PROTECT, related_name="results"
    )
    stage = models.CharField(max_length=16, choices=STAGE_CHOICES)
    model_type = models.CharField(
        max_length=20, choices=QualityFramework.SCORING_MODEL_CHOICES
    )

    wep = models.FloatField(default=0.0)
    ept = models.FloatField(default=0.0)
    score_percent = models.FloatField(null=True, blank=True)
    is_pass = models.BooleanField(default=False)
    details = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "quality_results"
        constraints = [
            models.UniqueConstraint(
                fields=["job", "stage"], name="unique_quality_result_per_job_stage"
            )
        ]
        indexes = [
            models.Index(fields=["job", "stage"]),
            models.Index(fields=["updated_at"]),
        ]

    def __str__(self) -> str:
        return f"QualityResult(job_id={self.job_id}, stage={self.stage})"
