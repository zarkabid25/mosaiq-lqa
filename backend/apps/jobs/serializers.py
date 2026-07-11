import logging

logger = logging.getLogger(__name__)

from rest_framework import serializers

from apps.ai_providers.models import DEFAULT_PROVIDER_MODELS, AIProvider
from apps.documents.models import Document
from apps.jobs.models import Job, JobAgentConfig
from apps.languages.models import Language
from apps.languages.serializers import LanguageSerializer
from apps.lqa.models import Arbitrator, FileUpload, LQAFileProcessing, LQASegment
from apps.projects.models import Project
from apps.projects.serializers import ProjectSerializer
from apps.quality.models import QualityFramework
from apps.quality.serializers import QualityResultSerializer
from apps.style_guide.models import StyleGuideConfig
from apps.term_base.models import TermBaseConfig
from apps.users.models import CustomUser


def _ensure_unique_job_name(name):
    """Append a numeric suffix if a job with this name already exists."""
    if not Job.all_objects.filter(name=name).exists():
        return name
    suffix = 1
    while Job.all_objects.filter(name=f"{name} {suffix}").exists():
        suffix += 1
    return f"{name} {suffix}"


class JobCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobAgentConfig
        fields = [
            "provider",
            "model",
            "target_language",
            "project",
            "user",
            "current_step",
            "completed_steps",
        ]


class JobCreateSerializer(serializers.ModelSerializer):
    # Required fields
    job_name = serializers.CharField(max_length=255, help_text="Name of the job")
    source_language_id = serializers.IntegerField(help_text="Source language ID")
    target_language_id = serializers.IntegerField(help_text="Target language ID")
    source_column = serializers.CharField(
        help_text="Source column name for translation"
    )
    target_column = serializers.CharField(
        help_text="Target column name for translation"
    )
    file_upload_id = serializers.IntegerField(
        help_text="File upload ID from LQA module"
    )
    project_id = serializers.IntegerField(
        required=True, help_text="Project ID that this job belongs to"
    )
    ai1_provider_id = serializers.IntegerField(
        required=True, help_text="AI provider ID for first AI agent"
    )
    ai1_model_name = serializers.CharField(
        required=True, max_length=100, help_text="AI model name for first AI agent (e.g., 'gpt-4', 'claude-opus-4.5')"
    )
    ai2_provider_id = serializers.IntegerField(
        required=True, help_text="AI provider ID for second AI agent"
    )
    ai2_model_name = serializers.CharField(
        required=True, max_length=100, help_text="AI model name for second AI agent (e.g., 'gpt-4', 'claude-opus-4.5')"
    )
    all_segment = serializers.BooleanField(
        required=False,
        default=False,
        help_text="Process every segment in the file. When true the row-range / "
        "percentage / number_of_words knobs are ignored.",
    )
    initial_row_number = serializers.IntegerField(
        required=False,
        min_value=0,
        help_text="First row (1-based) to include during AI processing",
    )
    final_row_number = serializers.IntegerField(
        required=False,
        min_value=0,
        help_text="Last row (1-based) to include during AI processing. Use 0 to read until the end.",
    )
    percentage = serializers.FloatField(
        required=False,
        min_value=0,
        max_value=100,
        help_text="Percentage of segments to process (0.1-100). Send 0 to disable.",
    )
    number_of_words = serializers.IntegerField(
        required=False,
        min_value=0,
        help_text="Max number of words to process. Send 0 to disable.",
    )

    # Optional fields
    term_base_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Term base configuration ID"
    )
    skip_term_base = serializers.BooleanField(
        required=False,
        help_text="Set true if the user explicitly skipped term base selection — "
        "treats the term-base wizard step as complete.",
    )
    style_guide_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Style guide configuration ID"
    )
    translation_memory_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        help_text=(
            "Translation Memory ('References') ID. Optional. The TM's "
            "(source_language, target_language) must match the job's pair."
        ),
    )
    skip_translation_memory = serializers.BooleanField(
        required=False,
        help_text="Set true if the user explicitly skipped the Translation Memory step.",
    )
    quality_framework_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        help_text="Quality framework configuration ID. Required for the job to land "
        "in 'ready' status; without it the job is saved as a draft.",
    )
    reviewer_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Reviewer user ID"
    )
    translator_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Translator user ID"
    )
    arbitrator_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Arbitrator user ID"
    )

    class Meta:
        model = Job
        fields = [
            "job_name",
            "source_language_id",
            "target_language_id",
            "project_id",
            "term_base_id",
            "skip_term_base",
            "style_guide_id",
            "translation_memory_id",
            "skip_translation_memory",
            "quality_framework_id",
            "source_column",
            "target_column",
            "file_upload_id",
            "reviewer_id",
            "translator_id",
            "arbitrator_id",
            "ai1_provider_id",
            "ai1_model_name",
            "ai2_provider_id",
            "ai2_model_name",
            "all_segment",
            "initial_row_number",
            "final_row_number",
            "percentage",
            "number_of_words",
        ]

    def validate_source_language_id(self, value):
        """Validate source language exists"""
        try:
            Language.objects.get(id=value)
        except Language.DoesNotExist:
            raise serializers.ValidationError(
                f"Source language with ID {value} does not exist"
            )
        return value

    def validate_target_language_id(self, value):
        """Validate target language exists"""
        try:
            Language.objects.get(id=value)
        except Language.DoesNotExist:
            raise serializers.ValidationError(
                f"Target language with ID {value} does not exist"
            )
        return value

    def validate_file_upload_id(self, value):
        """Validate file upload exists"""
        try:
            FileUpload.objects.get(id=value)
        except FileUpload.DoesNotExist:
            raise serializers.ValidationError(
                f"File upload with ID {value} does not exist"
            )
        return value

    def validate_project_id(self, value):
        """Validate project exists"""
        try:
            Project.objects.get(id=value)
        except Project.DoesNotExist:
            raise serializers.ValidationError(f"Project with ID {value} does not exist")
        return value

    def validate_ai1_provider_id(self, value):
        """Validate AI provider 1 exists"""
        try:
            AIProvider.objects.get(id=value)
        except AIProvider.DoesNotExist:
            raise serializers.ValidationError(
                f"AI provider 1 with ID {value} does not exist"
            )
        return value

    def validate_ai2_provider_id(self, value):
        """Validate AI provider 2 exists"""
        try:
            AIProvider.objects.get(id=value)
        except AIProvider.DoesNotExist:
            raise serializers.ValidationError(
                f"AI provider 2 with ID {value} does not exist"
            )
        return value

    def validate_ai1_model_name(self, value):
        """Validate AI model name is not empty"""
        if not value or not value.strip():
            raise serializers.ValidationError("AI model 1 name cannot be empty")
        return value.strip()

    def validate_ai2_model_name(self, value):
        """Validate AI model name is not empty"""
        if not value or not value.strip():
            raise serializers.ValidationError("AI model 2 name cannot be empty")
        return value.strip()

    def validate(self, attrs):
        """Cross-field validation: model must be in provider's models list."""
        errors = {}
        ai1_provider_id = attrs.get("ai1_provider_id")
        ai1_model_name = attrs.get("ai1_model_name")
        ai2_provider_id = attrs.get("ai2_provider_id")
        ai2_model_name = attrs.get("ai2_model_name")
        initial_row_number = attrs.get("initial_row_number", 0) or 0
        final_row_number = attrs.get("final_row_number", 0) or 0

        # Validate model is in provider's models list for AI1
        if ai1_provider_id and ai1_model_name:
            try:
                provider = AIProvider.objects.get(id=ai1_provider_id)
                models = DEFAULT_PROVIDER_MODELS.get(provider.provider.lower(), [])
                if models and ai1_model_name not in models:
                    # Just warn, don't block - user may want custom model
                    pass
            except AIProvider.DoesNotExist:
                errors["ai1_provider_id"] = "AI provider 1 not found"

        # Validate model is in provider's models list for AI2
        if ai2_provider_id and ai2_model_name:
            try:
                provider = AIProvider.objects.get(id=ai2_provider_id)
                models = DEFAULT_PROVIDER_MODELS.get(provider.provider.lower(), [])
                if models and ai2_model_name not in models:
                    # Just warn, don't block - user may want custom model
                    pass
            except AIProvider.DoesNotExist:
                errors["ai2_provider_id"] = "AI provider 2 not found"

        # Validate row range if provided
        if (
            initial_row_number
            and final_row_number
            and final_row_number > 0
            and final_row_number < initial_row_number
        ):
            errors["final_row_number"] = (
                "final_row_number must be greater than or equal to initial_row_number"
            )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def validate_term_base_id(self, value):
        """Validate term base exists if provided"""
        if value is not None:
            try:
                TermBaseConfig.objects.get(id=value)
            except TermBaseConfig.DoesNotExist:
                raise serializers.ValidationError(
                    f"Term base with ID {value} does not exist"
                )
        return value

    def validate_style_guide_id(self, value):
        """Validate style guide exists if provided"""
        if value is not None:
            try:
                StyleGuideConfig.objects.get(id=value)
            except StyleGuideConfig.DoesNotExist:
                raise serializers.ValidationError(
                    f"Style guide with ID {value} does not exist"
                )
        return value

    def validate_translation_memory_id(self, value):
        """Validate Translation Memory exists, is processed, and matches the
        job's language pair. Mismatch returns a ``LANGUAGE_MISMATCH`` payload
        so the FE can guide the user to a TM with the right pair.
        """
        if value is None:
            return value
        from apps.translation_memory.models import TranslationMemoryConfig

        try:
            tm = TranslationMemoryConfig.objects.get(id=value, is_deleted=False)
        except TranslationMemoryConfig.DoesNotExist:
            raise serializers.ValidationError(
                f"Translation memory with ID {value} does not exist"
            )

        if not tm.is_processed:
            raise serializers.ValidationError(
                "Translation memory is not yet processed (column selection pending)"
            )

        src = self.initial_data.get("source_language_id") if hasattr(self, "initial_data") else None
        trg = self.initial_data.get("target_language_id") if hasattr(self, "initial_data") else None
        if src and tm.source_language_id and int(src) != tm.source_language_id:
            raise serializers.ValidationError(
                {
                    "code": "LANGUAGE_MISMATCH",
                    "field": "source_language",
                    "expected": tm.source_language_id,
                    "got": int(src),
                }
            )
        if trg and tm.target_language_id and int(trg) != tm.target_language_id:
            raise serializers.ValidationError(
                {
                    "code": "LANGUAGE_MISMATCH",
                    "field": "target_language",
                    "expected": tm.target_language_id,
                    "got": int(trg),
                }
            )
        return value

    def validate_reviewer_id(self, value):
        """Validate reviewer exists if provided"""
        if value is not None:
            try:
                CustomUser.objects.get(id=value)
            except CustomUser.DoesNotExist:
                raise serializers.ValidationError(
                    f"Reviewer with ID {value} does not exist"
                )
        return value

    def validate_translator_id(self, value):
        """Validate translator exists if provided"""
        if value is not None:
            try:
                CustomUser.objects.get(id=value)
            except CustomUser.DoesNotExist:
                raise serializers.ValidationError(
                    f"Translator with ID {value} does not exist"
                )
        return value

    def validate_arbitrator_id(self, value):
        """Validate arbitrator exists if provided"""
        if value is not None:
            try:
                CustomUser.objects.get(id=value)
            except CustomUser.DoesNotExist:
                raise serializers.ValidationError(
                    f"Arbitrator with ID {value} does not exist"
                )
        return value

    def create(self, validated_data):
        """Create a new job with the validated data"""
        # Extract foreign key IDs
        source_language_id = validated_data.pop("source_language_id")
        target_language_id = validated_data.pop("target_language_id")
        file_upload_id = validated_data.pop("file_upload_id")
        project_id = validated_data.pop("project_id")
        ai1_provider_id = validated_data.pop("ai1_provider_id")
        ai1_model_name = validated_data.pop("ai1_model_name")
        ai2_provider_id = validated_data.pop("ai2_provider_id")
        ai2_model_name = validated_data.pop("ai2_model_name")
        all_segment = validated_data.pop("all_segment", False)
        initial_row_number = validated_data.pop("initial_row_number", 0) or 0
        final_row_number = validated_data.pop("final_row_number", 0) or 0
        percentage = validated_data.pop("percentage", 0) or 0
        number_of_words = validated_data.pop("number_of_words", 0) or 0

        # Extract optional foreign key IDs
        term_base_id = validated_data.pop("term_base_id", None)
        skip_term_base = validated_data.pop("skip_term_base", False)
        style_guide_id = validated_data.pop("style_guide_id", None)
        translation_memory_id = validated_data.pop("translation_memory_id", None)
        validated_data.pop("skip_translation_memory", False)
        quality_framework_id = validated_data.pop("quality_framework_id", None)
        reviewer_id = validated_data.pop("reviewer_id", None)
        translator_id = validated_data.pop("translator_id", None)
        arbitrator_id = validated_data.pop("arbitrator_id", None)

        # Extract job name and column names
        job_name = validated_data.pop("job_name")
        source_column = validated_data.pop("source_column")
        target_column = validated_data.pop("target_column")

        # Create the job. Wizard-state fields (status, current_step, completed_steps,
        # is_draft, wizard_progress) are computed by update_wizard_state() below.
        job = Job.objects.create(
            name=_ensure_unique_job_name(job_name),
            source_language_id=source_language_id,
            target_language_id=target_language_id,
            file_upload_id=file_upload_id,
            project_id=project_id,
            ai1_provider_id=ai1_provider_id,
            ai1_model_name=ai1_model_name,
            ai2_provider_id=ai2_provider_id,
            ai2_model_name=ai2_model_name,
            source_column=source_column,
            target_column=target_column,
            term_base_id=term_base_id,
            skip_term_base=skip_term_base,
            style_guide_id=style_guide_id,
            translation_memory_id=translation_memory_id,
            quality_framework_id=quality_framework_id,
            user=self.context["request"].user,
            all_segment=all_segment,
            initial_row_number=initial_row_number,
            final_row_number=final_row_number,
            percentage=percentage,
            number_of_words=number_of_words,
        )

        # Mirror the JobTermBase / JobStyleGuide pattern: create a one-to-one
        # JobTranslationMemory linkage row when a TM is attached, so the
        # per-job activation flag is settable later without touching the
        # underlying TM config.
        if translation_memory_id:
            from apps.translation_memory.models import JobTranslationMemory
            JobTranslationMemory.objects.create(
                job=job,
                config_id=translation_memory_id,
                is_active=True,
            )
        if reviewer_id:
            job.reviewer_id = reviewer_id
        if translator_id:
            job.translator_id = translator_id
        if arbitrator_id:
            job.arbitrator_id = arbitrator_id

        file_upload = FileUpload.objects.get(id=file_upload_id)
        file_type = file_upload.file_type
        if file_type.startswith("."):
            file_type = file_type[1:]

        LQAFileProcessing.objects.create(
            job=job,
            src_column=source_column,
            trg_column=target_column,
            file_type=file_type,
            parsing_status="pending",
        )

        # Save in-memory team-member assignments before the wizard-state recompute.
        job.save()

        # Recompute completed_steps + status from actual fields. Flips to "ready"
        # when all required steps (file, job details, term base, quality framework,
        # AI config) are satisfied; otherwise stays as "pending" draft with
        # whichever steps are detected as complete.
        job.update_wizard_state()

        # NOTE: Notifications and emails are NOT sent at job creation time.
        # They are sent by StageCompletionService when a stage is actually
        # assigned after AI processing determines which stages are needed.
        logger.info(
            f"Job {job.id} created with assignments: "
            f"reviewer_id={reviewer_id}, translator_id={translator_id}, "
            f"arbitrator_id={arbitrator_id} — notifications deferred to stage completion"
        )

        return job


