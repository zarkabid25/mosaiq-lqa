from django.db import models
from apps.languages.choices.Language import (
    TEXT_DIRECTION_CHOICES,
    STATUS_CHOICES,
    REGION_CHOICES,
)


class Language(models.Model):
    name = models.CharField(
        max_length=100, verbose_name="Language Name"
    )  # English (US)
    native_name = models.CharField(
        max_length=100, verbose_name="Native Name"
    )  # English, Français
    code = models.CharField(
        max_length=10, unique=True, verbose_name="Language Code"
    )  # en-US, fr
    client_code = models.CharField(
        max_length=10, unique=True, verbose_name="Client Code"
    )  # ENU, FRA
    region = models.CharField(
        max_length=100,
        verbose_name="Region",
        choices=REGION_CHOICES.choices,
        default=REGION_CHOICES.UNITED_STATES,
    )
    direction = models.CharField(
        max_length=3,
        choices=TEXT_DIRECTION_CHOICES.choices,
        default=TEXT_DIRECTION_CHOICES.LTR,
        verbose_name="Text Direction",
    )  # LTR, RTL
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES.choices,
        default=STATUS_CHOICES.ACTIVE,
        verbose_name="Status",
    )  # Active, Inactive
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "languages"
        verbose_name = "Language"
        verbose_name_plural = "Languages"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"
