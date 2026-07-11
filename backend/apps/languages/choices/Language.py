from django.db import models


class TEXT_DIRECTION_CHOICES(models.TextChoices):
    LTR = "LTR", "Left-to-Right (LTR)"
    RTL = "RTL", "Right-to-Left (RTL)"


class STATUS_CHOICES(models.TextChoices):
    ACTIVE = "Active", "Active"
    INACTIVE = "Inactive", "Inactive"


class REGION_CHOICES(models.TextChoices):
    UNITED_STATES = "United States", "United States"
    FRANCE = "France", "France"
    GERMANY = "Germany", "Germany"
    JAPAN = "Japan", "Japan"
    SAUDI_ARABIA = "Saudi Arabia", "Saudi Arabia"
    # Add more regions as needed