class FileUploadDetailSerializer(serializers.ModelSerializer):
    original_name = serializers.CharField(source="file_name", read_only=True)
    file_url = serializers.SerializerMethodField()
    file_size_mb = serializers.SerializerMethodField()

    class Meta:
        model = FileUpload
        fields = ["id", "original_name", "file_url", "file_size_mb"]

    def get_file_url(self, obj):
        if obj.file_source and hasattr(obj.file_source, "url"):
            request = self.context.get("request")
            return (
                request.build_absolute_uri(obj.file_source.url)
                if request
                else obj.file_source.url
            )
        return None

    def get_file_size_mb(self, obj):
        try:
            if obj.file_source and obj.file_source.storage.exists(obj.file_source.name):
                size_bytes = obj.file_source.size
                return round(size_bytes / (1024 * 1024), 2)
        except Exception:
            pass
        return None


class JobDraftSerializer(serializers.ModelSerializer):
    # progress = serializers.SerializerMethodField()
    can_submit = serializers.SerializerMethodField()
    skip_term_base = serializers.BooleanField(
        write_only=True, required=False, default=False
    )
    # Writable ID fields → MUST HAVE source=...
    source_language_id = serializers.PrimaryKeyRelatedField(
        queryset=Language.objects.all(),
        source="source_language",
        required=False,
        allow_null=True,
    )
    target_language_id = serializers.PrimaryKeyRelatedField(
        queryset=Language.objects.all(),
        source="target_language",
        required=False,
        allow_null=True,
    )
    file_upload_id = serializers.PrimaryKeyRelatedField(
        queryset=FileUpload.objects.filter(archived_at__isnull=True),
        source="file_upload",
        required=False,
        allow_null=True,
    )
    term_base_id = serializers.PrimaryKeyRelatedField(
        queryset=TermBaseConfig.objects.all(),
        source="term_base",
        required=False,
        allow_null=True,
    )
    style_guide_id = serializers.PrimaryKeyRelatedField(
        queryset=StyleGuideConfig.objects.all(),
        source="style_guide",
        required=False,
        allow_null=True,
    )
    quality_framework_id = serializers.PrimaryKeyRelatedField(
        queryset=QualityFramework.objects.all(),
        source="quality_framework",
        required=False,
        allow_null=True,
    )

    # THESE 3 WERE MISSING → NOW ADDED
    reviewer_id = serializers.PrimaryKeyRelatedField(
        queryset=CustomUser.objects.all(), source="reviewer", required=False, allow_null=True
    )
    translator_id = serializers.PrimaryKeyRelatedField(
        queryset=CustomUser.objects.all(),
        source="translator",
        required=False,
        allow_null=True,
    )
    arbitrator_id = serializers.PrimaryKeyRelatedField(
        queryset=CustomUser.objects.all(),
        source="arbitrator",
        required=False,
        allow_null=True,
    )

    # AI providers
    ai1_provider_id = serializers.PrimaryKeyRelatedField(
        queryset=AIProvider.objects.all(),
        source="ai1_provider",
        required=False,
        allow_null=True,
    )
    ai2_provider_id = serializers.PrimaryKeyRelatedField(
        queryset=AIProvider.objects.all(),
        source="ai2_provider",
        required=False,
        allow_null=True,
    )
    
    # AI model names - stored as strings
    ai1_model_name = serializers.CharField(
        max_length=100,
        required=False,
        allow_null=True,
        allow_blank=True,
    )
    ai2_model_name = serializers.CharField(
        max_length=100,
        required=False,
        allow_null=True,
        allow_blank=True,
    )
    
    file_upload = FileUploadDetailSerializer(read_only=True)
    job_name = serializers.CharField(
        source="name", max_length=255, required=False, write_only=True
    )
    all_segment = serializers.BooleanField(required=False, default=False)
    initial_row_number = serializers.IntegerField(
        required=False, allow_null=True, min_value=0
    )
    final_row_number = serializers.IntegerField(
        required=False, allow_null=True, min_value=0
    )
    percentage = serializers.FloatField(
        required=False, allow_null=True, min_value=0, max_value=100,
        help_text="Percentage of segments to process (0.1-100). Send 0 to disable.",
    )
    number_of_words = serializers.IntegerField(
        required=False, allow_null=True, min_value=0,
        help_text="Max number of words to process. Send 0 to disable.",
    )
    last_completed_step = serializers.SerializerMethodField()
    last_completed_step_display = serializers.SerializerMethodField()
    # In JobDraftSerializer class

    class Meta:
        model = Job
        fields = [
            "id",
            "uuid",
            "slug",
            "name",
            "job_name",
            "project_id",
            "source_language_id",
            "target_language_id",
            "source_language",
            "target_language",
            "file_upload_id",
            "file_upload",
            "source_column",
            "target_column",
            "all_segment",
            "initial_row_number",
            "final_row_number",
            "percentage",
            "number_of_words",
            "term_base_id",
            "style_guide_id",
            "quality_framework_id",
            "reviewer_id",
            "translator_id",
            "arbitrator_id",
            "ai1_provider_id",
            "ai1_model_name",
            "ai2_provider_id",
            "ai2_model_name",
            "wizard_progress",
            "is_draft",
            "current_step",
            "completed_steps",
            "last_completed_step",
            "last_completed_step_display",
            "wizard_progress",
            "can_submit",
            "created_at",
            "updated_at",
            "skip_term_base",
        ]
        read_only_fields = ["uuid", "slug"]

    # def get_progress(self, obj):
    #     obj.update_wizard_state()
    #     return obj.wizard_progress

    def get_can_submit(self, obj):
        return len(getattr(obj, "completed_steps", [])) >= 7

    def get_last_completed_step(self, obj):
        return obj.completed_steps[-1] if obj.completed_steps else None

    def get_last_completed_step_display(self, obj):
        if not obj.completed_steps:
            return "Not started"
        mapping = dict(obj.JOB_CREATION_STEPS)
        return mapping.get(obj.completed_steps[-1], "Unknown")

    def validate(self, attrs):
        """Validate incoming data and provide helpful errors for incorrect field names."""
        # Check if user sent model_id instead of model_name
        errors = {}
        
        # Get the raw data from the request
        if hasattr(self, 'initial_data'):
            if 'ai1_model_id' in self.initial_data:
                errors['ai1_model_id'] = [
                    "Field 'ai1_model_id' does not exist. Use 'ai1_model_name' (string) instead. "
                    "Get model names from /api/ai-providers/{provider_id}/models/"
                ]
            if 'ai2_model_id' in self.initial_data:
                errors['ai2_model_id'] = [
                    "Field 'ai2_model_id' does not exist. Use 'ai2_model_name' (string) instead. "
                    "Get model names from /api/ai-providers/{provider_id}/models/"
                ]
        
        if errors:
            raise serializers.ValidationError(errors)
        
        return attrs


