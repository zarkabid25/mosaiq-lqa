from django.db import models
from django.utils import timezone
from apps.clients.models import ClientProfile
from apps.common.identifiers import assign_uuid_if_missing, assign_slug_if_missing
from apps.languages.models import Language
from apps.projects.choices.Project import STATUS_CHOICES
from django.contrib.auth import get_user_model
from apps.common.managers import SoftDeleteManager, AllObjectsManager

User = get_user_model()


class ProjectType(models.TextChoices):
    NORMAL = "normal", "Normal"
    MQM_BOOKS = "mqm_books", "MQM Books"


class Project(models.Model):
    id = models.BigAutoField(primary_key=True)
    project_name = models.CharField(max_length=255)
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
        help_text="Human-readable URL-safe slug (auto-generated from project_name).",
    )
    description = models.TextField(null=True, blank=True)
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="projects"
    )
    client = models.ForeignKey(
        ClientProfile,
        on_delete=models.SET_NULL,
        related_name="projects",
        null=True,
        blank=True,
    )
    source_languages = models.ManyToManyField(
        Language, related_name="projects_as_source"
    )
    target_languages = models.ManyToManyField(
        Language, related_name="projects_as_target"
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES.choices, default=STATUS_CHOICES.ACTIVE
    )
    project_type = models.CharField(
        max_length=20,
        choices=ProjectType.choices,
        default=ProjectType.NORMAL,
        db_index=True,
    )
    tms_source = models.CharField(
        max_length=32,
        null=True,
        blank=True,
        choices=[("m_editor", "M-Editor"), ("content_quo", "ContentQuo")],
        help_text=(
            "Origin system for the tms_*_id (e.g. 'content_quo'). Disambiguates "
            "external integrations that share the tms_project_id column. Null for "
            "non-external projects. No standalone index — lookups go through the "
            "already-indexed tms_project_id."
        ),
    )
    tms_project_id = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        help_text=(
            "External TMS project identifier (e.g. M-Editor's projectId). "
            "Null for non-M-Editor projects. Used to resolve incoming "
            "M-Editor requests to internal Project rows."
        ),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Soft delete fields
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deleted_projects",
    )

    def __str__(self):
        return self.project_name

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        assign_slug_if_missing(self, self.project_name)
        super().save(*args, **kwargs)

    class Meta:
        db_table = "projects"
        verbose_name = "Project"
        verbose_name_plural = "Projects"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tms_project_id"],
                condition=models.Q(tms_project_id__isnull=False),
                name="unique_tms_project_id_when_present",
            ),
        ]

    # Managers
    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    def soft_delete(self, deleted_by=None):
        """Soft delete config and all associated jobs"""
        for job in self.jobs.all():
            job.soft_delete(deleted_by=deleted_by)
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.deleted_by = deleted_by
        self.status = "deleted"
        self.save()
