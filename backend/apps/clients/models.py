from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import RegexValidator
from apps.common.identifiers import assign_uuid_if_missing, assign_slug_if_missing
from apps.common.managers import SoftDeleteManager, AllObjectsManager
from django.utils import timezone
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager

User = get_user_model()


class Client(models.Model):
    name = models.CharField(
        max_length=255,
        validators=[
            RegexValidator(
                regex=r"^[\w\s-]+$",
                message="Name can only contain letters, numbers, spaces, and hyphens",
            )
        ],
    )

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
        help_text="Human-readable URL-safe slug (auto-generated from name).",
    )

    is_active = models.BooleanField(default=True)
    tms_source = models.CharField(
        max_length=32,
        null=True,
        blank=True,
        choices=[("m_editor", "M-Editor"), ("content_quo", "ContentQuo")],
        help_text=(
            "Origin system for the tms_*_id (e.g. 'content_quo'). Disambiguates "
            "external integrations that share the tms_client_id column. Null for "
            "non-external clients. No standalone index — lookups go through the "
            "already-indexed tms_client_id."
        ),
    )
    tms_client_id = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
        help_text=(
            "External TMS client identifier (e.g. M-Editor's clientId). "
            "Null for non-M-Editor clients. Used to resolve incoming "
            "M-Editor requests to internal Client rows."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    # Managers
    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        db_table = "clients"
        ordering = ["-created_at"]
        verbose_name = "Client"
        verbose_name_plural = "Clients"
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=models.Q(is_deleted=False, is_active=True),
                name="unique_active_client_name",
            ),
            models.UniqueConstraint(
                fields=["tms_client_id"],
                condition=models.Q(tms_client_id__isnull=False),
                name="unique_tms_client_id_when_present",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        assign_uuid_if_missing(self)
        assign_slug_if_missing(self, self.name)
        super().save(*args, **kwargs)

    def soft_delete(self):
        """Soft delete the client"""
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.is_active = False
        self.save()
        # Also soft delete all associated client profiles
        self.client_profiles.update(is_deleted=True, deleted_at=timezone.now())


class ClientProfile(models.Model):

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="client_profiles"
    )
    client = models.ForeignKey(
        Client, on_delete=models.CASCADE, related_name="client_profiles"
    )
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    # Managers
    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        db_table = "client_profiles"
        unique_together = ("user", "client")
        ordering = ["-created_at"]
        verbose_name = "Client Profile"
        verbose_name_plural = "Client Profiles"

    def __str__(self):
        return f"{self.user.email} - {self.client.name}"

    def soft_delete(self):
        """Soft delete the client profile"""
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save()


class CustomerUserManager(BaseUserManager):

    def create_user(self, email, client, full_name=None, **extra_fields):
        """Create a customer user without password"""
        if not email:
            raise ValueError("The Email field must be set")
        if not client:
            raise ValueError("The Client field must be set")

        email = self.normalize_email(email)
        user = self.model(
            email=email, client=client, full_name=full_name or "", **extra_fields
        )
        user.set_unusable_password()  # No password initially
        user.save(using=self._db)
        return user


class CustomerUser(AbstractBaseUser):


    email = models.EmailField(unique=True, verbose_name="Email Address")
    client = models.ForeignKey(
        Client, on_delete=models.CASCADE, related_name="customer_users"
    )
    full_name = models.CharField(
        max_length=255, blank=True, null=True, verbose_name="Full Name"
    )
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Invitation fields
    invitation_sent_at = models.DateTimeField(null=True, blank=True)
    invitation_token = models.CharField(max_length=255, null=True, blank=True)
    invitation_expires_at = models.DateTimeField(null=True, blank=True)

    objects = CustomerUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["client"]

    class Meta:
        db_table = "customer_users"
        verbose_name = "Customer User"
        verbose_name_plural = "Customer Users"
        ordering = ["-date_joined"]

    def __str__(self):
        return self.email

    def get_name(self):
        """Return the name of the user"""
        if self.full_name:
            return self.full_name
        return self.email

    def get_short_name(self):
        """Return the short name of the user"""
        if self.full_name:
            return (
                self.full_name.split()[0] if " " in self.full_name else self.full_name
            )
        return self.email

    def has_usable_password(self):
        """Check if user has set a password"""
        return bool(self.password) and self.password != "!"

    def is_invitation_expired(self):
        """Check if the invitation has expired"""
        if not self.invitation_expires_at:
            return False
        return timezone.now() > self.invitation_expires_at

    def is_invitation_valid(self):
        """Check if the invitation is still valid"""
        return (
            self.invitation_token
            and not self.is_invitation_expired()
            and not self.has_usable_password()
        )