class JobDraftStartSerializer(serializers.Serializer):
    job_name = serializers.CharField(max_length=255, required=True)
    project_id = serializers.IntegerField(required=True)
    file_upload_id = serializers.IntegerField(required=False, allow_null=True)  # ← NEW

    def validate_project_id(self, value):
        if not Project.objects.filter(id=value).exists():
            raise serializers.ValidationError("Project does not exist")
        return value

    def validate_file_upload_id(self, value):
        if value is not None and not FileUpload.objects.filter(id=value).exists():
            raise serializers.ValidationError("File upload does not exist")
        return value

    def create(self, validated_data):
        file_upload_id = validated_data.pop("file_upload_id", None)

        job = Job.objects.create(
            name=_ensure_unique_job_name(validated_data["job_name"]),
            project_id=validated_data["project_id"],
            user=self.context["request"].user,
            status="pending",
            is_draft=True,
            current_step="job_detailed_completed",  # next step
            completed_steps=["file_uploaded"],  # ← already done!
        )

        if file_upload_id:
            job.file_upload_id = file_upload_id
            job.save(update_fields=["file_upload"])

        # Force state sync
        job.update_wizard_state()

        return job


class JobDraftSubmitSerializer(serializers.Serializer):
    def validate(self, attrs):
        job_id = self.context["job_id"]
        try:
            job = Job.objects.get(
                id=job_id,
                user=self.context["request"].user,
                status="pending",
                is_draft=True,
            )
        except Job.DoesNotExist:
            raise serializers.ValidationError("Draft job not found")

        if not job.can_submit():
            missing = []
            required = [
                ("source_language_id", "Source Language"),
                ("target_language_id", "Target Language"),
                ("file_upload_id", "File Upload"),
                ("source_column", "Source Column"),
                ("target_column", "Target Column"),
                ("ai1_model_name", "AI Model 1"),
                ("ai2_model_name", "AI Model 2"),
            ]
            for field, name in required:
                if not getattr(job, field):
                    missing.append(name)

            raise serializers.ValidationError(
                {
                    "error": f'Missing required fields: {", ".join(missing)}',
                    "missing_fields": missing,
                }
            )
        return attrs


class JobTeamMemberSerializer(serializers.ModelSerializer):
    """Simple serializer for team members in job list"""

    class Meta:
        model = Job.reviewer.field.related_model
        fields = ["id", "email", "display_name", "role"]


class JobListSerializer(serializers.ModelSerializer):
    source_language = LanguageSerializer()
    target_language = LanguageSerializer()
    project = ProjectSerializer()
    src_file = serializers.SerializerMethodField()
    term_base_file = serializers.SerializerMethodField()
    user_email = serializers.SerializerMethodField()

    # Team member fields
    reviewer = JobTeamMemberSerializer(read_only=True)
    translator = JobTeamMemberSerializer(read_only=True)
    arbitrator = JobTeamMemberSerializer(read_only=True)
    quality_score = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = [
            "id",
            "uuid",
            "slug",
            "name",
            "description",
            "user_email",
            "project",
            "source_language",
            "target_language",
            "src_file",
            "term_base_file",
            "status",
            "reviewer",
            "translator",
            "arbitrator",
            "initial_row_number",
            "final_row_number",
            "ai_processing_status",
            "ai_failure_reason",
            "processing_log_report",
            "created_at",
            "updated_at",
            "quality_score",
        ]
        read_only_fields = ["uuid", "slug"]

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None

    def get_src_file(self, obj):
        file_upload = getattr(obj, "file_upload", None)
        if file_upload:
            return file_upload.file_name

        legacy_file = getattr(obj, "src_file", None)
        return str(legacy_file) if legacy_file else None

    def get_term_base_file(self, obj):
        """
        Return the configured term base file name if available.
        """
        term_base = getattr(obj, "term_base", None)
        if term_base and getattr(term_base, "file_name", None):
            return term_base.file_name

        legacy_term_base = getattr(obj, "term_base_file", None)
        return str(legacy_term_base) if legacy_term_base else None

    def get_quality_score(self, obj):
        """
        Return the latest available quality score, prioritizing arbitrator, reviewer, then translator.
        """
        stage_priority = ["arbitrator", "reviewer", "translator", "ai_processing"]
        results_by_stage = {
            result.stage: result for result in obj.quality_results.all()
        }

        for stage in stage_priority:
            result = results_by_stage.get(stage)
            if result:
                return QualityResultSerializer(result, context=self.context).data

        return None

class UserSerializer(serializers.ModelSerializer):
    """Serializer for User model in job context"""
    
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = ["id", "email", "display_name", "role"]
    
    def get_display_name(self, obj):
        """Join first_name and last_name to create display_name, fallback to email"""
        if obj.first_name or obj.last_name:
            return f"{obj.first_name or ''} {obj.last_name or ''}".strip()
        return obj.display_name or obj.email


class JobProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ["id", "project_name"]


