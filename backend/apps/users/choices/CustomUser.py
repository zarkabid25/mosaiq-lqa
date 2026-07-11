from django.db import models


class ROLE_CHOICES(models.TextChoices):
    PROJECT_MANAGER = "project_manager", "Project Manager"
    CLIENT = "client", "Client"
    TRANSLATOR = "translator", "Translator"
    REVIEWER = "reviewer", "Reviewer"
    ADMIN = "admin", "Admin"  # Keep admin for system administration
