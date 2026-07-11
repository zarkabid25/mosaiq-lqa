from django.db import models


class STATUS_CHOICES(models.TextChoices):
    ACTIVE = "Active", "Active"
    INACTIVE = "Inactive", "Inactive"


class JOB_CREATION_STEPS(models.TextChoices):
    BASIC_STEP = "basic_step", "Basic Step"
    UPLOAD_SRC_FILE = "upload_src_file", "Upload Source File"
    TERM_BASE_STEP = "term_base_step", "Term Base Step"
    STYLE_GUIDE_STEP = "style_guide_step", "Style Guide Step"
    PROMPT_STEP = "prompt_step", "Prompt Step"
    FILTER_STEP = "filter_step", "Filter Step"
    PIPELINE_STEP = "pipeline_step", "Pipeline Step"
    COMPLETED = "completed", "Completed"