class JobSerializer(serializers.ModelSerializer):
    # source_language = LanguageSerializer()
    # target_language = LanguageSerializer()
    project = JobProjectSerializer()
    # src_file = serializers.StringRelatedField()
    # term_base_file = serializers.StringRelatedField()
    # user_email = serializers.SerializerMethodField()

    # Team member fields
    reviewer = UserSerializer(read_only=True)
    translator = UserSerializer(read_only=True)
    arbitrator = UserSerializer(read_only=True)
    # Map user (job creator) to created_by in response
    created_by = UserSerializer(source="user", read_only=True)

    # Stage status helper fields
    all_stage_statuses = serializers.SerializerMethodField()
    current_stage_status = serializers.SerializerMethodField()
    stage_progress = serializers.SerializerMethodField()
    quality_framework_scores = serializers.SerializerMethodField()
    total_segments = serializers.SerializerMethodField()
    total_words = serializers.SerializerMethodField()
    workflow_graph_data = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = [
            "id",
            "uuid",
            "slug",
            "name",
            "status",
            "stages",
            "current_step",
            "completed_steps",
            "source_language",
            "target_language",
            "project",
            "reviewer",
            "translator",
            "arbitrator",
            "created_by",
            "initial_row_number",
            "final_row_number",
            # Stage status fields
            "ai_processing_status",
            "reviewer_1_status",
            "translator_status",
            "reviewer_2_status",
            "arbitrator_status",
            # Failure tracking
            "ai_failure_reason",
            "ai_failure_model",
            "processing_log_report",
            # Helper fields
            "all_stage_statuses",
            "current_stage_status",
            "stage_progress",
            "quality_framework_scores",
            "total_segments",
            "total_words",
            "workflow_graph_data",
        ]
        read_only_fields = ["uuid", "slug"]

    def get_all_stage_statuses(self, obj):
        """Get all stage statuses as a dictionary"""
        return {
            "ai_processing": obj.ai_processing_status,
            "reviewer_1": obj.reviewer_1_status,
            "translator": obj.translator_status,
            "reviewer_2": obj.reviewer_2_status,
            "arbitrator": obj.arbitrator_status,
        }

    def get_current_stage_status(self, obj):
        """Get the status of the current stage"""
        return obj.get_current_stage_status()

    def get_stage_progress(self, obj):
        """Get stage progress information for frontend"""
        stages = [
            "ai_processing",
            "reviewer_1",
            "translator",
            "reviewer_2",
            "arbitrator",
        ]
        stage_statuses = obj.get_all_stage_statuses()

        progress = {
            "total_stages": len(stages),
            "completed_stages": 0,
            "failed_stages": 0,
            "in_progress_stages": 0,
            "pending_stages": 0,
            "stages": [],
        }

        for stage in stages:
            status = stage_statuses.get(stage, "pending")
            stage_info = {
                "name": stage,
                "status": status,
                "is_current": obj.stages == stage,
            }
            progress["stages"].append(stage_info)

            if status == "completed":
                progress["completed_stages"] += 1
            elif status == "skipped":
                # Skipped stages count as completed for progress calculation
                progress["completed_stages"] += 1
            elif status == "failed":
                progress["failed_stages"] += 1
            elif status == "in-progress":
                progress["in_progress_stages"] += 1
            else:  # pending
                progress["pending_stages"] += 1

        return progress

    def get_quality_framework_scores(self, obj):

        serialized_results = {
            result.stage: QualityResultSerializer(result, context=self.context).data
            for result in obj.quality_results.all()
        }

        stage_aliases = {
            "ai_processing": ["ai_processing"],
            "reviewer_1": ["reviewer_1"],
            "translator": ["translator"],
            "reviewer_2": ["reviewer_2"],
            "arbitrator": ["arbitrator"],
        }

        stage_scores = {}
        for stage, aliases in stage_aliases.items():
            value = None
            for alias in aliases:
                if alias in serialized_results:
                    value = serialized_results[alias]
                    break
            stage_scores[stage] = value

        return stage_scores

    def get_total_segments(self, obj):
        """
        Return total segments for this job.

        Fast path: read total_row/total_rows from file_upload.headers (stored at upload
        time) and apply initial/final row filter arithmetic — zero file I/O.
        Falls back to DB query only if headers are missing.
        """
        try:
            initial_row = (obj.initial_row_number or 0)
            final_row = (obj.final_row_number or 0)

            # --- Fast path: use cached header metadata ---
            file_upload = obj.file_upload
            if file_upload and file_upload.headers:
                h = file_upload.headers
                total_file = (
                    h.get("total_row")
                    or h.get("total_rows")
                    or h.get("translation_units")
                    or 0
                )
                if total_file:
                    if initial_row > 0 and final_row > 0 and final_row >= initial_row:
                        return max(0, min(final_row, total_file) - (initial_row - 1))
                    return total_file

            return self._segment_count_fallback(obj)

        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(
                f"Error calculating total segments for job {obj.id}: {e}"
            )
            try:
                return self._segment_count_fallback(obj)
            except Exception:
                return None

    def _segment_count_fallback(self, job):
        """Fallback segment count: quality result details → LQASegment"""
        from apps.quality.models import QualityResult
        qr = QualityResult.objects.filter(job=job, stage="ai_processing").first()
        if qr and qr.details and qr.details.get("total_segments"):
            return qr.details["total_segments"]
        return LQASegment.objects.filter(job=job).count()

    def get_total_words(self, obj):
        """
        Return total word count for this job.

        Fast path: return the pre-computed total_words_count stored on the Job row —
        zero file I/O.  Only falls back to on-the-fly calculation if not stored.
        """
        # Stored value is always up-to-date (set during job creation / file processing)
        stored = getattr(obj, "total_words_count", None)
        if stored:
            return stored

        try:
            from apps.jobs.services.job_service import JobService
            return JobService.calculate_word_count_from_source_column(obj)
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.warning(f"Error calculating total words for job {obj.id}: {e}")
            return None

    def get_workflow_graph_data(self, obj):
        """
        Calculate comprehensive workflow graph data for all 5 stages.
        Returns error taxonomy, severity profile, and audit data for each stage.
        """
        stages_data = {
            'ai_processing': self._get_ai_processing_stage_data(obj),
            'reviewer_1': self._get_reviewer_1_stage_data(obj),
            'translator': self._get_translator_stage_data(obj),
            'reviewer_2': self._get_reviewer_2_stage_data(obj),
            'arbitrator': self._get_arbitrator_stage_data(obj),
        }

        # Add error_report flag per stage: false if total_errors is 0
        for stage_data in stages_data.values():
            stage_data['error_report'] = stage_data.get('total_errors', 0) > 0

        return stages_data

    def _get_ai_processing_stage_data(self, obj):
        """Get AI Processing stage data from AIProcessingResult model"""
        from apps.lqa.models import AIProcessingResult
        
        # Query all AI processing results for this job
        ai_results = AIProcessingResult.objects.filter(job=obj, is_deleted=False)
        
        return self._aggregate_stage_errors(
            ai_results,
            stage_name='ai_processing'
        )

    def _get_reviewer_1_stage_data(self, obj):
        """Get Reviewer Validation stage data from FirstReview model"""
        from apps.lqa.models import FirstReview
        
        # Query all first reviews for this job
        first_reviews = FirstReview.objects.filter(job=obj, is_deleted=False)
        
        return self._aggregate_stage_errors(
            first_reviews,
            stage_name='reviewer_1'
        )

    def _get_translator_stage_data(self, obj):
        """Get Translator Response stage data.

        Error counts (total_errors, error_taxonomy, severity_profile) are carried
        forward from reviewer_1 — not recalculated from Translation records — so
        they always match quality_framework_scores.  Only the workflow_audit
        (agree/disagree per-error actions) is built from Translation records.
        """
        from apps.lqa.models import FirstReview, Translation

        # --- Error counts: reuse reviewer_1 logic on FirstReview records ---
        first_reviews = FirstReview.objects.filter(job=obj, is_deleted=False)
        r1_data = self._aggregate_stage_errors(first_reviews, stage_name='reviewer_1')

        # --- Workflow audit: iterate FirstReview (same source as total_errors) ---
        # Build a lookup of Translation records keyed by first_review_id so we
        # can find the translator's per-error decision for each confirmed error.
        translations_by_fr = {}
        for t in Translation.objects.filter(job=obj, is_deleted=False).select_related('first_review'):
            if t.first_review_id:
                translations_by_fr[t.first_review_id] = t

        agree = 0
        disagree = 0
        pending = 0
        total_segments = 0
        segments_with_errors = 0

        for fr in first_reviews:
            translation = translations_by_fr.get(fr.id)
            # Only count segments that have a Translation record (translator's scope)
            if not translation:
                continue
            total_segments += 1
            segment_has_decision = False

            for n in (1, 2, 3):
                # Only consider errors reviewer1 actually confirmed.
                # If per-error action is 'pending', fall back to segment-level action.
                fr_action = getattr(fr, f'action_{n}', 'pending')
                if fr_action == 'reject':
                    continue  # explicitly rejected at per-error level
                if fr_action not in ('accept', 'edit'):
                    # per-error not set → check segment-level fallback
                    if getattr(fr, 'action', 'pending') not in ('accept', 'edit'):
                        continue
                # Error must actually have a category
                if not self._error_exists(fr, n):
                    continue

                # Look up the translator's per-error decision.
                # Only explicit per-error actions count — slots the translator
                # never touched (per-error == 'pending') are non-actionable
                # carry-overs from the previous stage and must NOT be
                # back-filled from the segment-level action. Otherwise the
                # audit inflates: a translator who acted on 1 of 3 errors
                # would appear to have acted on all 3.
                t_action = getattr(translation, f'action_{n}', 'pending') if translation else 'pending'
                if t_action == 'accept':
                    agree += 1
                    segment_has_decision = True
                elif t_action == 'reject':
                    disagree += 1
                    segment_has_decision = True
                else:
                    # Truly undecided per-error — counted as pending so the
                    # invariant agree + disagree + pending == total_errors holds.
                    pending += 1

            if segment_has_decision:
                segments_with_errors += 1

        segments_processed = Translation.objects.filter(
            job=obj, is_deleted=False, segment_status='completed'
        ).count()

        workflow_audit = {
            'total_segments': total_segments,
            'segments_processed': segments_processed,
            'segments_with_errors': segments_with_errors,
            'segments_without_errors': total_segments - segments_with_errors,
            'agree': agree,
            'disagree': disagree,
        }
        if pending:
            workflow_audit['pending'] = pending

        return {
            'total_errors': r1_data['total_errors'],
            'error_taxonomy': r1_data['error_taxonomy'],
            'error_taxonomy_details': r1_data['error_taxonomy_details'],
            'severity_profile': r1_data['severity_profile'],
            'workflow_audit': workflow_audit,
        }

    def _get_reviewer_2_stage_data(self, obj):

        from apps.lqa.models import Reviewer2
        
        reviewer2_results = Reviewer2.objects.filter(job=obj, is_deleted=False).select_related(
            'translation', 'translation__first_review',
            'translation__first_review__ai_processing_result'
        )
        
        # If no reviewer2 records exist, return empty
        if not reviewer2_results.exists():
            return self._empty_stage_data()
        
        return self._aggregate_pm_reviewer2_errors(obj, reviewer2_results)

    def _get_arbitrator_stage_data(self, obj):


        arbitrator_results = Arbitrator.objects.filter(job=obj, is_deleted=False).select_related(
            'reviewer2_review', 'reviewer2_review__translation',
            'reviewer2_review__translation__first_review',
            'reviewer2_review__translation__first_review__ai_processing_result'
        )
        
        # If no arbitrator records exist, return empty
        if not arbitrator_results.exists():
            return self._empty_stage_data()
        
        return self._aggregate_pm_arbitrator_errors(obj, arbitrator_results)

    def _empty_stage_data(self):
        """Return an empty stage data structure"""
        return {
            'total_errors': 0,
            'error_taxonomy': {'Accuracy': 0, 'Terminology': 0, 'Style': 0},
            'error_taxonomy_details': {
                'Accuracy': {'Mistranslation': 0, 'Addition': 0, 'Omission': 0},
                'Terminology': {'Wrong term': 0, 'Inconsistent with termbase': 0},
                'Style': {
                    'Organization': 0, 'Register / Brand voice': 0,
                    'Awkward / Unidiomatic style': 0, 'Inconsistent style': 0,
                },
            },
            'severity_profile': {'Minor': 0, 'Major': 0, 'Critical': 0},
            'workflow_audit': {
                'total_segments': 0,
                'segments_with_errors': 0,
                'segments_without_errors': 0,
            },
        }

    def _error_exists(self, result, error_num):

        get_category_method = f'get_final_error_{error_num}_category'
        if hasattr(result, get_category_method):
            category = getattr(result, get_category_method)()
        else:
            category = getattr(result, f'error_{error_num}_category', None)

        return bool(category and category.strip())

    def _should_count_error(self, stage_name, result, error_num):

        if not self._error_exists(result, error_num):
            return False

        if stage_name == 'ai_processing':
            # Exclude TM-suppressed errors so the AI card reflects what humans
            # actually need to review, matching the downstream pipeline. The
            # raw error stays in AIProcessingResult for audit (suppressed_by_tm
            # FK + tm_suppressed_at timestamp).
            if getattr(result, f'error_{error_num}_is_tm_suppressed', False):
                return False
            return True

        if stage_name == 'reviewer_1':

            action = getattr(result, f'action_{error_num}', 'pending')
            if action == 'reject':
                return False
            if action in ('accept', 'edit'):
                return True
            # 'pending' → reviewer didn't set per-error; use segment-level
            return getattr(result, 'action', 'pending') in ('accept', 'edit')

        return True

    def _classify_error(self, category, severity, taxonomy, taxonomy_details, severity_profile):

        if not category or not category.strip():
            return
        
        category_lower = category.lower()

        # Accuracy category and subcategories
        if 'accuracy' in category_lower:
            taxonomy['Accuracy'] += 1
            if 'mistranslation' in category_lower:
                taxonomy_details['Accuracy']['Mistranslation'] += 1
            elif 'addition' in category_lower:
                taxonomy_details['Accuracy']['Addition'] += 1
            elif 'omission' in category_lower:
                taxonomy_details['Accuracy']['Omission'] += 1
            else:
                taxonomy_details['Accuracy']['Mistranslation'] += 1

        # Terminology category and subcategories
        elif 'terminology' in category_lower or 'term' in category_lower:
            taxonomy['Terminology'] += 1
            if 'wrong' in category_lower:
                taxonomy_details['Terminology']['Wrong term'] += 1
            elif 'inconsistent' in category_lower and 'termbase' in category_lower:
                taxonomy_details['Terminology']['Inconsistent with termbase'] += 1
            else:
                taxonomy_details['Terminology']['Wrong term'] += 1

        # Style category and subcategories
        elif 'style' in category_lower or 'fluency' in category_lower:
            taxonomy['Style'] += 1
            if 'organization' in category_lower:
                taxonomy_details['Style']['Organization'] += 1
            elif 'register' in category_lower or 'brand' in category_lower or 'voice' in category_lower:
                taxonomy_details['Style']['Register / Brand voice'] += 1
            elif 'awkward' in category_lower or 'unidiomatic' in category_lower:
                taxonomy_details['Style']['Awkward / Unidiomatic style'] += 1
            elif 'inconsistent' in category_lower:
                taxonomy_details['Style']['Inconsistent style'] += 1
            else:
                taxonomy_details['Style']['Awkward / Unidiomatic style'] += 1

        # Handle any other categories dynamically
        else:
            if 'Other' not in taxonomy:
                taxonomy['Other'] = 0
                taxonomy_details['Other'] = {}
            taxonomy['Other'] += 1
            category_name = category.strip()
            if category_name not in taxonomy_details['Other']:
                taxonomy_details['Other'][category_name] = 0
            taxonomy_details['Other'][category_name] += 1

        # Categorize by severity
        if severity:
            severity_lower = severity.lower()
            if 'minor' in severity_lower:
                severity_profile['Minor'] += 1
            elif 'major' in severity_lower:
                severity_profile['Major'] += 1
            elif 'critical' in severity_lower:
                severity_profile['Critical'] += 1

    def _get_error_category_severity(self, result, error_num):
        """Get category and severity for an error, using final methods if available."""
        get_category_method = f'get_final_error_{error_num}_category'
        get_severity_method = f'get_final_error_{error_num}_severity'

        if hasattr(result, get_category_method):
            category = getattr(result, get_category_method)()
        else:
            category = getattr(result, f'error_{error_num}_category', None)

        if hasattr(result, get_severity_method):
            severity = getattr(result, get_severity_method)()
        else:
            severity = getattr(result, f'error_{error_num}_severity', None)

        return category, severity

    def _aggregate_pm_reviewer2_errors(self, obj, reviewer2_queryset):

        from apps.lqa.models import FirstReview, Translation

        error_taxonomy = {'Accuracy': 0, 'Terminology': 0, 'Style': 0}
        error_taxonomy_details = {
            'Accuracy': {'Mistranslation': 0, 'Addition': 0, 'Omission': 0},
            'Terminology': {'Wrong term': 0, 'Inconsistent with termbase': 0},
            'Style': {
                'Organization': 0, 'Register / Brand voice': 0,
                'Awkward / Unidiomatic style': 0, 'Inconsistent style': 0,
            },
        }
        severity_profile = {'Minor': 0, 'Major': 0, 'Critical': 0}
        total_errors = 0
        total_segments = 0
        segments_with_errors = 0

        # Build lookups
        first_reviews = FirstReview.objects.filter(job=obj, is_deleted=False)
        translations_by_fr = {}
        for t in Translation.objects.filter(job=obj, is_deleted=False):
            if t.first_review_id:
                translations_by_fr[t.first_review_id] = t

        reviewer2_by_trans = {}
        for r2 in reviewer2_queryset:
            if r2.translation_id:
                reviewer2_by_trans[r2.translation_id] = r2

        for fr in first_reviews:
            segment_has_error = False
            translation = translations_by_fr.get(fr.id)
            r2_record = reviewer2_by_trans.get(translation.id) if translation else None

            for error_num in range(1, 4):
                # Check if reviewer1 confirmed this error
                fr_action = getattr(fr, f'action_{error_num}', 'pending')
                if fr_action == 'reject':
                    continue
                if fr_action not in ('accept', 'edit'):
                    if getattr(fr, 'action', 'pending') not in ('accept', 'edit'):
                        continue

                if not self._error_exists(fr, error_num):
                    continue

                # Translator decision
                t_action = 'pending'
                if translation:
                    t_action = getattr(translation, f'action_{error_num}', 'pending')
                    if t_action == 'pending':
                        t_action = getattr(translation, 'action', 'pending')

                count_this = False
                source_record = fr  # default source for category/severity

                if t_action == 'accept':
                    # Translator agreed → confirmed error
                    count_this = True
                elif t_action == 'reject':
                    # Translator disagreed → check R2
                    r2_action = 'pending'
                    if r2_record:
                        r2_action = getattr(r2_record, f'action_{error_num}', 'pending')
                        if r2_action == 'pending':
                            r2_action = getattr(r2_record, 'action', 'pending')

                    if r2_action in ('reject', 'edit'):
                        count_this = True
                        source_record = r2_record  # use R2's error data if available

                if count_this:
                    category, severity = self._get_error_category_severity(source_record, error_num)
                    if category and category.strip():
                        total_errors += 1
                        segment_has_error = True
                        self._classify_error(category, severity, error_taxonomy,
                                             error_taxonomy_details, severity_profile)

            if segment_has_error:
                segments_with_errors += 1

        # total_segments = only segments that went to reviewer2 (disputed segments)
        total_segments = reviewer2_queryset.count()

        # Build workflow audit with reviewer2's own action counts (on disputed errors only)
        segments_processed = reviewer2_queryset.filter(segment_status='completed').count()
        audit_data = {
            'total_segments': total_segments,
            'segments_processed': segments_processed,
            'segments_with_errors': segments_with_errors,
            'segments_without_errors': total_segments - segments_with_errors,
        }

        if reviewer2_queryset.exists():
            accepted_errors = 0
            rejected_errors = 0
            edited_errors = 0
            edited_segments = 0

            for r2_record in reviewer2_queryset:
                translation = r2_record.translation
                # Skip soft-deleted Translation records — they belong to a
                # translator stage that was undone/removed and must not
                # validate R2's actions.
                if not translation or getattr(translation, 'is_deleted', False):
                    continue
                fr = getattr(translation, 'first_review', None)
                if not fr or getattr(fr, 'is_deleted', False):
                    continue
                for n in (1, 2, 3):
                    # Gate 1: FR must have *explicitly* confirmed this
                    # error per-error (accept or edit). No segment-level
                    # fallback — pending slots are not confirmed errors.
                    fr_action = getattr(fr, f'action_{n}', 'pending')
                    if fr_action not in ('accept', 'edit'):
                        continue
                    # Gate 2: translator must have *explicitly* rejected
                    # this error per-error. Accepted/edited/pending slots
                    # are inherited as references in R2's pane and must
                    # NOT contribute to R2's action counts.
                    t_action_per_error = getattr(translation, f'action_{n}', 'pending')
                    if t_action_per_error != 'reject':
                        continue
                    # Gate 3: error must still exist on R2's record.
                    if not self._error_exists(r2_record, n):
                        continue
                    # Gate 4: R2 must have an *explicit* per-error action.
                    # Slots R2 never acted on (per-error == 'pending') are
                    # not back-filled from the segment-level action.
                    action = getattr(r2_record, f'action_{n}', 'pending')
                    if action not in ('accept', 'reject', 'edit'):
                        continue
                    if action == 'accept':
                        accepted_errors += 1
                    elif action == 'reject':
                        rejected_errors += 1
                    elif action == 'edit':
                        edited_errors += 1

                if r2_record.reviewer2_edited_target:
                    ref = None
                    if r2_record.translation and r2_record.translation.first_review:
                        fr = r2_record.translation.first_review
                        ref = fr.edited_target or (
                            fr.ai_processing_result.edited_target if fr.ai_processing_result else None
                        ) or (fr.ai_processing_result.original_target if fr.ai_processing_result else None)
                    if ref and r2_record.reviewer2_edited_target.strip() != ref.strip():
                        edited_segments += 1

            audit_data['accept'] = accepted_errors
            audit_data['edit'] = edited_errors
            audit_data['edited_segments'] = edited_segments
            audit_data['reject'] = rejected_errors

        return {
            'total_errors': total_errors,
            'error_taxonomy': error_taxonomy,
            'error_taxonomy_details': error_taxonomy_details,
            'severity_profile': severity_profile,
            'workflow_audit': audit_data,
        }

    def _aggregate_pm_arbitrator_errors(self, obj, arbitrator_queryset):

        from apps.lqa.models import FirstReview, Reviewer2, Translation

        error_taxonomy = {'Accuracy': 0, 'Terminology': 0, 'Style': 0}
        error_taxonomy_details = {
            'Accuracy': {'Mistranslation': 0, 'Addition': 0, 'Omission': 0},
            'Terminology': {'Wrong term': 0, 'Inconsistent with termbase': 0},
            'Style': {
                'Organization': 0, 'Register / Brand voice': 0,
                'Awkward / Unidiomatic style': 0, 'Inconsistent style': 0,
            },
        }
        severity_profile = {'Minor': 0, 'Major': 0, 'Critical': 0}
        total_errors = 0
        total_segments = 0
        segments_with_errors = 0

        # Build lookups
        first_reviews = FirstReview.objects.filter(job=obj, is_deleted=False)
        translations_by_fr = {}
        for t in Translation.objects.filter(job=obj, is_deleted=False):
            if t.first_review_id:
                translations_by_fr[t.first_review_id] = t

        reviewer2_by_trans = {}
        for r2 in Reviewer2.objects.filter(
            translation__first_review__job=obj, is_deleted=False
        ):
            if r2.translation_id:
                reviewer2_by_trans[r2.translation_id] = r2

        arbitrator_by_r2 = {}
        for arb in arbitrator_queryset:
            if arb.reviewer2_review_id:
                arbitrator_by_r2[arb.reviewer2_review_id] = arb

        for fr in first_reviews:
            segment_has_error = False
            translation = translations_by_fr.get(fr.id)
            r2_record = reviewer2_by_trans.get(translation.id) if translation else None
            arb_record = arbitrator_by_r2.get(r2_record.id) if r2_record else None

            for error_num in range(1, 4):
                # Check if reviewer1 confirmed this error
                fr_action = getattr(fr, f'action_{error_num}', 'pending')
                if fr_action == 'reject':
                    continue
                if fr_action not in ('accept', 'edit'):
                    if getattr(fr, 'action', 'pending') not in ('accept', 'edit'):
                        continue

                if not self._error_exists(fr, error_num):
                    continue

                # Translator decision
                t_action = 'pending'
                if translation:
                    t_action = getattr(translation, f'action_{error_num}', 'pending')
                    if t_action == 'pending':
                        t_action = getattr(translation, 'action', 'pending')

                count_this = False
                source_record = fr

                if t_action == 'accept':
                    # Translator agreed → confirmed error
                    count_this = True
                elif t_action == 'reject':
                    # Translator disagreed → check R2. R2-edit always
                    # escalates to the arbitrator; R2-reject escalates only
                    # when the per-error reject is "fresh" (R1 had not
                    # already locked that slot). Pure-inherited R2-rejects
                    # are final at R2.
                    r2_action = 'pending'
                    if r2_record:
                        r2_action = getattr(r2_record, f'action_{error_num}', 'pending')
                        if r2_action == 'pending':
                            r2_action = getattr(r2_record, 'action', 'pending')

                    fr_locked_this_slot = (
                        getattr(fr, f'action_{error_num}', None) == 'reject'
                    )
                    escalates = (
                        r2_action == 'edit'
                        or (r2_action == 'reject' and not fr_locked_this_slot)
                    )

                    if escalates:
                        arb_action = 'pending'
                        if arb_record:
                            arb_action = getattr(arb_record, f'action_{error_num}', 'pending')
                            if arb_action == 'pending':
                                arb_action = getattr(arb_record, 'action', 'pending')

                        if arb_action in ('accept', 'edit'):
                            count_this = True
                            source_record = arb_record

                if count_this:
                    category, severity = self._get_error_category_severity(source_record, error_num)
                    if category and category.strip():
                        total_errors += 1
                        segment_has_error = True
                        self._classify_error(category, severity, error_taxonomy,
                                             error_taxonomy_details, severity_profile)

            if segment_has_error:
                segments_with_errors += 1

        # total_segments = only segments that went to arbitrator
        total_segments = arbitrator_queryset.count()

        # Build workflow audit with arbitrator's own action counts
        segments_processed = arbitrator_queryset.filter(segment_status='completed').count()
        audit_data = {
            'total_segments': total_segments,
            'segments_processed': segments_processed,
            'segments_with_errors': segments_with_errors,
            'segments_without_errors': total_segments - segments_with_errors,
        }

        if arbitrator_queryset.exists():
            accepted_errors = 0
            rejected_errors = 0
            edited_errors = 0
            edited_segments = 0

            for arb_record in arbitrator_queryset:
                for n in (1, 2, 3):
                    # Upstream gate: only count slots that were actionable
                    # for the arbitrator — i.e., R2 disputed them
                    # (action = 'reject' or 'edit'). Slots R2 accepted are
                    # inherited as references in the arbitrator's pane and
                    # must NOT contribute to arbitrator's action counts.
                    # Mirrors ``_arbitrator_should_see`` in the LQA
                    # serializer.
                    r2 = getattr(arb_record, 'reviewer2_review', None)
                    if r2 is not None:
                        r2_action = getattr(r2, f'action_{n}', 'pending')
                        if r2_action not in ('accept', 'reject', 'edit'):
                            r2_action = getattr(r2, 'action', 'pending')
                        if r2_action not in ('reject', 'edit'):
                            continue
                    if not self._error_exists(arb_record, n):
                        continue
                    # Only count the arbitrator's *explicit* per-error
                    # decisions. Slots arbitrator never acted on
                    # (per-error == 'pending') are not back-filled from
                    # the segment-level action — that would falsely
                    # credit the arbitrator with decisions they did not
                    # make.
                    action = getattr(arb_record, f'action_{n}', 'pending')
                    if action not in ('accept', 'reject', 'edit'):
                        continue
                    if action == 'accept':
                        accepted_errors += 1
                    elif action == 'reject':
                        rejected_errors += 1
                    elif action == 'edit':
                        edited_errors += 1

                if arb_record.arbitrator_edited_target and arb_record.reviewer2_review:
                    ref = arb_record.reviewer2_review.reviewer2_edited_target
                    if ref and arb_record.arbitrator_edited_target.strip() != ref.strip():
                        edited_segments += 1

            audit_data['accept'] = accepted_errors
            audit_data['edit'] = edited_errors
            audit_data['edited_segments'] = edited_segments
            audit_data['reject'] = rejected_errors

        return {
            'total_errors': total_errors,
            'error_taxonomy': error_taxonomy,
            'error_taxonomy_details': error_taxonomy_details,
            'severity_profile': severity_profile,
            'workflow_audit': audit_data,
        }

    def _aggregate_stage_errors(self, queryset, stage_name):

        error_taxonomy = {
            'Accuracy': 0,
            'Terminology': 0,
            'Style': 0,
        }

        # Detailed subcategory counts
        error_taxonomy_details = {
            'Accuracy': {
                'Mistranslation': 0,
                'Addition': 0,
                'Omission': 0,
            },
            'Terminology': {
                'Wrong term': 0,
                'Inconsistent with termbase': 0,
            },
            'Style': {
                'Organization': 0,
                'Register / Brand voice': 0,
                'Awkward / Unidiomatic style': 0,
                'Inconsistent style': 0,
            },
        }

        severity_profile = {
            'Minor': 0,
            'Major': 0,
            'Critical': 0,
        }

        total_errors = 0

        # Workflow audit tracking
        total_segments = 0
        segments_with_errors = 0

        # Iterate through all segments in this stage
        for result in queryset:
            segment_has_error = False

            # Check all 3 possible errors for this segment
            for error_num in range(1, 4):
                # Check if this error should be counted based on stage flow rules
                if not self._should_count_error(stage_name, result, error_num):
                    continue

                category, severity = self._get_error_category_severity(result, error_num)

                # If this error exists, count it
                if category and category.strip():
                    total_errors += 1
                    segment_has_error = True
                    self._classify_error(category, severity, error_taxonomy,
                                       error_taxonomy_details, severity_profile)

            # For ai_processing, only count segments with errors
            # For other stages, count all records in the stage
            if stage_name == 'ai_processing':
                if segment_has_error:
                    total_segments += 1
                    segments_with_errors += 1
            else:
                total_segments += 1
                if segment_has_error:
                    segments_with_errors += 1

        # Build workflow audit data
        workflow_audit = self._build_workflow_audit(
            stage_name=stage_name,
            queryset=queryset,
            total_segments=total_segments,
            segments_with_errors=segments_with_errors
        )

        return {
            'total_errors': total_errors,
            'error_taxonomy': error_taxonomy,
            'error_taxonomy_details': error_taxonomy_details,
            'severity_profile': severity_profile,
            'workflow_audit': workflow_audit,
        }

    def _build_workflow_audit(self, stage_name, queryset, total_segments, segments_with_errors):

        audit_data = {
            'total_segments': total_segments,
            'segments_with_errors': segments_with_errors,
            'segments_without_errors': total_segments - segments_with_errors,
        }

        if stage_name == 'ai_processing':
            audit_data['completed_segments'] = queryset.filter(
                processing_status='completed'
            ).count() if hasattr(queryset.model, 'processing_status') else total_segments

        elif stage_name == 'reviewer_1':
            audit_data['segments_processed'] = queryset.filter(
                segment_status='completed'
            ).count()
            if total_segments > 0:
                accepted_errors = 0
                rejected_errors = 0
                edited_errors = 0
                edited_segments = 0

                for record in queryset:
                    for n in (1, 2, 3):
                        if not self._error_exists(record, n):
                            continue
                        action = getattr(record, f'action_{n}', 'pending')
                        # Fall back to segment-level action when per-error action not set
                        if action not in ('accept', 'reject', 'edit'):
                            action = getattr(record, 'action', 'pending')
                        if action == 'accept':
                            accepted_errors += 1
                        elif action == 'reject':
                            rejected_errors += 1
                        elif action == 'edit':
                            edited_errors += 1

                    if record.edited_target and record.ai_processing_result:
                        ref = record.ai_processing_result.edited_target or record.ai_processing_result.original_target
                        if ref and record.edited_target.strip() != ref.strip():
                            edited_segments += 1

                audit_data['accepted'] = accepted_errors
                audit_data['edited'] = edited_errors
                audit_data['edited_segments'] = edited_segments
                audit_data['rejected'] = rejected_errors

        return audit_data


class JobSourceFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = "__all__"


class JobUpdateSerializer(serializers.ModelSerializer):
    job_name = serializers.CharField(
        max_length=255, required=False, help_text="Name of the job"
    )
    source_language_id = serializers.IntegerField(
        required=False, help_text="Source language ID"
    )
    target_language_id = serializers.IntegerField(
        required=False, help_text="Target language ID"
    )
    source_column = serializers.CharField(
        required=False, help_text="Source column name for translation"
    )
    target_column = serializers.CharField(
        required=False, help_text="Target column name for translation"
    )
    file_upload_id = serializers.IntegerField(
        required=False, help_text="File upload ID from LQA module"
    )
    project_id = serializers.IntegerField(
        required=False, help_text="Project ID that this job belongs to"
    )
    ai1_provider_id = serializers.IntegerField(
        required=False, help_text="AI provider ID for first AI agent"
    )
    ai1_model_name = serializers.CharField(
        required=False, max_length=100, help_text="AI model name for first AI agent"
    )
    ai2_provider_id = serializers.IntegerField(
        required=False, help_text="AI provider ID for second AI agent"
    )
    ai2_model_name = serializers.CharField(
        required=False, max_length=100, help_text="AI model name for second AI agent"
    )
    initial_row_number = serializers.IntegerField(
        required=False,
        min_value=0,
        help_text="First row (1-based) to include during AI processing",
    )
    final_row_number = serializers.IntegerField(
        required=False,
        min_value=0,
        help_text="Last row (1-based) to include during AI processing. Use 0 to read until the end.",
    )
    percentage = serializers.FloatField(
        required=False,
        allow_null=True,
        min_value=0,
        max_value=100,
        help_text="Percentage of segments to process (0.1-100). Send 0 to disable.",
    )
    number_of_words = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
        help_text="Max number of words to process. Send 0 to disable.",
    )
    term_base_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Term base configuration ID"
    )
    style_guide_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Style guide configuration ID"
    )
    reviewer_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Reviewer user ID"
    )
    translator_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Translator user ID"
    )
    arbitrator_id = serializers.IntegerField(
        required=False, allow_null=True, help_text="Arbitrator user ID"
    )
    description = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, help_text="Job description"
    )

    class Meta:
        model = Job
        fields = [
            "job_name",
            "description",
            "source_language_id",
            "target_language_id",
            "project_id",
            "term_base_id",
            "style_guide_id",
            "source_column",
            "target_column",
            "file_upload_id",
            "reviewer_id",
            "translator_id",
            "arbitrator_id",
            "ai1_provider_id",
            "ai1_model_name",
            "ai2_provider_id",
            "ai2_model_name",
            "initial_row_number",
            "final_row_number",
            "percentage",
            "number_of_words",
        ]

    def validate_source_language_id(self, value):
        """Validate source language exists"""
        if value is not None:
            try:
                Language.objects.get(id=value)
            except Language.DoesNotExist:
                raise serializers.ValidationError(
                    f"Source language with ID {value} does not exist"
                )
        return value

    def validate_target_language_id(self, value):
        """Validate target language exists"""
        if value is not None:
            try:
                Language.objects.get(id=value)
            except Language.DoesNotExist:
                raise serializers.ValidationError(
                    f"Target language with ID {value} does not exist"
                )
        return value

    def validate_file_upload_id(self, value):
        """Validate file upload exists"""
        if value is not None:
            try:
                FileUpload.objects.get(id=value)
            except FileUpload.DoesNotExist:
                raise serializers.ValidationError(
                    f"File upload with ID {value} does not exist"
                )
        return value

    def validate_project_id(self, value):
        """Validate config exists"""
        if value is not None:
            try:
                Project.objects.get(id=value)
            except Project.DoesNotExist:
                raise serializers.ValidationError(
                    f"Project with ID {value} does not exist"
                )
        return value

    def validate_ai1_provider_id(self, value):
        """Validate AI provider 1 exists"""
        if value is not None:
            try:
                AIProvider.objects.get(id=value)
            except AIProvider.DoesNotExist:
                raise serializers.ValidationError(
                    f"AI provider 1 with ID {value} does not exist"
                )
        return value

    def validate_ai2_provider_id(self, value):
        """Validate AI provider 2 exists"""
        if value is not None:
            try:
                AIProvider.objects.get(id=value)
            except AIProvider.DoesNotExist:
                raise serializers.ValidationError(
                    f"AI provider 2 with ID {value} does not exist"
                )
        return value

    def validate_ai1_model_name(self, value):
        """Validate AI model name is not empty"""
        if value is not None and not value.strip():
            raise serializers.ValidationError("AI model 1 name cannot be empty")
        return value.strip() if value else value

    def validate_ai2_model_name(self, value):
        """Validate AI model name is not empty"""
        if value is not None and not value.strip():
            raise serializers.ValidationError("AI model 2 name cannot be empty")
        return value.strip() if value else value

    def validate_term_base_id(self, value):
        """Validate term base exists if provided"""
        if value is not None:
            try:
                TermBaseConfig.objects.get(id=value)
            except TermBaseConfig.DoesNotExist:
                raise serializers.ValidationError(
                    f"Term base with ID {value} does not exist"
                )
        return value

    def validate_style_guide_id(self, value):
        """Validate style guide exists if provided"""
        if value is not None:
            try:
                StyleGuideConfig.objects.get(id=value)
            except StyleGuideConfig.DoesNotExist:
                raise serializers.ValidationError(
                    f"Style guide with ID {value} does not exist"
                )
        return value

    def validate_translation_memory_id(self, value):
        """Validate Translation Memory exists, is processed, and matches the
        job's language pair. Mismatch returns a ``LANGUAGE_MISMATCH`` payload
        so the FE can guide the user to a TM with the right pair.
        """
        if value is None:
            return value
        from apps.translation_memory.models import TranslationMemoryConfig

        try:
            tm = TranslationMemoryConfig.objects.get(id=value, is_deleted=False)
        except TranslationMemoryConfig.DoesNotExist:
            raise serializers.ValidationError(
                f"Translation memory with ID {value} does not exist"
            )

        if not tm.is_processed:
            raise serializers.ValidationError(
                "Translation memory is not yet processed (column selection pending)"
            )

        src = self.initial_data.get("source_language_id") if hasattr(self, "initial_data") else None
        trg = self.initial_data.get("target_language_id") if hasattr(self, "initial_data") else None
        if src and tm.source_language_id and int(src) != tm.source_language_id:
            raise serializers.ValidationError(
                {
                    "code": "LANGUAGE_MISMATCH",
                    "field": "source_language",
                    "expected": tm.source_language_id,
                    "got": int(src),
                }
            )
        if trg and tm.target_language_id and int(trg) != tm.target_language_id:
            raise serializers.ValidationError(
                {
                    "code": "LANGUAGE_MISMATCH",
                    "field": "target_language",
                    "expected": tm.target_language_id,
                    "got": int(trg),
                }
            )
        return value

    def validate_reviewer_id(self, value):
        """Validate reviewer exists if provided"""
        if value is not None:
            try:
                CustomUser.objects.get(id=value)
            except CustomUser.DoesNotExist:
                raise serializers.ValidationError(
                    f"Reviewer with ID {value} does not exist"
                )
        return value

    def validate_translator_id(self, value):
        """Validate translator exists if provided"""
        if value is not None:
            try:
                CustomUser.objects.get(id=value)
            except CustomUser.DoesNotExist:
                raise serializers.ValidationError(
                    f"Translator with ID {value} does not exist"
                )
        return value

    def validate_arbitrator_id(self, value):
        """Validate arbitrator exists if provided"""
        if value is not None:
            try:
                CustomUser.objects.get(id=value)
            except CustomUser.DoesNotExist:
                raise serializers.ValidationError(
                    f"Arbitrator with ID {value} does not exist"
                )
        return value

    def validate(self, attrs):
        """Cross-field validation."""
        errors = {}

        # Check if user sent model_id instead of model_name
        if hasattr(self, 'initial_data'):
            if 'ai1_model_id' in self.initial_data:
                errors['ai1_model_id'] = [
                    "Field 'ai1_model_id' does not exist. Use 'ai1_model_name' (string) instead. "
                    "Get model names from /api/ai-providers/{provider_id}/models/"
                ]
            if 'ai2_model_id' in self.initial_data:
                errors['ai2_model_id'] = [
                    "Field 'ai2_model_id' does not exist. Use 'ai2_model_name' (string) instead. "
                    "Get model names from /api/ai-providers/{provider_id}/models/"
                ]

        # Get the job instance for partial updates
        instance = self.instance

        initial_row_number = (
            attrs.get(
                "initial_row_number",
                instance.initial_row_number if instance else 0,
            )
            or 0
        )
        final_row_number = (
            attrs.get("final_row_number", instance.final_row_number if instance else 0)
            or 0
        )

        if (
            initial_row_number
            and final_row_number
            and final_row_number > 0
            and final_row_number < initial_row_number
        ):
            errors["final_row_number"] = (
                "final_row_number must be greater than or equal to initial_row_number"
            )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def update(self, instance, validated_data):
        """Update an existing job with the validated data"""
        # Extract and update job name if provided
        if "job_name" in validated_data:
            instance.name = validated_data.pop("job_name")

        # Extract and update description if provided
        if "description" in validated_data:
            instance.description = validated_data.pop("description")

        # Update foreign key fields if provided
        if "source_language_id" in validated_data:
            instance.source_language_id = validated_data.pop("source_language_id")

        if "target_language_id" in validated_data:
            instance.target_language_id = validated_data.pop("target_language_id")

        if "file_upload_id" in validated_data:
            instance.file_upload_id = validated_data.pop("file_upload_id")

        if "project_id" in validated_data:
            instance.project_id = validated_data.pop("project_id")

        if "ai1_provider_id" in validated_data:
            instance.ai1_provider_id = validated_data.pop("ai1_provider_id")

        if "ai1_model_name" in validated_data:
            instance.ai1_model_name = validated_data.pop("ai1_model_name")

        if "ai2_provider_id" in validated_data:
            instance.ai2_provider_id = validated_data.pop("ai2_provider_id")

        if "ai2_model_name" in validated_data:
            instance.ai2_model_name = validated_data.pop("ai2_model_name")

        # Update optional foreign key fields
        if "term_base_id" in validated_data:
            instance.term_base_id = validated_data.pop("term_base_id")

        if "style_guide_id" in validated_data:
            instance.style_guide_id = validated_data.pop("style_guide_id")

        if "reviewer_id" in validated_data:
            instance.reviewer_id = validated_data.pop("reviewer_id")

        if "translator_id" in validated_data:
            instance.translator_id = validated_data.pop("translator_id")

        if "arbitrator_id" in validated_data:
            instance.arbitrator_id = validated_data.pop("arbitrator_id")

        # Update column names if provided
        if "source_column" in validated_data:
            instance.source_column = validated_data.pop("source_column")

        if "target_column" in validated_data:
            instance.target_column = validated_data.pop("target_column")

        if "initial_row_number" in validated_data:
            instance.initial_row_number = validated_data.pop("initial_row_number")

        if "final_row_number" in validated_data:
            instance.final_row_number = validated_data.pop("final_row_number")

        if "percentage" in validated_data:
            instance.percentage = validated_data.pop("percentage") or 0

        if "number_of_words" in validated_data:
            instance.number_of_words = validated_data.pop("number_of_words") or 0

        instance.save()

        return instance

