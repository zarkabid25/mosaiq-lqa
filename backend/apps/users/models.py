from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models
from django.utils import timezone

from apps.common.identifiers import assign_uuid_if_missing


class ROLE_CHOICES(models.TextChoices):
    PROJECT_MANAGER = "project_manager", "Project Manager"
    LINGUISTIC = "linguist", "Linguist"
    ADMIN = "admin", "Admin"  # Keep admin for system administration


class STATUS_CHOICES(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"
    INVITED = "invited", "Invited"


class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)

        if password:
            user.set_password(password)
        else:
            # Set unusable password for users who will set password via email
            user.set_unusable_password()

        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", ROLE_CHOICES.ADMIN)
        if not password:
            raise ValueError("Superuser must have a password")
        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True, verbose_name="Email Address", db_index=True)
    uuid = models.CharField(
        max_length=8,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
        editable=False,
        help_text="Opaque 8-char base62 public identifier (auto-generated).",
    )
    display_name = models.CharField(max_length=100, blank=True, null=True)
    first_name = models.CharField(max_length=50, blank=True, null=True)
    last_name = models.CharField(max_length=50, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES.choices,
        default=ROLE_CHOICES.PROJECT_MANAGER,
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES.choices, default=STATUS_CHOICES.ACTIVE
    )

    # Password reset fields
    reset_token = models.CharField(max_length=128, null=True, blank=True, db_index=True)
    reset_expires_at = models.DateTimeField(null=True, blank=True)

    # Override the groups field to use custom related_name
    groups = models.ManyToManyField(
        "auth.Group",
        verbose_name="groups",
        blank=True,
        help_text="The groups this user belongs to. A user will get all permissions granted to each of their groups.",
        related_name="custom_user_set",
        related_query_name="custom_user",
    )

    # Override the user_permissions field to use custom related_name
    user_permissions = models.ManyToManyField(
        "auth.Permission",
        verbose_name="user permissions",
        blank=True,
        help_text="Specific permissions for this user.",
        related_name="custom_user_set",
        related_query_name="custom_user",
    )

    objects = CustomUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        db_table = "users_customuser"
        verbose_name = "User"
        verbose_name_plural = "Users"
        ordering = ["email"]

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        super().save(*args, **kwargs)

    # Role-based permission methods
    def is_project_manager(self):
        """Check if user is a Project Manager"""
        return self.role == ROLE_CHOICES.PROJECT_MANAGER

    def is_translator(self):
        """Check if user is a Translator"""
        # Backward compatibility: treat legacy 'translator' and 'reviewer' as linguistic
        return self.role in [
            getattr(ROLE_CHOICES, "LINGUISTIC", "linguist"),
            "translator",
            "reviewer",
        ]

    def is_reviewer(self):
        """Check if user is a Reviewer"""
        # Backward compatibility: treat legacy 'reviewer' and 'translator' as linguistic
        return self.role in [
            getattr(ROLE_CHOICES, "LINGUISTIC", "linguist"),
            "reviewer",
            "translator",
        ]

    def is_admin(self):
        """Check if user is an Admin"""
        return self.role == ROLE_CHOICES.ADMIN

    def can_view_all_users(self):
        """Check if user can view all users in the system"""
        return self.is_project_manager() or self.is_admin() or self.is_staff

    def can_view_all_projects(self):
        """Check if user can view all projects"""
        return self.is_project_manager() or self.is_admin() or self.is_staff

    def can_view_all_jobs(self):
        """Check if user can view all jobs"""
        return self.is_project_manager() or self.is_admin() or self.is_staff

    def can_create_jobs(self):
        """Check if user can create new jobs"""
        return self.is_project_manager() or self.is_admin() or self.is_staff

    def can_add_clients(self):
        """Check if user can add new clients"""
        return self.is_project_manager() or self.is_admin() or self.is_staff

    def can_add_users(self):
        """Check if user can add new users"""
        return self.is_project_manager() or self.is_admin() or self.is_staff

    def can_view_assigned_items_only(self):
        """Check if user has read-only access to assigned items only"""
        return self.is_translator() or self.is_reviewer()

    def get_display_name(self) -> str:
        return (
            self.display_name
            or f"{self.first_name or ''} {self.last_name or ''}".strip()
            or self.email
        )