class UndoJobSerializer(serializers.Serializer):
    """
    Serializer for undo job operations.
    """

    TARGET_STAGE_CHOICES = [
        ("reviewer1", "First Reviewer - Reviews AI processing results"),
        ("translator", "Translator - Accepts or rejects first review results"),
        ("reviewer2", "Second Reviewer - Reviews translator decisions and can edit"),
        ("arbitrator", "Arbitrator - Final decision maker for disputed segments"),
    ]

    target_stage = serializers.ChoiceField(
        choices=TARGET_STAGE_CHOICES,
        label="Target stage",
        help_text="Select the target stage to undo to",
        style={"base_template": "input.html", "input_type": "select"},
    )

    confirm_deletion = serializers.BooleanField(
        label="Confirm deletion",
        help_text="Confirmation that you understand data will be permanently deleted",
    )

    def validate_target_stage(self, value):
        """Validate target stage selection."""
        allowed_stages = ["reviewer1", "translator", "reviewer2", "arbitrator"]
        if value not in allowed_stages:
            raise serializers.ValidationError(
                f'Invalid target stage. Must be one of: {", ".join(allowed_stages)}'
            )
        return value

    def validate_confirm_deletion(self, value):
        """Validate deletion confirmation."""
        if not value:
            raise serializers.ValidationError(
                "confirm_deletion must be true to proceed with irreversible data deletion"
            )
        return value


