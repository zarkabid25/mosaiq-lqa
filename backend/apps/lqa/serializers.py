from pathlib import Path

from django.db.models import CharField, Q
from django.db.models.functions import Cast
from rest_framework import serializers

from apps.documents.models import Document
from apps.documents.serializers import DocumentListSerializer
from apps.jobs.models import Job
from apps.jobs.serializers import JobSerializer
from apps.languages.models import Language
from apps.languages.serializers import LanguageSerializer
from apps.lqa.models import (
    AIProcessingResult,
    Arbitrator,
    FileUpload,
    FirstReview,
    LQAConfiguration,
    LQALog,
    LQASegment,
    LQASession,
    LQATermMatch,
    LQATranslationFileUpload,
    Reviewer2,
    Translation,
)
from apps.lqa.services.pm_retroactive_service import ScoreRecalculationService
from apps.projects.models import Project
from apps.projects.serializers import ProjectSerializer


def error_action_to_is_error(action):
    if action == "reject":
        return True
    if action in ("accept", "edit"):
        return False
    return None


def _ai_has_active_error(ai) -> bool:
    """Return True if the AI row has at least one populated, non-suppressed
    error slot.

    Replaces the older ``ai.error_source == "ai"`` test in the list serializers'
    ``get_has_error`` methods. ``error_source`` is set at AI save time from the
    raw category columns and never gets re-cleared when TM later suppresses
    every slot, so the stored column would report "ai" even on a fully-rescued
    segment. Computing the answer at read time keeps the audit column intact
    while letting every consumer (FirstReview / Translation / Reviewer2 /
    Arbitrator list serializers, ``compute_segment_error_counts``, downstream
    counts.error / counts.remaining chips, the translator-stage submit
    pre-check toast) honor suppression.
    """
    if ai is None:
        return False
    if getattr(ai, "error_source", "") != "ai":
        return False
    for n in (1, 2, 3):
        cat = getattr(ai, f"error_{n}_category", "") or ""
        if cat and not getattr(ai, f"error_{n}_is_tm_suppressed", False):
            return True
    return False


def apply_is_error_action_fields(data):
    for error_num in (1, 2, 3):
        is_error_field = f"error_{error_num}_is_error"
        action_field = f"action_{error_num}"
        if is_error_field in data:
            is_error = data.pop(is_error_field)
            if is_error is not None:
                data[action_field] = "reject" if is_error else "accept"
    return data


def review_error_action_to_is_error(review, error_num):
    per_error_action = getattr(review, f"action_{error_num}", None)
    is_error = error_action_to_is_error(per_error_action)
    if is_error is not None:
        return is_error

    has_error_slot = any(
        getattr(review, f"{field}_{error_num}_{suffix}", None)
        for field, suffix in (("error", "category"), ("error", "severity"))
    ) or bool(getattr(review, f"rationale_{error_num}", None))

    ai_result = getattr(review, "ai_processing_result", None)
    if ai_result:
        has_error_slot = has_error_slot or any(
            getattr(ai_result, f"{field}_{error_num}_{suffix}", None)
            for field, suffix in (("error", "category"), ("error", "severity"))
        ) or bool(getattr(ai_result, f"rationale_{error_num}", None))

    if not has_error_slot:
        return None

    return error_action_to_is_error(getattr(review, "action", None))


def review_error_action_to_disabled_flag(review, error_num):
    return review_error_action_to_is_error(review, error_num)


class LQAConfigurationSerializer(serializers.ModelSerializer):
    source_language = LanguageSerializer(read_only=True)
    target_language = LanguageSerializer(read_only=True)
    source_language_id = serializers.IntegerField(write_only=True)
    target_language_id = serializers.IntegerField(write_only=True)

    class Meta:
        model = LQAConfiguration
        fields = [
            "id",
            "name",
            "description",
            "source_language",
            "target_language",
            "source_language_id",
            "target_language_id",
            "agent1_model",
            "agent1_temperature",
            "agent1_batch_size",
            "agent1_system_prompt",
            "agent1_user_prompt",
            "agent2_model",
            "agent2_temperature",
            "agent2_batch_size",
            "agent2_system_prompt",
            "agent2_user_prompt",
            "termbase_enabled",
            "termbase_threshold",
            "termbase_min_length",
            "style_guide_enabled",
            "style_guide_content",
            "exclude_locked",
            "exclude_100_percent",
            "exclude_repetitions",
            "wait_seconds",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]

    def validate(self, data):
        if "agent1_temperature" in data and not (0 <= data["agent1_temperature"] <= 2):
            raise serializers.ValidationError(
                "Agent 1 temperature must be between 0 and 2"
            )

        if "agent2_temperature" in data and not (0 <= data["agent2_temperature"] <= 2):
            raise serializers.ValidationError(
                "Agent 2 temperature must be between 0 and 2"
            )

        if "termbase_threshold" in data and not (
            0 <= data["termbase_threshold"] <= 100
        ):
            raise serializers.ValidationError(
                "Term base threshold must be between 0 and 100"
            )

        return data


class LQATermMatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = LQATermMatch
        fields = [
            "id",
            "segment",
            "source_term",
            "target_term",
            "match_score",
            "match_type",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class LQASegmentSerializer(serializers.ModelSerializer):
    term_matches = LQATermMatchSerializer(many=True, read_only=True)

    class Meta:
        model = LQASegment
        fields = [
            "id",
            "session",
            "segment_id",
            "segment_order",
            "original_source",
            "original_target",
            "source_text",
            "target_text",
            "source_tag_map",
            "target_tag_map",
            "locked_status",
            "tm_percent",
            "termbase_matches",
            "is_processed",
            "processing_status",
            "processed_at",
            "created_at",
            "updated_at",
            "term_matches",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "processed_at"]


class LQALogSerializer(serializers.ModelSerializer):
    class Meta:
        model = LQALog
        fields = ["id", "session", "level", "message", "step", "details", "created_at"]
        read_only_fields = ["id", "created_at"]


class LQASessionSerializer(serializers.ModelSerializer):
    configuration = LQAConfigurationSerializer(read_only=True)
    project = ProjectSerializer(read_only=True)
    job = JobSerializer(read_only=True)
    input_file = DocumentListSerializer(read_only=True)
    output_file = DocumentListSerializer(read_only=True)
    scorecard_file = DocumentListSerializer(read_only=True)

    configuration_id = serializers.IntegerField(write_only=True)
    project_id = serializers.IntegerField(write_only=True)
    input_file_id = serializers.IntegerField(write_only=True)
    job_id = serializers.IntegerField(write_only=True, required=False)

    class Meta:
        model = LQASession
        fields = [
            "id",
            "name",
            "description",
            "status",
            "current_step",
            "progress_percentage",
            "total_segments",
            "processed_segments",
            "segments_with_errors",
            "accepted_segments",
            "edited_segments",
            "rejected_segments",
            "configuration",
            "project",
            "job",
            "input_file",
            "output_file",
            "scorecard_file",
            "configuration_id",
            "project_id",
            "input_file_id",
            "job_id",
            "created_by",
            "created_at",
            "updated_at",
            "started_at",
            "completed_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "current_step",
            "progress_percentage",
            "total_segments",
            "processed_segments",
            "segments_with_errors",
            "accepted_segments",
            "edited_segments",
            "rejected_segments",
            "output_file",
            "scorecard_file",
            "created_by",
            "created_at",
            "updated_at",
            "started_at",
            "completed_at",
        ]

    def validate(self, data):
        try:
            LQAConfiguration.objects.get(id=data["configuration_id"])
        except LQAConfiguration.DoesNotExist:
            raise serializers.ValidationError("Invalid configuration ID")

        try:
            Project.objects.get(id=data["project_id"])
        except Project.DoesNotExist:
            raise serializers.ValidationError("Invalid project ID")

        try:
            Document.objects.get(id=data["input_file_id"])
        except Document.DoesNotExist:
            raise serializers.ValidationError("Invalid input file ID")

        if "job_id" in data and data["job_id"]:
            try:
                Job.objects.get(id=data["job_id"])
            except Job.DoesNotExist:
                raise serializers.ValidationError("Invalid job ID")

        return data


class LQASessionDetailSerializer(serializers.ModelSerializer):
    configuration = LQAConfigurationSerializer(read_only=True)
    project = ProjectSerializer(read_only=True)
    job = JobSerializer(read_only=True)
    input_file = DocumentListSerializer(read_only=True)
    output_file = DocumentListSerializer(read_only=True)
    scorecard_file = DocumentListSerializer(read_only=True)
    segments = LQASegmentSerializer(many=True, read_only=True)
    logs = LQALogSerializer(many=True, read_only=True)

    class Meta:
        model = LQASession
        fields = [
            "id",
            "name",
            "description",
            "status",
            "current_step",
            "progress_percentage",
            "total_segments",
            "processed_segments",
            "segments_with_errors",
            "accepted_segments",
            "edited_segments",
            "rejected_segments",
            "configuration",
            "project",
            "job",
            "input_file",
            "output_file",
            "scorecard_file",
            "segments",
            "logs",
            "created_by",
            "created_at",
            "updated_at",
            "started_at",
            "completed_at",
        ]
        read_only_fields = fields


class LQASessionCreateSerializer(serializers.ModelSerializer):

    configuration_id = serializers.IntegerField()
    project_id = serializers.IntegerField()
    input_file_id = serializers.IntegerField()
    job_id = serializers.IntegerField(required=False)

    class Meta:
        model = LQASession
        fields = [
            "name",
            "description",
            "configuration_id",
            "project_id",
            "input_file_id",
            "job_id",
        ]

    def validate(self, data):
        try:
            LQAConfiguration.objects.get(id=data["configuration_id"])
        except LQAConfiguration.DoesNotExist:
            raise serializers.ValidationError("Invalid configuration ID")

        try:
            Project.objects.get(id=data["project_id"])
        except Project.DoesNotExist:
            raise serializers.ValidationError("Invalid project ID")

        try:
            Document.objects.get(id=data["input_file_id"])
        except Document.DoesNotExist:
            raise serializers.ValidationError("Invalid input file ID")

        if "job_id" in data and data["job_id"]:
            try:
                Job.objects.get(id=data["job_id"])
            except Job.DoesNotExist:
                raise serializers.ValidationError("Invalid job ID")

        return data


class LQASessionProgressSerializer(serializers.ModelSerializer):
    class Meta:
        model = LQASession
        fields = [
            "id",
            "name",
            "status",
            "current_step",
            "progress_percentage",
            "total_segments",
            "processed_segments",
            "segments_with_errors",
            "accepted_segments",
            "edited_segments",
            "rejected_segments",
            "started_at",
            "completed_at",
            "created_at",
        ]
        read_only_fields = fields


class LQASegmentListSerializer(serializers.ModelSerializer):
    class Meta:
        model = LQASegment
        fields = [
            "id",
            "segment_id",
            "segment_order",
            "processing_status",
            "is_processed",
            "created_at",
        ]
        read_only_fields = fields


class LQATranslationFileUploadRequestSerializer(serializers.Serializer):

    file = serializers.FileField(
        help_text="Translation file to upload (supported formats: .mqxliff, .mxliff, .sdlxliff, .xliff, .xlf, .xtmxliff, .xlsx, .csv, .tsv)"
    )
    client_name = serializers.CharField(help_text="Name or domain of the client")
    source_language_code = serializers.CharField(
        help_text="Source language code (e.g., 'en', 'fr', 'es')"
    )
    target_language_code = serializers.CharField(
        help_text="Target language code (e.g., 'en', 'fr', 'es')"
    )
    project_name = serializers.CharField(
        required=False, help_text="Optional project name"
    )
    job_name = serializers.CharField(required=False, help_text="Optional job name")

    def validate_file(self, value):
        file_ext = Path(value.name).suffix.lower()
        allowed_extensions = {
            ".mqxliff": "mqxliff",
            ".mxliff": "mqxliff",
            ".sdlxliff": "sdlxliff",
            ".xtmxliff": "xtmxliff",
            ".xliff": "xliff",  # Standard XLIFF format
            ".xlf": "xliff",  # Standard XLIFF format (short extension)
            ".xlsx": "xlsx",
            ".csv": "csv",
            ".tsv": "csv",
        }

        if file_ext not in allowed_extensions:
            raise serializers.ValidationError(
                f"Unsupported file type: {file_ext}. Allowed: {', '.join(allowed_extensions.keys())}"
            )

        return value

    def validate_source_language_code(self, value):
        try:
            Language.objects.get(code=value)
            return value
        except Language.DoesNotExist:
            raise serializers.ValidationError(f"Invalid source language code: {value}")

    def validate_target_language_code(self, value):
        try:
            Language.objects.get(code=value)
            return value
        except Language.DoesNotExist:
            raise serializers.ValidationError(f"Invalid target language code: {value}")


class LQATranslationFileUploadResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = LQATranslationFileUpload
        fields = [
            "id",
            "original_filename",
            "file_type",
            "upload_status",
            "upload_progress",
            "processing_progress",
        ]


class FileUploadSerializer(serializers.ModelSerializer):
    file = serializers.FileField(
        help_text="File to upload (supported formats: .mqxliff, .mxliff, .sdlxliff, .xtmxliff, .xliff, .xlf, .xlsx, .xls, .csv, .tsv)"
    )

    class Meta:
        model = FileUpload
        fields = ["file"]

    def validate_file(self, value):
        file_ext = Path(value.name).suffix.lower()
        allowed_extensions = [
            ".mqxliff",
            ".mxliff",
            ".sdlxliff",
            ".xtmxliff",
            ".xliff",
            ".xlf",
            ".xlsx",
            ".xls",
            ".csv",
            ".tsv",
        ]

        if file_ext not in allowed_extensions:
            raise serializers.ValidationError(
                f"Unsupported file type: {file_ext}. Allowed: {', '.join(allowed_extensions)}"
            )

        return value


class FileUploadResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileUpload
        fields = [
            "id",
            "uuid",
            "slug",
            "file_name",
            "sheets",
            "include_hidden_rows",
            "include_repetition",
            "processing_task_id",
            "created_at",
            "headers",
            "total_rows",
            "total_words",
            "percentage",
        ]
        read_only_fields = ["uuid", "slug"]

    sheets = serializers.SerializerMethodField()
    total_rows = serializers.SerializerMethodField()
    total_words = serializers.SerializerMethodField()
    percentage = serializers.SerializerMethodField()

    def get_sheets(self, obj):
        return obj.headers.get("sheets", {})

    def get_total_rows(self, obj):
        if not obj.headers:
            return 0
        return (
            obj.headers.get("total_row")
            or obj.headers.get("total_rows")
            or obj.headers.get("translation_units")
            or 0
        )

    def get_total_words(self, obj):
        """Calculate total words from the file. Uses source_column from job context if available."""
        import pandas as pd
        from django.core.files.storage import default_storage

        try:
            if not obj.file_source or not default_storage.exists(obj.file_source.name):
                return 0

            file_path = default_storage.path(obj.file_source.name)
            file_ext = Path(obj.file_name).suffix.lower()

            df = None
            if file_ext in [".csv", ".tsv"]:
                delimiter = "\t" if file_ext == ".tsv" else ","
                df = pd.read_csv(file_path, delimiter=delimiter, dtype=str)
            elif file_ext in [".xlsx", ".xls"]:
                df = pd.read_excel(file_path, dtype=str)
            elif file_ext in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                from apps.lqa.services.file_parser_service import FileParserService
                file_type_map = {
                    ".xliff": "xliff", ".xlf": "xliff",
                    ".mqxliff": "mqxliff", ".sdlxliff": "sdlxliff",
                    ".mxliff": "mxliff", ".xtmxliff": "xtmxliff",
                }
                xliff_type = file_type_map.get(file_ext)
                if xliff_type:
                    parse_file, _, _ = FileParserService.get_file_processor(xliff_type)
                    df = parse_file(file_path)

            if df is None or df.empty:
                return 0

            # Try to find source column
            source_candidates = ["Source", "source", "source_text", "Source Text"]
            source_column = next(
                (col for col in source_candidates if col in df.columns), None
            )

            if not source_column:
                return 0

            return int(
                df[source_column]
                .dropna()
                .astype(str)
                .str.split()
                .str.len()
                .sum()
            )
        except Exception:
            return 0

    def get_percentage(self, obj):
        return 100


class FileUploadUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileUpload
        fields = ["include_hidden_rows", "include_repetition"]


class AIProcessingResultSerializer(serializers.ModelSerializer):
    source_text = serializers.CharField(source="original_source", read_only=True)
    target_text = serializers.CharField(source="original_target", read_only=True)

    class Meta:
        model = AIProcessingResult
        fields = [
            "id",
            "job",
            "segment_order",
            "processing_status",
            "source_text",
            "target_text",
            "lqa_status",
            "edited_target",
            "rationale",
            "error_1_category",
            "error_1_severity",
            "error_2_category",
            "error_2_severity",
            "error_3_category",
            "error_3_severity",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class FirstReviewSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()
    edited_target = serializers.SerializerMethodField()
    source_text = serializers.SerializerMethodField()
    target_text = serializers.SerializerMethodField()
    ai_edited_target = serializers.SerializerMethodField()
    ai_rationale = serializers.SerializerMethodField()
    ai_lqa_status = serializers.SerializerMethodField()
    final_error_1_category = serializers.SerializerMethodField()
    final_error_1_severity = serializers.SerializerMethodField()
    final_error_2_category = serializers.SerializerMethodField()
    final_error_2_severity = serializers.SerializerMethodField()
    final_error_3_category = serializers.SerializerMethodField()
    final_error_3_severity = serializers.SerializerMethodField()

    class Meta:
        model = FirstReview
        fields = [
            "id",
            "job",
            "segment_order",
            "ai_processing_result",
            "reviewer",
            "reviewer_name",
            "action",
            "source_text",
            "target_text",
            "ai_edited_target",
            "ai_rationale",
            "ai_lqa_status",
            "edited_target",
            "rationale",
            "error_1_category",
            "error_1_severity",
            "error_2_category",
            "error_2_severity",
            "error_3_category",
            "error_3_severity",
            "edited_target",
            "final_error_1_category",
            "final_error_1_severity",
            "final_error_2_category",
            "final_error_2_severity",
            "final_error_3_category",
            "final_error_3_severity",
            "reviewed_at",
        ]
        read_only_fields = ["id", "reviewed_at"]

    def get_reviewer_name(self, obj):
        if obj.reviewer:
            return (
                f"{obj.reviewer.first_name} {obj.reviewer.last_name}".strip()
                or obj.reviewer.username
            )
        return None

    def get_final_target_text(self, obj):
        return obj.get_final_target_text()

    def get_source_text(self, obj):
        return (
            obj.ai_processing_result.original_source
            if obj.ai_processing_result
            else None
        )

    def get_target_text(self, obj):
        return (
            obj.ai_processing_result.original_target
            if obj.ai_processing_result
            else None
        )

    def get_ai_edited_target(self, obj):
        return (
            obj.ai_processing_result.edited_target if obj.ai_processing_result else None
        )

    def get_ai_rationale(self, obj):
        return obj.ai_processing_result.rationale if obj.ai_processing_result else None

    def get_ai_lqa_status(self, obj):
        return obj.ai_processing_result.lqa_status if obj.ai_processing_result else None

    def get_final_error_1_category(self, obj):
        if obj.error_1_category:
            return obj.error_1_category
        return (
            obj.ai_processing_result.error_1_category
            if obj.ai_processing_result
            else None
        )

    def get_final_error_1_severity(self, obj):
        if obj.error_1_severity:
            return obj.error_1_severity
        return (
            obj.ai_processing_result.error_1_severity
            if obj.ai_processing_result
            else None
        )

    def get_final_error_2_category(self, obj):
        if obj.error_2_category:
            return obj.error_2_category
        return (
            obj.ai_processing_result.error_2_category
            if obj.ai_processing_result
            else None
        )

    def get_final_error_2_severity(self, obj):
        if obj.error_2_severity:
            return obj.error_2_severity
        return (
            obj.ai_processing_result.error_2_severity
            if obj.ai_processing_result
            else None
        )

    def get_final_error_3_category(self, obj):
        if obj.error_3_category:
            return obj.error_3_category
        return (
            obj.ai_processing_result.error_3_category
            if obj.ai_processing_result
            else None
        )

    def get_final_error_3_severity(self, obj):
        if obj.error_3_severity:
            return obj.error_3_severity
        return (
            obj.ai_processing_result.error_3_severity
            if obj.ai_processing_result
            else None
        )

    def validate(self, data):
        action = data.get("action")

        return data


class FirstReviewCreateSerializer(serializers.ModelSerializer):
    ai_processing_result_id = serializers.IntegerField(write_only=True)
    segment_id = serializers.IntegerField(write_only=True)
    error_1_category = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    error_1_severity = serializers.CharField(
        max_length=50, required=False, allow_blank=True
    )
    rationale_1 = serializers.CharField(
        required=False, allow_blank=True
    )
    error_2_category = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    error_2_severity = serializers.CharField(
        max_length=50, required=False, allow_blank=True
    )
    rationale_2 = serializers.CharField(
        required=False, allow_blank=True
    )
    error_3_category = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    error_3_severity = serializers.CharField(
        max_length=50, required=False, allow_blank=True
    )
    rationale_3 = serializers.CharField(
        required=False, allow_blank=True
    )
    # Individual error actions
    action_1 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject"), ("edit", "Edit")],
        required=False, default="pending"
    )
    action_2 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject"), ("edit", "Edit")],
        required=False, default="pending"
    )
    action_3 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject"), ("edit", "Edit")],
        required=False, default="pending"
    )
    error_1_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_2_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_3_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)

    class Meta:
        model = FirstReview
        fields = [
            "ai_processing_result_id",
            "segment_id",
            "edited_target",
            "error_1_category",
            "error_1_severity",
            "rationale_1",
            "action_1",
            "error_1_is_error",
            "error_2_category",
            "error_2_severity",
            "rationale_2",
            "action_2",
            "error_2_is_error",
            "error_3_category",
            "error_3_severity",
            "rationale_3",
            "action_3",
            "error_3_is_error",
        ]

    def validate(self, data):
        if not data.get("ai_processing_result_id"):
            raise serializers.ValidationError("ai_processing_result_id is required")

        if not data.get("segment_id"):
            raise serializers.ValidationError("segment_id is required")

        return apply_is_error_action_fields(data)

    def create(self, validated_data):
        from apps.lqa.services.pm_retroactive_service import ScoreRecalculationService
        job = self.context.get("job")
        if not job:
            raise serializers.ValidationError("Job context is required")

        ai_result_id = validated_data.pop("ai_processing_result_id")
        segment_id = validated_data.pop("segment_id")

        try:
            ai_result = AIProcessingResult.objects.get(
                id=ai_result_id, job=job, is_deleted=False
            )
        except AIProcessingResult.DoesNotExist:
            raise serializers.ValidationError(
                f"AI processing result with ID {ai_result_id} not found for this job"
            )

        existing_review = FirstReview.objects.filter(
            job=job,
            segment_order=ai_result.segment_order,
            ai_processing_result=ai_result,
            is_deleted=False,
        ).first()

        if existing_review:
            old_action = existing_review.action
            new_action = validated_data.get("action", old_action)
           
            for field, value in validated_data.items():
                setattr(existing_review, field, value)
            existing_review.save()
            self._existing_review = True
           
            if old_action != new_action:
                ScoreRecalculationService.recalculate_from_first_review(
                    job, old_action=old_action, new_action=new_action
                )
           
            return existing_review

        validated_data.update(
            {
                "job": job,
                "segment_order": ai_result.segment_order,
                "ai_processing_result": ai_result,
            }
        )

        if "request" in self.context and hasattr(self.context["request"], "user"):
            validated_data["reviewer"] = self.context["request"].user

        return super().create(validated_data)


class FirstReviewListSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()
    action_display = serializers.CharField(source="get_action_display", read_only=True)
    ai_processing_result_id = serializers.IntegerField(
        source="ai_processing_result.id", read_only=True
    )

    source_text = serializers.SerializerMethodField()
    target_text = serializers.SerializerMethodField()
    has_error = serializers.SerializerMethodField()
    error_1_is_error = serializers.SerializerMethodField()
    error_2_is_error = serializers.SerializerMethodField()
    error_3_is_error = serializers.SerializerMethodField()

    class Meta:
        model = FirstReview
        fields = [
            "id",
            "job",
            "segment_order",
            "ai_processing_result_id",
            "reviewer_name",
            "action",
            "action_display",
            "segment_status",
            "source_text",
            "target_text",
            "edited_target",
            "has_error",
            "error_1_category",
            "error_1_severity",
            "rationale_1",
            "action_1",
            "error_1_is_error",
            "error_2_category",
            "error_2_severity",
            "rationale_2",
            "action_2",
            "error_2_is_error",
            "error_3_category",
            "error_3_severity",
            "rationale_3",
            "action_3",
            "error_3_is_error",
            "reviewed_at",
        ]

    def get_error_1_is_error(self, obj):
        return review_error_action_to_is_error(obj, 1)

    def get_error_2_is_error(self, obj):
        return review_error_action_to_is_error(obj, 2)

    def get_error_3_is_error(self, obj):
        return review_error_action_to_is_error(obj, 3)

    def get_has_error(self, obj):
        """Return an object describing the error state and where it came from.

        Shape::

            {"value": True,  "source": "manual"}  # reviewer wrote error_*_category
            {"value": True,  "source": "ai"}      # error came purely from AI
            {"value": False, "source": None}      # no error from any source

        Reads the persisted ``error_source`` columns added in migration
        0015 — manual overrides win first, then we cascade up to the AI row.
        The AI check goes through :func:`_ai_has_active_error` so TM-suppressed
        slots are treated as no-error.
        """
        if obj.error_source == "manual":
            return {"value": True, "source": "manual"}
        ai = getattr(obj, "ai_processing_result", None)
        if _ai_has_active_error(ai):
            return {"value": True, "source": "ai"}
        return {"value": False, "source": None}

    def get_reviewer_name(self, obj):
        if obj.reviewer:
            return (
                f"{obj.reviewer.first_name} {obj.reviewer.last_name}".strip()
                or obj.reviewer.username
            )
        return None

    def get_source_text(self, obj):
        return (
            obj.ai_processing_result.original_source
            if obj.ai_processing_result
            else None
        )

    def get_target_text(self, obj):
        return (
            obj.ai_processing_result.original_target
            if obj.ai_processing_result
            else None
        )

    def to_representation(self, instance):
        """Return unified First Review view with fallback to AI where needed.
        - edited_target: reviewer.edited_target -> ai.edited_target -> ai.original_target
        - rationale_n: reviewer.rationale_n -> ai.rationale_n (individual for each error)
        - error_n_*: reviewer.error_n_* -> ai.error_n_*
        Also ensure error_2_*, error_3_*, rationale_2, and rationale_3 keys exist (None when not available).
        """
        data = super().to_representation(instance)
        ai = instance.ai_processing_result

        edited_target = (
            instance.edited_target
            or (ai.edited_target if ai else None)
            or (ai.original_target if ai else None)
        )
        data["edited_target"] = edited_target

        # Fallback logic for each error and its rationale
        data["error_1_category"] = instance.error_1_category or (
            ai.error_1_category if ai else None
        )
        data["error_1_severity"] = instance.error_1_severity or (
            ai.error_1_severity if ai else None
        )
        data["rationale_1"] = instance.rationale_1 or (ai.rationale_1 if ai else None)

        data["error_2_category"] = instance.error_2_category or (
            ai.error_2_category if ai else None
        )
        data["error_2_severity"] = instance.error_2_severity or (
            ai.error_2_severity if ai else None
        )
        data["rationale_2"] = instance.rationale_2 or (ai.rationale_2 if ai else None)

        data["error_3_category"] = instance.error_3_category or (
            ai.error_3_category if ai else None
        )
        data["error_3_severity"] = instance.error_3_severity or (
            ai.error_3_severity if ai else None
        )
        data["rationale_3"] = instance.rationale_3 or (ai.rationale_3 if ai else None)

        for key in list(data.keys()):
            if key.startswith("ai_") and key != "ai_processing_result_id":
                data.pop(key, None)

        return data


class TranslationSerializer(serializers.ModelSerializer):
    """Serializer for Translation model"""

    translator_name = serializers.SerializerMethodField()
    edited_target = serializers.SerializerMethodField()

    # Get data from first review
    first_review_source_text = serializers.SerializerMethodField()
    first_review_target_text = serializers.SerializerMethodField()
    first_review_final_target_text = serializers.SerializerMethodField()
    first_review_rationale = serializers.SerializerMethodField()
    first_review_action = serializers.SerializerMethodField()

    final_error_1_category = serializers.SerializerMethodField()
    final_error_1_severity = serializers.SerializerMethodField()
    final_error_2_category = serializers.SerializerMethodField()
    final_error_2_severity = serializers.SerializerMethodField()
    final_error_3_category = serializers.SerializerMethodField()
    final_error_3_severity = serializers.SerializerMethodField()

    # Per-error rationales
    rationale_1 = serializers.SerializerMethodField()
    rationale_2 = serializers.SerializerMethodField()
    rationale_3 = serializers.SerializerMethodField()

    class Meta:
        model = Translation
        fields = [
            "id",
            "job",
            "segment_order",
            "first_review",
            "translator",
            "translator_name",
            "action",
            "action_1",
            "action_2",
            "action_3",
            "first_review_source_text",
            "first_review_target_text",
            "first_review_final_target_text",
            "first_review_rationale",
            "first_review_action",
            "comment_1",
            "comment_2",
            "comment_3",
            "edited_target",
            "final_error_1_category",
            "final_error_1_severity",
            "final_error_2_category",
            "final_error_2_severity",
            "final_error_3_category",
            "final_error_3_severity",
            "rationale_1",
            "rationale_2",
            "rationale_3",
            "translated_at",
        ]
        read_only_fields = ["id", "translated_at"]

    def get_translator_name(self, obj):
        if obj.translator:
            return (
                f"{obj.translator.first_name} {obj.translator.last_name}".strip()
                or obj.translator.username
            )
        return None

    def get_final_target_text(self, obj):
        return obj.get_final_target_text()

    def get_first_review_source_text(self, obj):
        """Get source text from first review's AI processing result"""
        if obj.first_review and obj.first_review.ai_processing_result:
            return obj.first_review.ai_processing_result.original_source
        return None

    def get_first_review_target_text(self, obj):
        """Get target text from first review's AI processing result"""
        if obj.first_review and obj.first_review.ai_processing_result:
            return obj.first_review.ai_processing_result.original_target
        return None

    def get_first_review_final_target_text(self, obj):
        """Get first review's final target text"""
        if obj.first_review:
            return obj.first_review.get_final_target_text()
        return None

    def get_first_review_rationale(self, obj):
        """Get first review's rationale"""
        if obj.first_review:
            # Prefer reviewer rationale; fallback to AI rationale if reviewer rationale is empty
            if obj.first_review.rationale:
                return obj.first_review.rationale
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.rationale
        return None

    def get_first_review_action(self, obj):
        if obj.first_review:
            return obj.first_review.action
        return None

    def get_final_error_1_category(self, obj):
        return obj.get_final_error_1_category()

    def get_final_error_1_severity(self, obj):
        return obj.get_final_error_1_severity()

    def get_final_error_2_category(self, obj):
        return obj.get_final_error_2_category()

    def get_final_error_2_severity(self, obj):
        return obj.get_final_error_2_severity()

    def get_final_error_3_category(self, obj):
        return obj.get_final_error_3_category()

    def get_final_error_3_severity(self, obj):
        return obj.get_final_error_3_severity()

    def get_rationale_1(self, obj):
        """Get rationale for error 1 from first review"""
        if obj.first_review:
            # Check if first review has rationale_1, otherwise get from AI
            if hasattr(obj.first_review, 'rationale_1') and obj.first_review.rationale_1:
                return obj.first_review.rationale_1
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.rationale_1
        return None

    def get_rationale_2(self, obj):
        """Get rationale for error 2 from first review"""
        if obj.first_review:
            if hasattr(obj.first_review, 'rationale_2') and obj.first_review.rationale_2:
                return obj.first_review.rationale_2
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.rationale_2
        return None

    def get_rationale_3(self, obj):
        """Get rationale for error 3 from first review"""
        if obj.first_review:
            if hasattr(obj.first_review, 'rationale_3') and obj.first_review.rationale_3:
                return obj.first_review.rationale_3
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.rationale_3
        return None


class TranslationCreateSerializer(serializers.ModelSerializer):
    first_review_id = serializers.IntegerField(write_only=True)
    segment_id = serializers.IntegerField(write_only=True)
    # Per-error actions. No default — partial updates must not clobber
    # untouched slots' previously-saved actions.
    action_1 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    action_2 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    action_3 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    error_1_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_2_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_3_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    # Per-error comments
    comment_1 = serializers.CharField(required=False, allow_blank=True)
    comment_2 = serializers.CharField(required=False, allow_blank=True)
    comment_3 = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Translation
        fields = [
            "first_review_id",
            "segment_id",
            "action_1",
            "error_1_is_error",
            "comment_1",
            "action_2",
            "error_2_is_error",
            "comment_2",
            "action_3",
            "error_3_is_error",
            "comment_3",
        ]

    def validate(self, data):
        """Custom validation"""
        # Action is optional and auto-calculated - no validation needed
        return apply_is_error_action_fields(data)

    def create(self, validated_data):
        job = self.context.get("job")
        if not job:
            raise serializers.ValidationError("Job context is required")

        first_review_id = validated_data.pop("first_review_id")
        segment_id = validated_data.pop("segment_id")

        try:
            first_review = FirstReview.objects.get(
                id=first_review_id, job=job, is_deleted=False
            )
        except FirstReview.DoesNotExist:
            raise serializers.ValidationError(
                f"First review with ID {first_review_id} not found for this job"
            )

        existing_translation = Translation.objects.filter(
            job=job,
            segment_order=first_review.segment_order,
            first_review=first_review,
            is_deleted=False,
        ).first()

        if existing_translation:
            old_action = existing_translation.action
            new_action = validated_data.get("action", old_action)
           
            for field, value in validated_data.items():
                setattr(existing_translation, field, value)
            existing_translation.save()
            self._existing_translation = True

            # NOTE: Translator stage does NOT recalculate scores
            # Scores are inherited from Reviewer 1 (see stage_completion_service.py line 142-144)
            # Translator only validates (agree/disagree) - they don't change errors

            return existing_translation

        validated_data.update(
            {
                "job": job,
                "segment_order": first_review.segment_order,
                "first_review": first_review,
            }
        )

        if "request" in self.context and hasattr(self.context["request"], "user"):
            validated_data["translator"] = self.context["request"].user

        return super().create(validated_data)


class TranslationCreateBySegmentSerializer(serializers.ModelSerializer):
    segment_id = serializers.IntegerField(write_only=True)

    # Per-error actions. No default — partial updates must not clobber
    # untouched slots' previously-saved actions.
    action_1 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    action_2 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    action_3 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    error_1_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_2_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_3_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
   
    # Per-error comments
    comment_1 = serializers.CharField(required=False, allow_blank=True)
    comment_2 = serializers.CharField(required=False, allow_blank=True)
    comment_3 = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Translation
        fields = [
            "segment_id",
            "action_1",
            "error_1_is_error",
            "comment_1",
            "action_2",
            "error_2_is_error",
            "comment_2",
            "action_3",
            "error_3_is_error",
            "comment_3",
        ]

    def validate(self, data):
        """Custom validation - no longer requires segment-level action"""
        return apply_is_error_action_fields(data)

    def create(self, validated_data):
        job = self.context.get("job")
        segment_order = validated_data.pop("segment_id")  # Remove from validated_data

        if not job:
            raise serializers.ValidationError("Job context is required")

        first_review = FirstReview.objects.filter(
            job=job, segment_order=segment_order, is_deleted=False
        ).first()

        if not first_review:
            raise serializers.ValidationError(
                f"First review not found for segment {segment_order} in job {job.id}"
            )

        # Check if first review is eligible for translation (accept or edit)
        if first_review.action not in ["accept", "edit"]:
            raise serializers.ValidationError(
                f"Segment {segment_order} is not eligible for translation. First review action: {first_review.action}"
            )

        existing_translation = Translation.objects.filter(
            job=job,
            segment_order=segment_order,
            first_review=first_review,
            is_deleted=False,
        ).first()

        if existing_translation:
            # Update existing translation
            for field, value in validated_data.items():
                setattr(existing_translation, field, value)
            existing_translation.save()  # Model's save() auto-calculates segment action
            self._existing_translation = True
            return existing_translation

        # Create new translation
        validated_data.update(
            {
                "job": job,
                "segment_order": segment_order,
                "first_review": first_review,
            }
        )

        if "request" in self.context and hasattr(self.context["request"], "user"):
            validated_data["translator"] = self.context["request"].user

        return super().create(validated_data)


class TranslationListSerializer(serializers.ModelSerializer):
    """Serializer for listing Translation with full information"""

    translator_name = serializers.SerializerMethodField()
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    # Get data from first review
    source_text = serializers.SerializerMethodField()
    target_text = serializers.SerializerMethodField()
    edited_target = serializers.SerializerMethodField()
    first_review_action = serializers.SerializerMethodField()

    # Per-error rationales
    rationale_1 = serializers.SerializerMethodField()
    rationale_2 = serializers.SerializerMethodField()
    rationale_3 = serializers.SerializerMethodField()

    # Error fields - show first review errors if available, otherwise AI result errors
    error_1_category = serializers.SerializerMethodField()
    error_1_severity = serializers.SerializerMethodField()
    error_2_category = serializers.SerializerMethodField()
    error_2_severity = serializers.SerializerMethodField()
    error_3_category = serializers.SerializerMethodField()
    error_3_severity = serializers.SerializerMethodField()
    has_error = serializers.SerializerMethodField()
    error_1_is_error = serializers.SerializerMethodField()
    error_2_is_error = serializers.SerializerMethodField()
    error_3_is_error = serializers.SerializerMethodField()

    class Meta:
        model = Translation
        fields = [
            "id",
            "job",
            "segment_order",
            "first_review",
            "translator_name",
            "action",
            "action_display",
            "segment_status",
            "action_1",
            "action_2",
            "action_3",
            "comment_1",
            "comment_2",
            "comment_3",
            "source_text",
            "target_text",
            "edited_target",
            "first_review_action",
            "has_error",
            "error_1_category",
            "error_1_severity",
            "error_1_is_error",
            "rationale_1",
            "error_2_category",
            "error_2_severity",
            "error_2_is_error",
            "rationale_2",
            "error_3_category",
            "error_3_severity",
            "error_3_is_error",
            "rationale_3",
            "translated_at",
        ]

    def get_has_error(self, obj):
        """Return ``{"value": bool, "source": "ai" | "manual" | None}``.

        Translation has no ``error_source`` column of its own — translators
        can't override errors at this stage — so we cascade up through
        ``first_review`` to find the original source of the error.
        """
        fr = getattr(obj, "first_review", None)
        if fr is None:
            return {"value": False, "source": None}
        if fr.error_source == "manual":
            return {"value": True, "source": "manual"}
        ai = getattr(fr, "ai_processing_result", None)
        if _ai_has_active_error(ai):
            return {"value": True, "source": "ai"}
        return {"value": False, "source": None}

    def get_translator_name(self, obj):
        if obj.translator:
            return (
                f"{obj.translator.first_name} {obj.translator.last_name}".strip()
                or obj.translator.username
            )
        return None

    def get_source_text(self, obj):
        if obj.first_review and obj.first_review.ai_processing_result:
            return obj.first_review.ai_processing_result.original_source
        return None

    def get_target_text(self, obj):
        if obj.first_review and obj.first_review.ai_processing_result:
            return obj.first_review.ai_processing_result.original_target
        return None

    def get_edited_target(self, obj):
        """Get edited target (First Review final target), fallback to AI original target"""
        if obj.first_review:
            value = obj.first_review.get_final_target_text()
            if value:
                return value
            # Fallback to AI original target if no final
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.original_target
        return None

    def get_first_review_action(self, obj):
        if obj.first_review:
            return obj.first_review.action
        return None

    def _reviewer1_accepted(self, obj, error_num):
        """Return True if this error slot should be visible to the translator.

        Includes every reviewer1 action — 'accept', 'edit', AND 'reject' —
        because the translator needs to see the discarded slot too (rendered
        as a locked "Rejected/Removed" card via ``error_N_is_error: true``).
        Hiding category/severity/rationale on reject would leave the FE with
        ``is_error=true`` next to null details, which the renderer drops as
        "no error here" — making the discarded error vanish after every save.
        """
        if not obj.first_review:
            return False
        per_error_action = getattr(obj.first_review, f'action_{error_num}', None)
        if per_error_action in ('accept', 'edit', 'reject'):
            return True
        # per_error_action is None or 'pending' → reviewer only set segment-level action
        return obj.first_review.action in ('accept', 'edit', 'reject')

    def _reviewer1_error_is_error(self, obj, error_num):
        """Return R1's per-error is_error stance for this slot.

        Uses the per-error ``action_N`` directly without falling back to R1's
        segment-level action. The segment-level fallback would mark every
        slot as is_error=true whenever R1's segment action ends up 'reject'
        (auto-derived when any single per-error is 'reject'), which then
        forces the translator FE to lock and submit ``action_N='reject'``
        on slots R1 never actually rejected — that 'reject' then propagates
        all the way to Reviewer2 as is_error=true. Per-error only keeps the
        signal honest: only slots R1 explicitly rejected come through as
        ``True``.
        """
        if not obj.first_review:
            return None
        return error_action_to_is_error(
            getattr(obj.first_review, f'action_{error_num}', None)
        )

    def get_error_1_is_error(self, obj):
        return self._reviewer1_error_is_error(obj, 1)

    def get_error_2_is_error(self, obj):
        return self._reviewer1_error_is_error(obj, 2)

    def get_error_3_is_error(self, obj):
        return self._reviewer1_error_is_error(obj, 3)

    def get_rationale_1(self, obj):
        """Get rationale for error 1 — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 1):
            return None
        if obj.first_review:
            if hasattr(obj.first_review, 'rationale_1') and obj.first_review.rationale_1:
                return obj.first_review.rationale_1
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.rationale_1
        return None

    def get_rationale_2(self, obj):
        """Get rationale for error 2 — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 2):
            return None
        if obj.first_review:
            if hasattr(obj.first_review, 'rationale_2') and obj.first_review.rationale_2:
                return obj.first_review.rationale_2
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.rationale_2
        return None

    def get_rationale_3(self, obj):
        """Get rationale for error 3 — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 3):
            return None
        if obj.first_review:
            if hasattr(obj.first_review, 'rationale_3') and obj.first_review.rationale_3:
                return obj.first_review.rationale_3
            if obj.first_review.ai_processing_result:
                return obj.first_review.ai_processing_result.rationale_3
        return None

    def get_error_1_category(self, obj):
        """Get error 1 category — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 1):
            return None
        if obj.first_review:
            return obj.first_review.get_final_error_1_category()
        return None

    def get_error_1_severity(self, obj):
        """Get error 1 severity — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 1):
            return None
        if obj.first_review:
            return obj.first_review.get_final_error_1_severity()
        return None

    def get_error_2_category(self, obj):
        """Get error 2 category — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 2):
            return None
        if obj.first_review:
            return obj.first_review.get_final_error_2_category()
        return None

    def get_error_2_severity(self, obj):
        """Get error 2 severity — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 2):
            return None
        if obj.first_review:
            return obj.first_review.get_final_error_2_severity()
        return None

    def get_error_3_category(self, obj):
        """Get error 3 category — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 3):
            return None
        if obj.first_review:
            return obj.first_review.get_final_error_3_category()
        return None

    def get_error_3_severity(self, obj):
        """Get error 3 severity — only if reviewer1 accepted/edited it."""
        if not self._reviewer1_accepted(obj, 3):
            return None
        if obj.first_review:
            return obj.first_review.get_final_error_3_severity()
        return None


class Reviewer2Serializer(serializers.ModelSerializer):
    """Serializer for detailed Reviewer2 display"""

    # Reviewer2 name
    reviewer2_name = serializers.SerializerMethodField()

    # Edited target (reviewer2's if edit, else translation/first review final)
    edited_target = serializers.SerializerMethodField()

    # First review context (translator does not edit)
    first_review_action = serializers.SerializerMethodField()
    first_review_rationale = serializers.SerializerMethodField()
    first_review_source_text = serializers.SerializerMethodField()
    first_review_target_text = serializers.SerializerMethodField()
    first_review_final_target_text = serializers.SerializerMethodField()

    # Translator comments (visible to reviewer2)
    translator_comment = serializers.SerializerMethodField()
    translator_comment_1 = serializers.SerializerMethodField()
    translator_comment_2 = serializers.SerializerMethodField()
    translator_comment_3 = serializers.SerializerMethodField()

    # Final error data (reviewer2's if provided, else translation's)
    final_error_1_category = serializers.SerializerMethodField()
    final_error_1_severity = serializers.SerializerMethodField()
    final_error_2_category = serializers.SerializerMethodField()
    final_error_2_severity = serializers.SerializerMethodField()
    final_error_3_category = serializers.SerializerMethodField()
    final_error_3_severity = serializers.SerializerMethodField()

    class Meta:
        model = Reviewer2
        fields = [
            "id",
            "job",
            "segment_order",
            "translation",
            "reviewer2",
            "reviewer2_name",
            "action",
            "action_1",
            "comment_1",
            "action_2",
            "comment_2",
            "action_3",
            "comment_3",
            "reviewer2_edited_target",
            "reviewer2_rationale",
            "reviewer2_error_1_category",
            "reviewer2_error_1_severity",
            "reviewer2_error_2_category",
            "reviewer2_error_2_severity",
            "reviewer2_error_3_category",
            "reviewer2_error_3_severity",
            "reviewed_at",
            "updated_at",
            # First review context
            "first_review_action",
            "first_review_rationale",
            "first_review_source_text",
            "first_review_target_text",
            "first_review_final_target_text",
            # Translator comments
            "translator_comment",
            "translator_comment_1",
            "translator_comment_2",
            "translator_comment_3",
            # Final consolidated data
            "edited_target",
            "final_error_1_category",
            "final_error_1_severity",
            "final_error_2_category",
            "final_error_2_severity",
            "final_error_3_category",
            "final_error_3_severity",
        ]
        read_only_fields = ["id", "reviewed_at", "updated_at"]

    def get_reviewer2_name(self, obj):
        """Get reviewer2's name"""
        if obj.reviewer2:
            return (
                f"{obj.reviewer2.first_name} {obj.reviewer2.last_name}".strip()
                or obj.reviewer2.username
            )
        return None

    def get_edited_target(self, obj):
        """Get edited target same as final consolidated target text"""
        return obj.get_final_target_text()

    def get_first_review_action(self, obj):
        """Get first review action"""
        if obj.translation and obj.translation.first_review:
            return obj.translation.first_review.action
        return None

    def get_first_review_rationale(self, obj):
        """Get first review rationale"""
        if obj.translation and obj.translation.first_review:
            # Prefer reviewer rationale; fallback to AI rationale if empty
            if obj.translation.first_review.rationale:
                return obj.translation.first_review.rationale
            if obj.translation.first_review.ai_processing_result:
                return obj.translation.first_review.ai_processing_result.rationale
        return None

    def get_first_review_source_text(self, obj):
        """Get first review source text"""
        if (
            obj.translation
            and obj.translation.first_review
            and obj.translation.first_review.ai_processing_result
        ):
            return obj.translation.first_review.ai_processing_result.original_source
        return None

    def get_first_review_target_text(self, obj):
        """Get first review target text"""
        if (
            obj.translation
            and obj.translation.first_review
            and obj.translation.first_review.ai_processing_result
        ):
            return obj.translation.first_review.ai_processing_result.original_target
        return None

    def get_first_review_final_target_text(self, obj):
        """Get first review final target text"""
        if obj.translation and obj.translation.first_review:
            return obj.translation.first_review.get_final_target_text()
        return None

    def get_translator_comment(self, obj):
        """Get translator's general comment"""
        if obj.translation:
            return obj.translation.comment
        return None

    def get_translator_comment_1(self, obj):
        """Get translator's comment for error 1"""
        if obj.translation:
            return obj.translation.comment_1
        return None

    def get_translator_comment_2(self, obj):
        """Get translator's comment for error 2"""
        if obj.translation:
            return obj.translation.comment_2
        return None

    def get_translator_comment_3(self, obj):
        """Get translator's comment for error 3"""
        if obj.translation:
            return obj.translation.comment_3
        return None

    def get_final_error_1_category(self, obj):
        """Get final error 1 category"""
        return obj.get_final_error_1_category()

    def get_final_error_1_severity(self, obj):
        """Get final error 1 severity"""
        return obj.get_final_error_1_severity()

    def get_final_error_2_category(self, obj):
        """Get final error 2 category"""
        return obj.get_final_error_2_category()

    def get_final_error_2_severity(self, obj):
        """Get final error 2 severity"""
        return obj.get_final_error_2_severity()

    def get_final_error_3_category(self, obj):
        """Get final error 3 category"""
        return obj.get_final_error_3_category()

    def get_final_error_3_severity(self, obj):
        """Get final error 3 severity"""
        return obj.get_final_error_3_severity()


class Reviewer2CreateBySegmentSerializer(serializers.ModelSerializer):
    """Serializer for creating Reviewer2 reviews via segment-specific or main POST API"""

    # Write-only field for finding the translation
    segment_id = serializers.IntegerField(
        write_only=True, help_text="ID of the segment being reviewed"
    )

    # Per-error actions. No default — partial updates must not clobber
    # untouched slots' previously-saved actions. Only fields explicitly sent
    # by the client should make it into validated_data.
    action_1 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    action_2 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    action_3 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False,
    )
    error_1_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_2_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_3_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)

    # Per-error comments
    comment_1 = serializers.CharField(required=False, allow_blank=True)
    comment_2 = serializers.CharField(required=False, allow_blank=True)
    comment_3 = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Reviewer2
        fields = [
            "segment_id",
            "action_1",
            "error_1_is_error",
            "comment_1",
            "action_2",
            "error_2_is_error",
            "comment_2",
            "action_3",
            "error_3_is_error",
            "comment_3",
            "reviewer2_edited_target",
            "reviewer2_rationale",
            "reviewer2_error_1_category",
            "reviewer2_error_1_severity",
            "reviewer2_error_2_category",
            "reviewer2_error_2_severity",
            "reviewer2_error_3_category",
            "reviewer2_error_3_severity",
        ]

    def validate(self, data):
        """Validate the data"""
        # No validation required for edit action - reviewer2_edited_target is optional
        return apply_is_error_action_fields(data)

    def create(self, validated_data):
        """Create or update Reviewer2 review"""
       
        # Extract segment_id and remove it from validated_data
        segment_id = validated_data.pop("segment_id")

        # Get job from context
        job = self.context["job"]

        # Find the translation for this segment
        try:
            translation = Translation.objects.get(
                job=job, segment_order=segment_id, is_deleted=False
            )
        except Translation.DoesNotExist:
            raise serializers.ValidationError(
                f"No translation found for segment {segment_id}"
            )

        # Check if segment is eligible for reviewer2 (rejected by translator)
        if translation.action != "reject":
            raise serializers.ValidationError(
                f"Segment {segment_id} is not eligible for reviewer2. Translation action: {translation.action}"
            )

        # Auto-assign reviewer2 from request context
        if (
            hasattr(self.context.get("request"), "user")
            and self.context["request"].user.is_authenticated
        ):
            validated_data["reviewer2"] = self.context["request"].user

        # Set required fields
        validated_data.update(
            {"job": job, "segment_order": segment_id, "translation": translation}
        )

        # Check if Reviewer2 record already exists
        existing_reviewer2 = Reviewer2.objects.filter(
            job=job, segment_order=segment_id, is_deleted=False
        ).first()

        if existing_reviewer2:
            old_action = existing_reviewer2.action
            new_action = validated_data.get("action", old_action)
           
            # Update existing record
            for field, value in validated_data.items():
                setattr(existing_reviewer2, field, value)
            existing_reviewer2.save()
           
            # If action changed, trigger score recalculation
            if old_action != new_action:
                ScoreRecalculationService.recalculate_from_reviewer2(
                    job, old_action=old_action, new_action=new_action
                )
           
            return existing_reviewer2
        else:
            # Create new record
            reviewer2_review = Reviewer2.objects.create(**validated_data)
            return reviewer2_review


class Reviewer2ListSerializer(serializers.ModelSerializer):
    """Serializer for listing Reviewer2 reviews - Simplified format"""

    # Reviewer2 name
    reviewer2_name = serializers.SerializerMethodField()
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    # Source and target text from first review
    source_text = serializers.SerializerMethodField()
    target_text = serializers.SerializerMethodField()

    # Final consolidated data
    edited_target = serializers.SerializerMethodField()

    # Per-error rationales
    rationale_1 = serializers.SerializerMethodField()
    rationale_2 = serializers.SerializerMethodField()
    rationale_3 = serializers.SerializerMethodField()

    # Simplified error fields
    error_1_category = serializers.SerializerMethodField()
    error_1_severity = serializers.SerializerMethodField()
    error_2_category = serializers.SerializerMethodField()
    error_2_severity = serializers.SerializerMethodField()
    error_3_category = serializers.SerializerMethodField()
    error_3_severity = serializers.SerializerMethodField()
    has_error = serializers.SerializerMethodField()

    # Translator's comments (from Translation stage)
    translator_comment_1 = serializers.SerializerMethodField()
    translator_comment_2 = serializers.SerializerMethodField()
    translator_comment_3 = serializers.SerializerMethodField()
    translator_action_1 = serializers.SerializerMethodField()
    translator_action_2 = serializers.SerializerMethodField()
    translator_action_3 = serializers.SerializerMethodField()
    error_1_is_error = serializers.SerializerMethodField()
    error_2_is_error = serializers.SerializerMethodField()
    error_3_is_error = serializers.SerializerMethodField()

    # Per-slot actionability flag for the FE: True means R2 must (or may)
    # decide this slot, False means show as read-only context (R1-locked or
    # already settled by translator).
    error_1_is_actionable = serializers.SerializerMethodField()
    error_2_is_actionable = serializers.SerializerMethodField()
    error_3_is_actionable = serializers.SerializerMethodField()

    class Meta:
        model = Reviewer2
        fields = [
            "id",
            "job",
            "segment_order",
            "reviewer2",
            "reviewer2_name",
            "action",
            "action_1",
            "comment_1",
            "action_2",
            "comment_2",
            "action_3",
            "comment_3",
            "action_display",
            "segment_status",
            "source_text",
            "target_text",
            "edited_target",
            "rationale_1",
            "rationale_2",
            "rationale_3",
            "has_error",
            "error_1_category",
            "error_1_severity",
            "error_1_is_error",
            "error_1_is_actionable",
            "error_2_category",
            "error_2_severity",
            "error_2_is_error",
            "error_2_is_actionable",
            "error_3_category",
            "error_3_severity",
            "error_3_is_error",
            "error_3_is_actionable",
            # Translator's comments and actions
            "translator_action_1",
            "translator_comment_1",
            "translator_action_2",
            "translator_comment_2",
            "translator_action_3",
            "translator_comment_3",
            "reviewed_at",
            "updated_at",
        ]

    def get_has_error(self, obj):
        """Return ``{"value": bool, "source": "ai" | "manual" | None}``.

        Cascade: Reviewer2 (manual override) → FirstReview (manual override)
        → AIProcessingResult (AI). The first ``"manual"`` we hit wins; if we
        only see an AI error at the top, source is ``"ai"``.
        """
        if obj.error_source == "manual":
            return {"value": True, "source": "manual"}
        translation = getattr(obj, "translation", None)
        fr = getattr(translation, "first_review", None) if translation else None
        if fr is not None:
            if fr.error_source == "manual":
                return {"value": True, "source": "manual"}
            ai = getattr(fr, "ai_processing_result", None)
            if _ai_has_active_error(ai):
                return {"value": True, "source": "ai"}
        return {"value": False, "source": None}

    def get_reviewer2_name(self, obj):
        """Get reviewer2's name"""
        if obj.reviewer2:
            return (
                f"{obj.reviewer2.first_name} {obj.reviewer2.last_name}".strip()
                or obj.reviewer2.username
            )
        return None

    def get_source_text(self, obj):
        """Get source text from first review"""
        if (
            obj.translation
            and obj.translation.first_review
            and obj.translation.first_review.ai_processing_result
        ):
            return obj.translation.first_review.ai_processing_result.original_source
        return None

    def get_target_text(self, obj):
        """Get target text from first review"""
        if (
            obj.translation
            and obj.translation.first_review
            and obj.translation.first_review.ai_processing_result
        ):
            return obj.translation.first_review.ai_processing_result.original_target
        return None

    def get_edited_target(self, obj):
        """Get edited target (latest consolidated target: Reviewer2 → Translation → First Review → AI)"""
        return obj.get_final_target_text()

    def _slot_has_ai_data(self, obj, error_num):
        """True if slot N has AI-flagged error data (category populated).

        Drives whether the slot is **shown** in R2's per-error pane. Per the
        product rule "show whole segment's errors when R2 reviews it", every
        slot the AI populated is rendered — settled slots (R1-locked or
        translator-resolved) come back as read-only context with
        ``error_N_is_actionable == False``.
        """
        getter = getattr(obj, f'get_final_error_{error_num}_category', None)
        if not callable(getter):
            return False
        return bool(getter())

    def _translator_disputed(self, obj, error_num):
        """Return True iff Reviewer2 can take a meaningful action on this slot.

        Naming kept for backward compat — semantically this is "actionable".
        Drives ``error_N_is_actionable`` in the response. Visibility (whether
        the slot is rendered at all) is governed by ``_slot_has_ai_data``;
        non-actionable slots are still shown but disabled.

        Cascade (highest priority first):

        1. R1 rejected the slot (``first_review.action_N == 'reject'``) →
           ``False``. R1-locked slot; the lock is final, R2 can't override.
        2. Translator's ``action_N == 'reject'`` → ``True``. Fresh per-error
           reject on a non-R1-locked slot — R2 must decide.
        3. Translator's ``action_N == 'accept'`` → ``False``. Translator
           removed the error; R2 sees it as resolved context.
        4. ``action_N == 'pending'`` (or unset) → fall back to the
           translator's segment-level ``action == 'reject'``. Preserves
           actionability for legacy rows where per-error data was never
           recorded.
        """
        if not obj.translation:
            return False
        first_review = getattr(obj.translation, 'first_review', None)
        if first_review and getattr(first_review, f'action_{error_num}', None) == 'reject':
            return False
        per_error = getattr(obj.translation, f'action_{error_num}', None)
        if per_error == 'reject':
            return True
        if per_error == 'accept':
            return False
        return getattr(obj.translation, 'action', None) == 'reject'

    def _translator_error_is_error(self, obj, error_num):
        """Per-error is_error stance shown at Reviewer2.

        With the "show whole segment's errors at R2" rule, even non-actionable
        slots are rendered — so this returns the actual workflow stance instead
        of ``None`` for hidden slots.

        Cascade (highest priority first):

        1. R1 rejected the slot (``first_review.action_N == 'reject'``) →
           ``True``. R1-locked: R1 said yes-error and locked it as final.
           Translator inherits the lock; R2 sees it as a confirmed error
           (read-only context — ``error_N_is_actionable == False``).
        2. Translator added a per-error comment → ``False``. The translator
           justified their stance, so R2 treats the slot as resolved.
        3. Translator's own ``action_N == 'reject'`` (with R1 not having
           rejected) → ``None``. Fresh disagreement — R2 must decide
           (``error_N_is_actionable == True``); pending until R2 acts.
        4. Otherwise → translator's per-error action mapped through
           ``error_action_to_is_error`` (``'accept'``/``'edit'`` → ``False``,
           ``'pending'`` → ``None``).
        """
        if not obj.translation:
            return None
        first_review = getattr(obj.translation, 'first_review', None)
        if first_review and getattr(first_review, f'action_{error_num}', None) == 'reject':
            return True
        if getattr(obj.translation, f'comment_{error_num}', None):
            return False
        translator_action = getattr(obj.translation, f'action_{error_num}', None)
        if translator_action == 'reject':
            return None
        return error_action_to_is_error(translator_action)

    def get_error_1_is_error(self, obj):
        return self._translator_error_is_error(obj, 1)

    def get_error_2_is_error(self, obj):
        return self._translator_error_is_error(obj, 2)

    def get_error_3_is_error(self, obj):
        return self._translator_error_is_error(obj, 3)

    def get_error_1_is_actionable(self, obj):
        """True iff R2 can take action on slot 1 (else read-only context)."""
        return self._slot_has_ai_data(obj, 1) and self._translator_disputed(obj, 1)

    def get_error_2_is_actionable(self, obj):
        """True iff R2 can take action on slot 2 (else read-only context)."""
        return self._slot_has_ai_data(obj, 2) and self._translator_disputed(obj, 2)

    def get_error_3_is_actionable(self, obj):
        """True iff R2 can take action on slot 3 (else read-only context)."""
        return self._slot_has_ai_data(obj, 3) and self._translator_disputed(obj, 3)

    def get_rationale_1(self, obj):
        """Get rationale for error 1 — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 1):
            return None
        if obj.translation and obj.translation.first_review:
            first_review = obj.translation.first_review
            if hasattr(first_review, 'rationale_1') and first_review.rationale_1:
                return first_review.rationale_1
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale_1
        return None

    def get_rationale_2(self, obj):
        """Get rationale for error 2 — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 2):
            return None
        if obj.translation and obj.translation.first_review:
            first_review = obj.translation.first_review
            if hasattr(first_review, 'rationale_2') and first_review.rationale_2:
                return first_review.rationale_2
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale_2
        return None

    def get_rationale_3(self, obj):
        """Get rationale for error 3 — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 3):
            return None
        if obj.translation and obj.translation.first_review:
            first_review = obj.translation.first_review
            if hasattr(first_review, 'rationale_3') and first_review.rationale_3:
                return first_review.rationale_3
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale_3
        return None

    def get_error_1_category(self, obj):
        """Get error 1 category — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 1):
            return None
        return obj.get_final_error_1_category()

    def get_error_1_severity(self, obj):
        """Get error 1 severity — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 1):
            return None
        return obj.get_final_error_1_severity()

    def get_error_2_category(self, obj):
        """Get error 2 category — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 2):
            return None
        return obj.get_final_error_2_category()

    def get_error_2_severity(self, obj):
        """Get error 2 severity — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 2):
            return None
        return obj.get_final_error_2_severity()

    def get_error_3_category(self, obj):
        """Get error 3 category — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 3):
            return None
        return obj.get_final_error_3_category()

    def get_error_3_severity(self, obj):
        """Get error 3 severity — shown for any populated slot."""
        if not self._slot_has_ai_data(obj, 3):
            return None
        return obj.get_final_error_3_severity()

    # Translator comment getters
    def get_translator_comment_1(self, obj):
        """Get translator's comment for error 1"""
        if obj.translation:
            return obj.translation.comment_1
        return None

    def get_translator_comment_2(self, obj):
        """Get translator's comment for error 2"""
        if obj.translation:
            return obj.translation.comment_2
        return None

    def get_translator_comment_3(self, obj):
        """Get translator's comment for error 3"""
        if obj.translation:
            return obj.translation.comment_3
        return None

    def get_translator_action_1(self, obj):
        """Get translator's action for error 1"""
        if obj.translation:
            return obj.translation.action_1
        return None

    def get_translator_action_2(self, obj):
        """Get translator's action for error 2"""
        if obj.translation:
            return obj.translation.action_2
        return None

    def get_translator_action_3(self, obj):
        """Get translator's action for error 3"""
        if obj.translation:
            return obj.translation.action_3
        return None

    def get_remaining_error_count(self, obj):
        """Number of error slots on this segment that R2 *must* decide.

        An error slot counts as "remaining" iff all of these hold:

        1. The translator did not explicitly accept it (visible to R2 — see
           ``_translator_disputed``). Translator-accepted slots are
           hidden from R2 entirely.
        2. The translator did not explicitly reject it. A translator
           ``reject`` is a settled decision — R2 sees the slot in the
           pane (labelled "Removed") for optional override but does
           **not** owe a decision. Only translator-``pending`` slots
           (translator left it open) count as work R2 must complete.
        3. The slot actually carries error data
           (``get_final_error_N_category`` is truthy). Empty slots
           (segments with fewer than 3 real errors) never count.
        4. R2 has not yet locked the segment (segment-level
           ``action == "pending"``). Once R2 sets any non-pending segment
           action, the segment is considered decided per
           ``Reviewer2.save()`` rules.

        Used by :func:`compute_segment_error_counts` to compute the
        ``counts.remaining`` field for the R2 list endpoint.
        """
        seg_action = getattr(obj, "action", None) or "pending"
        if seg_action != "pending":
            return 0
        translation = getattr(obj, "translation", None)
        if translation is None:
            return 0
        count = 0
        for n in (1, 2, 3):
            translator_per_error = getattr(translation, f"action_{n}", None)
            # Hidden — translator explicitly accepted: never actionable.
            if translator_per_error == "accept":
                continue
            # Settled — translator explicitly rejected: visible but R2
            # owes nothing (override is optional).
            if translator_per_error == "reject":
                continue
            # Pending / None — translator left it open. Count only if the
            # slot has actual error data in the cascade.
            category_getter = getattr(obj, f"get_final_error_{n}_category", None)
            category = category_getter() if category_getter else None
            if category:
                count += 1
        return count


class ArbitratorSerializer(serializers.ModelSerializer):
    """Serializer for detailed Arbitrator display"""

    # Arbitrator name
    arbitrator_name = serializers.SerializerMethodField()

    # Final target text (arbitrator's if override+edit, else reviewer2's final)
    final_target_text = serializers.SerializerMethodField()

    # Reviewer2 data (for context)
    reviewer2_source_text = serializers.SerializerMethodField()
    reviewer2_target_text = serializers.SerializerMethodField()
    reviewer2_final_target_text = serializers.SerializerMethodField()
    reviewer2_rationale = serializers.SerializerMethodField()
    reviewer2_action = serializers.SerializerMethodField()
    reviewer2_comment_1 = serializers.SerializerMethodField()
    reviewer2_comment_2 = serializers.SerializerMethodField()
    reviewer2_comment_3 = serializers.SerializerMethodField()

    # Translation data (for context)
    translator_comment = serializers.SerializerMethodField()
    translator_comment_1 = serializers.SerializerMethodField()
    translator_comment_2 = serializers.SerializerMethodField()
    translator_comment_3 = serializers.SerializerMethodField()

    # Final error data (arbitrator's if override, else reviewer2's)
    final_error_1_category = serializers.SerializerMethodField()
    final_error_1_severity = serializers.SerializerMethodField()
    final_error_2_category = serializers.SerializerMethodField()
    final_error_2_severity = serializers.SerializerMethodField()
    final_error_3_category = serializers.SerializerMethodField()
    final_error_3_severity = serializers.SerializerMethodField()

    class Meta:
        model = Arbitrator
        fields = [
            "id",
            "job",
            "segment_order",
            "reviewer2_review",
            "arbitrator",
            "arbitrator_name",
            "action",
            "action_1",
            "comment_1",
            "action_2",
            "comment_2",
            "action_3",
            "comment_3",
            "arbitrator_edited_target",
            "arbitrator_rationale",
            "arbitrator_error_1_category",
            "arbitrator_error_1_severity",
            "arbitrator_error_2_category",
            "arbitrator_error_2_severity",
            "arbitrator_error_3_category",
            "arbitrator_error_3_severity",
            "arbitrated_at",
            "updated_at",
            # Reviewer2 context
            "reviewer2_source_text",
            "reviewer2_target_text",
            "reviewer2_final_target_text",
            "reviewer2_rationale",
            "reviewer2_action",
            "reviewer2_comment_1",
            "reviewer2_comment_2",
            "reviewer2_comment_3",
            # Translation context
            "translator_comment",
            "translator_comment_1",
            "translator_comment_2",
            "translator_comment_3",
            # Final consolidated data
            "final_target_text",
            "final_error_1_category",
            "final_error_1_severity",
            "final_error_2_category",
            "final_error_2_severity",
            "final_error_3_category",
            "final_error_3_severity",
        ]
        read_only_fields = ["id", "arbitrated_at", "updated_at"]

    def get_arbitrator_name(self, obj):
        """Get arbitrator's name"""
        if obj.arbitrator:
            return (
                f"{obj.arbitrator.first_name} {obj.arbitrator.last_name}".strip()
                or obj.arbitrator.username
            )
        return None

    def get_final_target_text(self, obj):
        """Get final target text"""
        return obj.get_final_target_text()

    def get_reviewer2_source_text(self, obj):
        """Get reviewer2's source text"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            return (
                obj.reviewer2_review.translation.first_review.ai_processing_result.original_source
                if obj.reviewer2_review.translation.first_review.ai_processing_result
                else None
            )
        return None

    def get_reviewer2_target_text(self, obj):
        """Get reviewer2's target text"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            return (
                obj.reviewer2_review.translation.first_review.ai_processing_result.original_target
                if obj.reviewer2_review.translation.first_review.ai_processing_result
                else None
            )
        return None

    def get_reviewer2_final_target_text(self, obj):
        """Get reviewer2's final target text"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.get_final_target_text()
        return None

    def get_reviewer2_rationale(self, obj):
        """Get reviewer2's rationale"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_rationale
        return None

    def get_reviewer2_action(self, obj):
        """Get reviewer2's action"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.action
        return None

    def get_reviewer2_comment_1(self, obj):
        """Get reviewer2's comment for error 1"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.comment_1
        return None

    def get_reviewer2_comment_2(self, obj):
        """Get reviewer2's comment for error 2"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.comment_2
        return None

    def get_reviewer2_comment_3(self, obj):
        """Get reviewer2's comment for error 3"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.comment_3
        return None

    def get_translator_comment(self, obj):
        """Get translator's general comment"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.comment
        return None

    def get_translator_comment_1(self, obj):
        """Get translator's comment for error 1"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.comment_1
        return None

    def get_translator_comment_2(self, obj):
        """Get translator's comment for error 2"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.comment_2
        return None

    def get_translator_comment_3(self, obj):
        """Get translator's comment for error 3"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.comment_3
        return None

    def get_final_error_1_category(self, obj):
        """Get final error 1 category"""
        return obj.get_final_error_1_category()

    def get_final_error_1_severity(self, obj):
        """Get final error 1 severity"""
        return obj.get_final_error_1_severity()

    def get_final_error_2_category(self, obj):
        """Get final error 2 category"""
        return obj.get_final_error_2_category()

    def get_final_error_2_severity(self, obj):
        """Get final error 2 severity"""
        return obj.get_final_error_2_severity()

    def get_final_error_3_category(self, obj):
        """Get final error 3 category"""
        return obj.get_final_error_3_category()

    def get_final_error_3_severity(self, obj):
        """Get final error 3 severity"""
        return obj.get_final_error_3_severity()


class ArbitratorCreateBySegmentSerializer(serializers.ModelSerializer):
    """Serializer for creating Arbitrator decisions via segment-specific or main POST API"""

    # Write-only field for finding the reviewer2 review
    segment_id = serializers.IntegerField(
        write_only=True, help_text="ID of the segment being arbitrated"
    )

    # Per-error actions
    action_1 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False, default="pending"
    )
    action_2 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False, default="pending"
    )
    action_3 = serializers.ChoiceField(
        choices=[("pending", "Pending"), ("accept", "Accept"), ("reject", "Reject")],
        required=False, default="pending"
    )
    error_1_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_2_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)
    error_3_is_error = serializers.BooleanField(required=False, allow_null=True, write_only=True)

    # Per-error comments
    comment_1 = serializers.CharField(required=False, allow_blank=True)
    comment_2 = serializers.CharField(required=False, allow_blank=True)
    comment_3 = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Arbitrator
        fields = [
            "segment_id",
            "action_1",
            "error_1_is_error",
            "comment_1",
            "action_2",
            "error_2_is_error",
            "comment_2",
            "action_3",
            "error_3_is_error",
            "comment_3",
            "arbitrator_edited_target",
            "arbitrator_rationale",
            "arbitrator_error_1_category",
            "arbitrator_error_1_severity",
            "arbitrator_error_2_category",
            "arbitrator_error_2_severity",
            "arbitrator_error_3_category",
            "arbitrator_error_3_severity",
        ]

    def validate(self, data):
        """Validate the data"""
        action = data.get("action")

        # Validate action-specific requirements
        if action == "edit" and not data.get("arbitrator_edited_target"):
            raise serializers.ValidationError(
                "arbitrator_edited_target is required when action is 'edit'"
            )

        return apply_is_error_action_fields(data)

    def create(self, validated_data):
        """Create or update Arbitrator decision"""
       
        # Extract segment_id and remove it from validated_data
        segment_id = validated_data.pop("segment_id")

        # Get job from context
        job = self.context["job"]

        # Find the reviewer2 review for this segment
        try:
            reviewer2_review = Reviewer2.objects.get(
                job=job, segment_order=segment_id, is_deleted=False
            )
        except Reviewer2.DoesNotExist:
            raise serializers.ValidationError(
                f"No reviewer2 review found for segment {segment_id}"
            )

        # Check if segment is eligible for arbitrator. Eligible iff:
        #   * R2 action == 'edit' — R2 modified the error, or
        #   * R2 action == 'reject' AND at least one per-error reject is
        #     on a slot R1 had not already locked (a fresh R2 disagreement).
        # Pure-inherited R2-rejects (every reject just propagates an R1
        # lock) and R2-accepts terminate at R2.
        from apps.lqa.views import _reviewer2_eligible_for_arbitrator
        if not _reviewer2_eligible_for_arbitrator(reviewer2_review):
            raise serializers.ValidationError(
                f"Segment {segment_id} is not eligible for arbitrator. Reviewer2 action: {reviewer2_review.action}"
            )

        # Auto-assign arbitrator from request context
        if (
            hasattr(self.context.get("request"), "user")
            and self.context["request"].user.is_authenticated
        ):
            validated_data["arbitrator"] = self.context["request"].user

        # Handle reject action - auto-populate arbitrator_edited_target with original target text
        action = validated_data.get("action")
        if action == "reject" and not validated_data.get("arbitrator_edited_target"):
            # Get original target text from the AI processing result
            if (
                reviewer2_review.translation
                and reviewer2_review.translation.first_review
                and reviewer2_review.translation.first_review.ai_processing_result
            ):
                original_target = (
                    reviewer2_review.translation.first_review.ai_processing_result.original_target
                )
                validated_data["arbitrator_edited_target"] = original_target

        # Check if existing arbitrator record exists for score recalculation
        existing_arbitrator = Arbitrator.objects.filter(
            job=job, segment_order=segment_id, reviewer2_review=reviewer2_review, is_deleted=False
        ).first()
       
        old_action = existing_arbitrator.action if existing_arbitrator else None

        # Set required fields
        validated_data.update(
            {
                "job": job,
                "segment_order": segment_id,
                "reviewer2_review": reviewer2_review,
                "is_deleted": False,
            }
        )

        # Clean up any soft-deleted records to prevent update_or_create
        # from matching them (is_deleted=True records won't be counted by completion logic)
        Arbitrator.objects.filter(
            job=job, segment_order=segment_id, reviewer2_review=reviewer2_review, is_deleted=True
        ).delete()

        # Update or create (only matches non-deleted records)
        arbitrator_decision, created = Arbitrator.objects.update_or_create(
            job=job,
            segment_order=segment_id,
            reviewer2_review=reviewer2_review,
            is_deleted=False,
            defaults=validated_data,
        )
       
        # If action changed on an existing record, trigger score recalculation
        new_action = validated_data.get("action")
        if not created and old_action and old_action != new_action:
            ScoreRecalculationService.recalculate_from_arbitrator(
                job, old_action=old_action, new_action=new_action
            )

        return arbitrator_decision


class ArbitratorListSerializer(serializers.ModelSerializer):
    """Serializer for listing Arbitrator decisions - Simplified format"""

    # Arbitrator name
    arbitrator_name = serializers.SerializerMethodField()
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    # Source and target text from first review
    source_text = serializers.SerializerMethodField()
    target_text = serializers.SerializerMethodField()

    # Final consolidated data
    edited_target = serializers.SerializerMethodField()

    # Per-error rationales
    rationale_1 = serializers.SerializerMethodField()
    rationale_2 = serializers.SerializerMethodField()
    rationale_3 = serializers.SerializerMethodField()

    # Simplified error fields
    error_1_category = serializers.SerializerMethodField()
    error_1_severity = serializers.SerializerMethodField()
    error_2_category = serializers.SerializerMethodField()
    error_2_severity = serializers.SerializerMethodField()
    error_3_category = serializers.SerializerMethodField()
    error_3_severity = serializers.SerializerMethodField()
    has_error = serializers.SerializerMethodField()

    # Translator's comments (from Translation stage)
    translator_comment_1 = serializers.SerializerMethodField()
    translator_comment_2 = serializers.SerializerMethodField()
    translator_comment_3 = serializers.SerializerMethodField()
    translator_action_1 = serializers.SerializerMethodField()
    translator_action_2 = serializers.SerializerMethodField()
    translator_action_3 = serializers.SerializerMethodField()

    # Reviewer2's comments (from Reviewer2 stage)
    reviewer2_comment_1 = serializers.SerializerMethodField()
    reviewer2_comment_2 = serializers.SerializerMethodField()
    reviewer2_comment_3 = serializers.SerializerMethodField()
    reviewer2_action_1 = serializers.SerializerMethodField()
    reviewer2_action_2 = serializers.SerializerMethodField()
    reviewer2_action_3 = serializers.SerializerMethodField()
    error_1_is_error = serializers.SerializerMethodField()
    error_2_is_error = serializers.SerializerMethodField()
    error_3_is_error = serializers.SerializerMethodField()

    # Per-slot actionability flag for the FE: True means Arbitrator must (or
    # may) decide this slot, False means render as read-only context (R1-locked
    # or already settled by R2).
    error_1_is_actionable = serializers.SerializerMethodField()
    error_2_is_actionable = serializers.SerializerMethodField()
    error_3_is_actionable = serializers.SerializerMethodField()

    class Meta:
        model = Arbitrator
        fields = [
            "id",
            "job",
            "segment_order",
            "arbitrator",
            "arbitrator_name",
            "action",
            "action_1",
            "comment_1",
            "action_2",
            "comment_2",
            "action_3",
            "comment_3",
            "action_display",
            "segment_status",
            "source_text",
            "target_text",
            "edited_target",
            "rationale_1",
            "rationale_2",
            "rationale_3",
            "has_error",
            "error_1_category",
            "error_1_severity",
            "error_1_is_error",
            "error_1_is_actionable",
            "error_2_category",
            "error_2_severity",
            "error_2_is_error",
            "error_2_is_actionable",
            "error_3_category",
            "error_3_severity",
            "error_3_is_error",
            "error_3_is_actionable",
            # Translator's comments and actions
            "translator_action_1",
            "translator_comment_1",
            "translator_action_2",
            "translator_comment_2",
            "translator_action_3",
            "translator_comment_3",
            # Reviewer2's comments and actions
            "reviewer2_action_1",
            "reviewer2_comment_1",
            "reviewer2_action_2",
            "reviewer2_comment_2",
            "reviewer2_action_3",
            "reviewer2_comment_3",
            "arbitrated_at",
            "updated_at",
        ]

    def get_has_error(self, obj):
        """Return ``{"value": bool, "source": "ai" | "manual" | None}``.

        Cascade: Arbitrator → Reviewer2 → FirstReview → AIProcessingResult.
        The first stored ``error_source = "manual"`` we hit wins; otherwise
        we fall through to ``ai`` (or no error) at the AI row.
        """
        if obj.error_source == "manual":
            return {"value": True, "source": "manual"}
        r2 = getattr(obj, "reviewer2_review", None)
        if r2 is not None and r2.error_source == "manual":
            return {"value": True, "source": "manual"}
        translation = getattr(r2, "translation", None) if r2 else None
        fr = getattr(translation, "first_review", None) if translation else None
        if fr is not None:
            if fr.error_source == "manual":
                return {"value": True, "source": "manual"}
            ai = getattr(fr, "ai_processing_result", None)
            if _ai_has_active_error(ai):
                return {"value": True, "source": "ai"}
        return {"value": False, "source": None}

    def get_arbitrator_name(self, obj):
        """Get arbitrator's name"""
        if obj.arbitrator:
            return (
                f"{obj.arbitrator.first_name} {obj.arbitrator.last_name}".strip()
                or obj.arbitrator.username
            )
        return None

    def get_source_text(self, obj):
        """Get source text from first review"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.original_source
        return None

    def get_target_text(self, obj):
        """Get target text from first review"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.original_target
        return None

    def get_edited_target(self, obj):
        """Get edited target (latest: Arbitrator → Reviewer2 → First Review → AI)"""
        return obj.get_final_target_text()

    def _has_final_error_slot(self, obj, error_num):
        category_getter = getattr(obj, f"get_final_error_{error_num}_category", None)
        severity_getter = getattr(obj, f"get_final_error_{error_num}_severity", None)
        category = category_getter() if category_getter else None
        severity = severity_getter() if severity_getter else None
        return bool(category or severity)

    def _arbitrator_should_see(self, obj, error_num):
        """Return True iff Arbitrator can take a meaningful action on this slot.

        Drives ``error_N_is_actionable`` in the response. Visibility (whether
        the slot is rendered at all) is governed by ``_has_final_error_slot``;
        non-actionable slots are still shown but disabled.

        Cascade (highest priority first):

        1. R1 rejected the slot (``first_review.action_N == 'reject'``) →
           ``False``. R1's lock is final all the way through; R2 inherits it
           (R2 may also show ``action_N == 'reject'`` mechanically) and the
           Arbitrator likewise can't override it.
        2. R2 ``edit`` or fresh ``reject`` (i.e. ``reject`` on a non-R1-locked
           slot) → ``True``. There is a real disagreement to resolve.
        3. R2 ``accept`` → ``False``. R2 settled the slot; Arbitrator sees
           it as read-only context.
        4. Fall-back: legacy rows that reach the arbitrator with R2 per-error
           ``pending`` but R2's segment-level action escalating — ``True``
           when the slot still has inherited error data.
        """
        r2 = obj.reviewer2_review
        if not r2:
            return False
        translation = getattr(r2, 'translation', None)
        first_review = getattr(translation, 'first_review', None) if translation else None
        if first_review and getattr(first_review, f'action_{error_num}', None) == 'reject':
            return False
        r2_action = getattr(r2, f'action_{error_num}', None)
        if r2_action in ('reject', 'edit'):
            return True
        if r2_action == 'accept':
            return False

        # Legacy records can reach arbitrator through segment-level Reviewer2
        # action while per-error actions remain pending. Keep those rows visible
        # for slots that still have inherited error data.
        return r2.action in ('reject', 'edit') and self._has_final_error_slot(
            obj, error_num
        )

    def _reviewer2_error_is_error(self, obj, error_num):
        """Per-error is_error stance shown at the arbitrator stage.

        Cascade (highest priority first):

        1. R1 rejected the slot (``first_review.action_N == 'reject'``) →
           ``True``. R1's discard locks the slot all the way through to the
           arbitrator; nobody downstream gets to override it.
        2. R2 added a per-error comment → ``False``. R2 justified their
           stance, so the arbitrator treats the slot as resolved.
        3. R2's own ``action_N == 'reject'`` (with R1 not having rejected)
           → ``None``. This is R2 disputing the translator's call — the
           arbitrator should see it as pending (actionable), NOT locked the
           way an R1-discard would be.
        4. Otherwise → R2's per-error action mapped through
           ``error_action_to_is_error`` (``'accept'``/``'edit'`` → ``False``,
           ``'pending'`` → fall back to R2's segment-level action only when
           the slot still has inherited error data, for legacy rows).
        """
        if not obj.reviewer2_review:
            return None
        r2 = obj.reviewer2_review
        translation = getattr(r2, 'translation', None)
        first_review = getattr(translation, 'first_review', None) if translation else None
        if first_review and getattr(first_review, f'action_{error_num}', None) == 'reject':
            return True
        if getattr(r2, f'comment_{error_num}', None):
            return False
        r2_action = getattr(r2, f'action_{error_num}', None)
        if r2_action == 'reject':
            return None
        per_error_result = error_action_to_is_error(r2_action)
        if per_error_result is not None:
            return per_error_result
        if not self._has_final_error_slot(obj, error_num):
            return None
        return error_action_to_is_error(r2.action)

    def get_error_1_is_error(self, obj):
        return self._reviewer2_error_is_error(obj, 1)

    def get_error_2_is_error(self, obj):
        return self._reviewer2_error_is_error(obj, 2)

    def get_error_3_is_error(self, obj):
        return self._reviewer2_error_is_error(obj, 3)

    def get_rationale_1(self, obj):
        """Get rationale for error 1 — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 1):
            return None
        if obj.reviewer2_review and obj.reviewer2_review.translation and obj.reviewer2_review.translation.first_review:
            first_review = obj.reviewer2_review.translation.first_review
            if hasattr(first_review, 'rationale_1') and first_review.rationale_1:
                return first_review.rationale_1
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale_1
        return None

    def get_rationale_2(self, obj):
        """Get rationale for error 2 — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 2):
            return None
        if obj.reviewer2_review and obj.reviewer2_review.translation and obj.reviewer2_review.translation.first_review:
            first_review = obj.reviewer2_review.translation.first_review
            if hasattr(first_review, 'rationale_2') and first_review.rationale_2:
                return first_review.rationale_2
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale_2
        return None

    def get_rationale_3(self, obj):
        """Get rationale for error 3 — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 3):
            return None
        if obj.reviewer2_review and obj.reviewer2_review.translation and obj.reviewer2_review.translation.first_review:
            first_review = obj.reviewer2_review.translation.first_review
            if hasattr(first_review, 'rationale_3') and first_review.rationale_3:
                return first_review.rationale_3
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale_3
        return None

    def get_error_1_category(self, obj):
        """Get error 1 category — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 1):
            return None
        return obj.get_final_error_1_category()

    def get_error_1_severity(self, obj):
        """Get error 1 severity — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 1):
            return None
        return obj.get_final_error_1_severity()

    def get_error_2_category(self, obj):
        """Get error 2 category — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 2):
            return None
        return obj.get_final_error_2_category()

    def get_error_2_severity(self, obj):
        """Get error 2 severity — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 2):
            return None
        return obj.get_final_error_2_severity()

    def get_error_3_category(self, obj):
        """Get error 3 category — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 3):
            return None
        return obj.get_final_error_3_category()

    def get_error_3_severity(self, obj):
        """Get error 3 severity — shown for any populated slot."""
        if not self._has_final_error_slot(obj, 3):
            return None
        return obj.get_final_error_3_severity()

    def get_error_1_is_actionable(self, obj):
        """True iff Arbitrator can take action on slot 1 (else read-only context)."""
        return self._has_final_error_slot(obj, 1) and self._arbitrator_should_see(obj, 1)

    def get_error_2_is_actionable(self, obj):
        """True iff Arbitrator can take action on slot 2 (else read-only context)."""
        return self._has_final_error_slot(obj, 2) and self._arbitrator_should_see(obj, 2)

    def get_error_3_is_actionable(self, obj):
        """True iff Arbitrator can take action on slot 3 (else read-only context)."""
        return self._has_final_error_slot(obj, 3) and self._arbitrator_should_see(obj, 3)

    # Translator comment getters
    def get_translator_comment_1(self, obj):
        """Get translator's comment for error 1"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.comment_1
        return None

    def get_translator_comment_2(self, obj):
        """Get translator's comment for error 2"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.comment_2
        return None

    def get_translator_comment_3(self, obj):
        """Get translator's comment for error 3"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.comment_3
        return None

    def get_translator_action_1(self, obj):
        """Get translator's action for error 1"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.action_1
        return None

    def get_translator_action_2(self, obj):
        """Get translator's action for error 2"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.action_2
        return None

    def get_translator_action_3(self, obj):
        """Get translator's action for error 3"""
        if obj.reviewer2_review and obj.reviewer2_review.translation:
            return obj.reviewer2_review.translation.action_3
        return None

    # Reviewer2 comment getters
    def get_reviewer2_comment_1(self, obj):
        """Get reviewer2's comment for error 1"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.comment_1
        return None

    def get_reviewer2_comment_2(self, obj):
        """Get reviewer2's comment for error 2"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.comment_2
        return None

    def get_reviewer2_comment_3(self, obj):
        """Get reviewer2's comment for error 3"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.comment_3
        return None

    def get_reviewer2_action_1(self, obj):
        """Get reviewer2's action for error 1"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.action_1
        return None

    def get_reviewer2_action_2(self, obj):
        """Get reviewer2's action for error 2"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.action_2
        return None

    def get_reviewer2_action_3(self, obj):
        """Get reviewer2's action for error 3"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.action_3
        return None


class ArbitratorSerializer(serializers.ModelSerializer):
    def get_source_text(self, obj):
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.original_source
        return None

    def get_target_text(self, obj):
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.original_target
        return None

    def get_final_target(self, obj):
        """Get final target text - latest non-null from workflow stages (Arbitrator → Reviewer2 → FirstReview → AI)"""
        # Priority: Arbitrator → Reviewer2 → FirstReview → AI
        if obj.arbitrator_edited_target:
            return obj.arbitrator_edited_target

        if obj.reviewer2_review and obj.reviewer2_review.reviewer2_edited_target:
            return obj.reviewer2_review.reviewer2_edited_target

        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.edited_target:
                return first_review.edited_target
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.original_target

        return None

    def get_ai_rationale(self, obj):
        """Get AI's original rationale"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale
        return None

    def get_final_rationale(self, obj):
        """Get final rationale - latest non-null from workflow stages (Arbitrator → Reviewer2 → FirstReview → AI)"""
        # Priority: Arbitrator → Reviewer2 → FirstReview → AI
        if obj.arbitrator_rationale:
            return obj.arbitrator_rationale

        if obj.reviewer2_review and obj.reviewer2_review.reviewer2_rationale:
            return obj.reviewer2_review.reviewer2_rationale

        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.rationale:
                return first_review.rationale
            if first_review.ai_processing_result:
                return first_review.ai_processing_result.rationale

        return None

    def get_first_review_action(self, obj):
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            return obj.reviewer2_review.translation.first_review.action
        return None

    def get_first_review_error_1_category(self, obj):
        """Get first review error 1 category"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.error_1_category:
                return first_review.error_1_category
            elif first_review.ai_processing_result:
                return first_review.ai_processing_result.error_1_category
        return None

    def get_first_review_error_1_severity(self, obj):
        """Get first review error 1 severity"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.error_1_severity:
                return first_review.error_1_severity
            elif first_review.ai_processing_result:
                return first_review.ai_processing_result.error_1_severity
        return None

    def get_first_review_error_2_category(self, obj):
        """Get first review error 2 category"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.error_2_category:
                return first_review.error_2_category
            elif first_review.ai_processing_result:
                return first_review.ai_processing_result.error_2_category
        return None

    def get_first_review_error_2_severity(self, obj):
        """Get first review error 2 severity"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.error_2_severity:
                return first_review.error_2_severity
            elif first_review.ai_processing_result:
                return first_review.ai_processing_result.error_2_severity
        return None

    def get_first_review_error_3_category(self, obj):
        """Get first review error 3 category"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.error_3_category:
                return first_review.error_3_category
            elif first_review.ai_processing_result:
                return first_review.ai_processing_result.error_3_category
        return None

    def get_first_review_error_3_severity(self, obj):
        """Get first review error 3 severity"""
        if (
            obj.reviewer2_review
            and obj.reviewer2_review.translation
            and obj.reviewer2_review.translation.first_review
        ):
            first_review = obj.reviewer2_review.translation.first_review
            if first_review.error_3_severity:
                return first_review.error_3_severity
            elif first_review.ai_processing_result:
                return first_review.ai_processing_result.error_3_severity
        return None

    # Reviewer2 error details methods
    def get_reviewer2_error_1_category(self, obj):
        """Get reviewer2 error 1 category"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_error_1_category
        return None

    def get_reviewer2_error_1_severity(self, obj):
        """Get reviewer2 error 1 severity"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_error_1_severity
        return None

    def get_reviewer2_error_2_category(self, obj):
        """Get reviewer2 error 2 category"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_error_2_category
        return None

    def get_reviewer2_error_2_severity(self, obj):
        """Get reviewer2 error 2 severity"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_error_2_severity
        return None

    def get_reviewer2_error_3_category(self, obj):
        """Get reviewer2 error 3 category"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_error_3_category
        return None

    def get_reviewer2_error_3_severity(self, obj):
        """Get reviewer2 error 3 severity"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_error_3_severity
        return None

    def get_reviewer2_edited_target(self, obj):
        """Get reviewer2's edited target text"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_edited_target
        return None

    def get_reviewer2_rationale(self, obj):
        """Get reviewer2's rationale"""
        if obj.reviewer2_review:
            return obj.reviewer2_review.reviewer2_rationale
        return None


class FailedAIProcessingSerializer(serializers.ModelSerializer):
    """
    Serializer for Failed AI Processing records
    """

    job_id = serializers.IntegerField(source="job.id", read_only=True)
    job_name = serializers.CharField(source="job.name", read_only=True)
    project_name = serializers.SerializerMethodField()
    failure_type_display = serializers.CharField(
        source="get_failure_type_display", read_only=True
    )

    class Meta:
        from apps.lqa.models import FailedAIProcessing

        model = FailedAIProcessing
        fields = [
            "id",
            "job_id",
            "job_name",
            "project_name",
            "failure_type",
            "failure_type_display",
            "error_message",
            "celery_task_id",
            "segments_total",
            "segments_processed",
            "segments_failed",
            "processing_duration",
            "retry_count",
            "is_retried",
            "retry_succeeded",
            "failed_at",
            "retried_at",
            "system_info",
        ]
        read_only_fields = fields

    def get_project_name(self, obj):
        """Get project name from the job"""
        if obj.job and obj.job.project:
            return obj.job.project.project_name
        return None


# ── Cost Estimation Serializers ─────────────────────────────────────


class CostEstimationRequestSerializer(serializers.Serializer):
    """
    Request serializer for POST /api/lqa/cost-estimate/ (word count mode only).
    Files are handled directly from request.FILES in the view.
    """

    word_count = serializers.FloatField(
        required=False,
        min_value=1,
        help_text="Total word count of the file(s). Accepts scientific notation (e.g. 1e+22) since JS cannot represent very large integers precisely.",
    )
    file_upload_id = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text=(
            "ID of an already-uploaded FileUpload (from POST /api/lqa/file-upload/bulk/). "
            "When provided, the server reads the persisted file from disk instead of "
            "re-uploading + re-parsing — typically 10–50× faster for repeat estimates. "
            "Mutually exclusive with `files` and `word_count`."
        ),
    )
    source_column = serializers.CharField(
        required=False,
        default="Source",
        help_text="Source text column name for XLSX/CSV files",
    )
    target_column = serializers.CharField(
        required=False,
        default="Target",
        help_text="Target text column name for XLSX/CSV files",
    )
    source_language = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="ISO language code for source (e.g., 'en', 'zh', 'ar')",
    )
    target_language = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="ISO language code for target (e.g., 'de', 'ja', 'ru')",
    )

    # Segment-selection knobs — mirror the Job model so the estimate reflects
    # only the segments AI processing will actually run on. When all_segment is
    # True (the default) the file is counted in full; otherwise the first
    # non-zero filter wins, in this order: row range > percentage > number_of_words.
    all_segment = serializers.BooleanField(
        required=False,
        default=True,
        help_text="When True the entire file is counted; ignores the other segment knobs.",
    )
    initial_row_number = serializers.IntegerField(
        required=False,
        default=0,
        min_value=0,
        help_text="First row (1-based) to include. Use 0 to disable.",
    )
    final_row_number = serializers.IntegerField(
        required=False,
        default=0,
        min_value=0,
        help_text="Last row (1-based) to include. Use 0 to disable.",
    )
    percentage = serializers.FloatField(
        required=False,
        default=0,
        min_value=0,
        max_value=100,
        help_text="Percentage of segments to include (0-100). Use 0 to disable.",
    )
    number_of_words = serializers.IntegerField(
        required=False,
        default=0,
        min_value=0,
        help_text="Max words to include. Use 0 to disable.",
    )


class FileResultSerializer(serializers.Serializer):
    """Per-file word count result."""
    file_name = serializers.CharField()
    segments = serializers.IntegerField()
    source_words = serializers.IntegerField()
    target_words = serializers.IntegerField()
    total_words = serializers.IntegerField()
    file_size_mb = serializers.FloatField()
    error = serializers.CharField(required=False)


class SummarySerializer(serializers.Serializer):
    """Aggregated summary across all files."""
    total_files = serializers.IntegerField()
    total_segments = serializers.IntegerField()
    total_source_words = serializers.IntegerField()
    total_target_words = serializers.IntegerField()
    total_words = serializers.IntegerField()
    estimated_source_tokens = serializers.IntegerField()
    estimated_target_tokens = serializers.IntegerField()
    source_token_ratio = serializers.FloatField()
    target_token_ratio = serializers.FloatField()


class PipelineEstimateSerializer(serializers.Serializer):
    """Token estimates for the dual-agent pipeline with cache breakdown."""
    total_input_tokens = serializers.IntegerField()
    cache_creation_tokens = serializers.IntegerField()
    cache_read_tokens = serializers.IntegerField()
    non_cached_input_tokens = serializers.IntegerField()
    total_output_tokens = serializers.IntegerField()
    agents_count = serializers.IntegerField()
    system_prompt_tokens_per_agent = serializers.IntegerField()
    avg_output_tokens_per_segment_per_agent = serializers.IntegerField()


class ModelCostSerializer(serializers.Serializer):
    """Cost estimate for a single model with cache-aware pricing."""
    provider = serializers.CharField()
    model = serializers.CharField()
    input_cost_per_million = serializers.FloatField()
    output_cost_per_million = serializers.FloatField()
    cache_read_cost_per_million = serializers.FloatField(allow_null=True)
    context_window = serializers.IntegerField(allow_null=True)
    max_output_tokens = serializers.IntegerField(allow_null=True)
    supports_caching = serializers.BooleanField()
    estimated_input_cost = serializers.FloatField()
    estimated_output_cost = serializers.FloatField()
    estimated_cache_savings = serializers.FloatField()
    estimated_total_cost = serializers.FloatField()
    estimated_total_cost_without_cache = serializers.FloatField()
    is_default = serializers.BooleanField()


class CostEstimationResponseSerializer(serializers.Serializer):
    """Full cost estimation response."""
    summary = SummarySerializer()
    files = FileResultSerializer(many=True)
    pipeline_estimate = PipelineEstimateSerializer()
    cost_by_model = ModelCostSerializer(many=True)
    pricing_last_updated = serializers.CharField(allow_null=True)


# --------------------------------------------------------------------------- #
# v2 bulk file-upload serializers                                              #
# --------------------------------------------------------------------------- #


class BulkFileUploadRequestV2Serializer(serializers.Serializer):
    """Multipart request for POST /api/lqa/file-upload/bulk/."""

    files = serializers.ListField(
        child=serializers.FileField(),
        min_length=1,
        allow_empty=False,
        help_text="One or more translation files to upload.",
    )
    include_hidden_rows = serializers.BooleanField(required=False, default=False)
    include_repetition = serializers.BooleanField(required=False, default=False)

    def validate_files(self, files):
        from pathlib import Path as _Path

        from apps.lqa.processors.v2.file_helpers import (
            MAX_FILE_SIZE,
            SUPPORTED_EXTENSIONS,
        )
        for f in files:
            ext = _Path(f.name).suffix.lower()
            if ext not in SUPPORTED_EXTENSIONS:
                raise serializers.ValidationError(
                    f"{f.name}: unsupported extension {ext!r}. "
                    f"Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
                )
            if f.size > MAX_FILE_SIZE:
                raise serializers.ValidationError(
                    f"{f.name}: exceeds {MAX_FILE_SIZE} bytes"
                )
        return files


class ParseErrorV2Serializer(serializers.Serializer):
    error_code = serializers.CharField()
    message = serializers.CharField(allow_blank=True)
    details = serializers.DictField(required=False)


class FileUploadItemV2Serializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True, required=False)
    uuid = serializers.CharField(allow_null=True, required=False)
    slug = serializers.CharField(allow_null=True, required=False)
    file_name = serializers.CharField()
    parse_status = serializers.CharField()
    format = serializers.CharField(allow_blank=True, required=False)
    headers = serializers.DictField(required=False)
    file_size = serializers.CharField(required=False, allow_blank=True)
    total_words = serializers.IntegerField(required=False, default=0)
    error = ParseErrorV2Serializer(required=False, allow_null=True)


class BulkFileUploadResponseV2Serializer(serializers.Serializer):
    group_id = serializers.CharField()
    total_files = serializers.IntegerField()
    parse_status = serializers.CharField()
    files = FileUploadItemV2Serializer(many=True)


# ─────────────────────────────────────────────────────────────────────────────
#  Counts helper — shared between the four review-stage list endpoints and
#  the segments-index endpoint. Same response shape on both sides so the
#  frontend can use a single filter-chip widget regardless of which API it
#  hit.
# ─────────────────────────────────────────────────────────────────────────────


def compute_segment_error_counts(serializer_instance, segments):
    """Aggregate ``has_error`` counts using the list serializer's own
    ``get_has_error(obj)`` cascade.

    Returns the dict shape the segments-index already uses::

        {
          "all":       <total segments>,
          "error":     <segments where has_error.value is True>,
          "no_error":  <segments where has_error.value is False>,
          "by_source": {"ai": <int>, "manual": <int>},
          "remaining": <count of work still owed by the current stage>
        }

    ``remaining`` semantics by stage:

    * If the bound serializer exposes ``get_remaining_error_count(obj)``
      (currently ``Reviewer2ListSerializer``), ``remaining`` is the **sum
      of actionable error slots** across segments — e.g., a segment with
      one translator-accepted slot and one translator-rejected slot
      contributes 1, not 1 segment. This reflects the per-error trim
      introduced for the R2 queue.
    * Otherwise it falls back to the legacy **count of error-bearing
      segments** where the reviewer hasn't acted yet
      (``seg.action == "pending"``). This preserves behaviour for
      FirstReview, Translation, Arbitrator, and any synthesized rows.

    Pass the bound list serializer instance so each row's source is computed
    via the same cascade rules the per-row response uses — no risk of the
    aggregate disagreeing with the rows.
    """
    counts = {
        "all": 0,
        "error": 0,
        "no_error": 0,
        "by_source": {"ai": 0, "manual": 0},
        "remaining": 0,
    }
    per_error_remaining = getattr(
        serializer_instance, "get_remaining_error_count", None
    )
    for seg in segments:
        he = serializer_instance.get_has_error(seg) or {}
        counts["all"] += 1
        is_error = bool(he.get("value"))
        if is_error:
            counts["error"] += 1
            src = he.get("source")
            if src in counts["by_source"]:
                counts["by_source"][src] += 1
            if per_error_remaining is not None:
                counts["remaining"] += per_error_remaining(seg) or 0
            else:
                # Legacy segment-level count: error segments still awaiting
                # any reviewer action. Synthesized rows default action to
                # "pending" — the correct "still needs review" state.
                if getattr(seg, "action", "pending") == "pending":
                    counts["remaining"] += 1
        else:
            counts["no_error"] += 1
    return counts


# ─────────────────────────────────────────────────────────────────────────────
#  Segments index — slim sidebar feed for the four review-stage screens
# ─────────────────────────────────────────────────────────────────────────────


class SegmentsIndexSerializer(serializers.Serializer):
    """One endpoint, four review stages.

    Frontend hits ``GET /api/lqa/segments-index/<job_id>/?role=...&filter=...&search=...``;
    the view parses params and calls :meth:`build`. All role-specific
    cascade and eligibility logic lives here so the view stays thin.

    Response shape::

        {
          "pagination": {
            "page": 1,
            "page_size": 20,
            "total": 79,
            "total_pages": 4,
            "has_next": true,
            "has_previous": false,
            "next": "http://.../api/lqa/segments-index/741/?role=reviewer&page=2",
            "previous": null,
            "next_page": 2,
            "previous_page": null
          },
          "job_id": 741,
          "role": "reviewer",
          "filter_applied": "all",
          "counts": {
            "all": 79,
            "error": 14,
            "no_error": 65,
            "by_source": {"ai": 12, "manual": 2},
            "remaining": 8
          },
          "segments": [
            {"segment_order": 1, "error_source": null,     "error_count": 0},
            {"segment_order": 3, "error_source": "ai",     "error_count": 1},
            {"segment_order": 7, "error_source": "manual", "error_count": 2},
            ...
          ]
        }
    """

    VALID_ROLES = ("reviewer", "translator", "reviewer2", "arbitrator")
    VALID_FILTERS = ("all", "error", "no_error", "remaining")

    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100

    # ── Public entrypoint ───────────────────────────────────────────────

    @classmethod
    def build(cls, *, job, role, filter, search, page=1, page_size=None, request=None):
        """Build the full response dict.

        Raises ``serializers.ValidationError`` on bad ``role`` / ``filter``
        — the view turns that into a 400.

        ``counts`` is always computed over the **full filtered set** (post
        search + role + chip filter, pre-pagination) so the chip totals
        stay stable as the user pages through results.

        Pass ``request`` so ``pagination.next`` / ``pagination.previous``
        can be rendered as absolute URLs (matching the existing list
        endpoints' shape).
        """
        cls._validate(role, filter)

        # Search by ``segment_order`` is pushed to the database (one
        # ``CAST(segment_order AS TEXT) LIKE %s`` predicate) so that only
        # matching rows are materialized in Python. Scales to large jobs
        # without loading the full segment set into memory.
        items = cls._collect(job, role, search)
        counts = cls._compute_counts(items)
        items = cls._apply_filter(items, filter)

        # Pagination — done in Python on the materialized list. ``items``
        # is already small (one row per visible segment), so slicing here
        # is O(N) once and avoids a second DB pass.
        page_obj, pagination = cls._paginate(items, page, page_size, request)

        # Order matters: ``pagination`` is intentionally placed first so
        # frontend code can extract the page metadata before walking
        # ``segments``.
        return {
            "pagination": pagination,
            "job_id": job.id,
            "role": role,
            "filter_applied": filter,
            "counts": counts,
            "segments": cls._strip_internal(page_obj),
        }

    @classmethod
    def _paginate(cls, items, page, page_size, request=None):
        """Slice ``items`` into a single page and return (page_items, meta).

        Out-of-range / malformed page numbers fall back to the last page
        (matches the CompletedJobDetailAPIView behaviour). Empty result
        sets return page 1 with zero items rather than 404-ing.

        ``next`` / ``previous`` are absolute URLs when ``request`` is
        supplied (the view always passes it); otherwise they fall back to
        ``None`` and only the page-number fields are usable.
        """
        from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
        from rest_framework.utils.urls import replace_query_param

        try:
            page = int(page)
        except (TypeError, ValueError):
            page = 1
        if page < 1:
            page = 1

        try:
            page_size = int(page_size) if page_size is not None else cls.DEFAULT_PAGE_SIZE
        except (TypeError, ValueError):
            page_size = cls.DEFAULT_PAGE_SIZE
        if page_size < 1:
            page_size = cls.DEFAULT_PAGE_SIZE
        if page_size > cls.MAX_PAGE_SIZE:
            page_size = cls.MAX_PAGE_SIZE

        paginator = Paginator(items, page_size)
        try:
            page_obj = paginator.page(page)
        except (EmptyPage, PageNotAnInteger):
            # Empty queryset → return an empty page-1 placeholder so the
            # frontend gets consistent metadata regardless.
            page_obj = paginator.page(paginator.num_pages or 1)

        # Build absolute URLs for next/previous if we have a request to
        # base them on. Otherwise the URL fields are null and the frontend
        # can fall back to ``next_page`` / ``previous_page``.
        base_url = request.build_absolute_uri() if request is not None else None
        next_url = (
            replace_query_param(base_url, "page", page_obj.next_page_number())
            if page_obj.has_next() and base_url
            else None
        )
        previous_url = (
            replace_query_param(base_url, "page", page_obj.previous_page_number())
            if page_obj.has_previous() and base_url
            else None
        )

        meta = {
            "page": page_obj.number,
            "page_size": page_size,
            "total": paginator.count,
            "total_pages": paginator.num_pages,
            "has_next": page_obj.has_next(),
            "has_previous": page_obj.has_previous(),
            "next": next_url,
            "previous": previous_url,
            "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
            "previous_page": page_obj.previous_page_number() if page_obj.has_previous() else None,
        }
        return list(page_obj.object_list), meta

    # ── Validation ─────────────────────────────────────────────────────

    @classmethod
    def _validate(cls, role, filter):
        if role not in cls.VALID_ROLES:
            raise serializers.ValidationError(
                {"role": f"must be one of {'/'.join(cls.VALID_ROLES)}"}
            )
        if filter not in cls.VALID_FILTERS:
            raise serializers.ValidationError(
                {"filter": f"must be one of {'/'.join(cls.VALID_FILTERS)}"}
            )

    # ── Per-row builder helpers ────────────────────────────────────────

    @staticmethod
    def _count_categories(*cats):
        return sum(1 for c in cats if c)

    @staticmethod
    def _ai_slot_has_active_error(ai, n: int) -> bool:
        """True if AI slot N is populated AND not TM-suppressed.

        Use this anywhere we'd otherwise read `ai.error_N_category` directly
        — the bug pattern was counting raw AI categories without checking
        the suppression flag, which made the sidebar tally / sidebar count
        / `counts.error` chip / segment-list endpoint disagree with the
        rest of the pipeline (R1 list, scorecard, workflow card).

        See [backend/CLAUDE.md] "Recently fixed" for the wider history of
        this leak — `FirstReview.get_final_error_N_*` was fixed first,
        which covered the downstream stages via delegation; this helper
        closes the same gap on the segments-index sidebar.
        """
        cat = getattr(ai, f"error_{n}_category", "") or ""
        if not cat:
            return False
        if getattr(ai, f"error_{n}_is_tm_suppressed", False):
            return False
        return True

    @classmethod
    def _count_active_ai_categories(cls, ai) -> int:
        """Number of AI error slots that are populated AND not TM-suppressed."""
        return sum(1 for n in (1, 2, 3) if cls._ai_slot_has_active_error(ai, n))

    @classmethod
    def _ai_has_active_error(cls, ai) -> bool:
        """``ai.has_error``-style check, but suppression-aware.

        The model's ``has_error`` field is a stored boolean column (with a
        DB index) computed at save-time without any awareness of
        TM-suppression — touching it would require a migration AND a
        recompute pass on every existing AIProcessingResult. We instead
        re-derive the "any active error?" question at read time here.
        """
        if ai is None:
            return False
        return any(cls._ai_slot_has_active_error(ai, n) for n in (1, 2, 3))

    @staticmethod
    def _slot_visible_to_r2(translator_action_n, translator_seg_action, fr_action_n=None):
        """Whether an error slot N should be counted in R2's sidebar tally.

        Mirrors :meth:`Reviewer2ListSerializer._translator_disputed` so the
        ``Error (N)`` chip the FE shows on each segment matches what R2
        actually sees in the review pane:

        * R1-locked slots (``fr_action_n == 'reject'``) → hidden. R2 can't
          act on them; surfacing them would inflate the sidebar count.
        * translator-accepted slots → hidden (R2 never re-decides).
        * translator-rejected slots → visible.
        * pending/None → fall back to segment-level translator reject.
        """
        if fr_action_n == "reject":
            return False
        if translator_action_n == "reject":
            return True
        if translator_action_n == "accept":
            return False
        return translator_seg_action == "reject"

    @staticmethod
    def _slot_actionable_for_r2(translator_action_n):
        """Whether slot N requires an R2 decision.

        Mirrors :meth:`Reviewer2ListSerializer.get_remaining_error_count`:
        only slots the translator left ``pending`` (or never set) require
        R2 to act. Translator-decided slots — whether ``accept`` or
        ``reject`` — are settled; R2 may override but doesn't owe work.
        """
        return translator_action_n not in ("accept", "reject")

    @staticmethod
    def _apply_segment_order_search(qs, search):
        """Push a substring search on ``segment_order`` to SQL.

        Works on any queryset that exposes the integer ``segment_order``
        column (AIProcessingResult, FirstReview, Translation, Reviewer2).
        Casts the integer to text once per row at the DB layer so that
        ``?search=10`` matches segments 10, 100, 101 …, etc.

        The query is already scoped by ``job_id`` (the
        ``(job, segment_order)`` composite index narrows it to one job's
        rows before the cast/LIKE runs), so the scan is bounded and
        finishes in milliseconds even for jobs with hundreds of thousands
        of segments. If a job ever crosses 1M segments and this becomes
        a hot path, add a functional index on ``CAST(segment_order AS
        TEXT)`` — no application change needed.
        """
        s = (search or "").strip()
        if not s:
            return qs
        return qs.annotate(
            _seg_order_str=Cast("segment_order", CharField())
        ).filter(_seg_order_str__icontains=s)

    @staticmethod
    def _build_item(*, segment_order, ai_id, error_source, error_count, source_text, target_text, action="pending", actionable_count=None):
        # ``ai_id`` / ``source_text`` / ``target_text`` are intentionally
        # ignored in the response. The frontend navigates by
        # ``segment_order`` (consistent with the rest of the LQA API), and
        # search is now done at the SQL layer in
        # :meth:`_apply_segment_order_search` so we no longer carry text
        # in the per-item dict.
        #
        # ``_action`` and ``_actionable_count`` are internal — they drive
        # ``counts.remaining`` and are stripped via :meth:`_strip_internal`
        # before the response is sent. ``_actionable_count`` defaults to
        # ``error_count`` when the collector doesn't provide its own value
        # (FirstReview / Translator / Arbitrator) so legacy behaviour is
        # preserved for those stages.
        return {
            "segment_order": segment_order,
            "error_source": error_source,
            "error_count": error_count,
            "_action": action or "pending",
            "_actionable_count": (
                actionable_count if actionable_count is not None else error_count
            ),
        }

    # ── Role dispatch ──────────────────────────────────────────────────

    @classmethod
    def _collect(cls, job, role, search=""):
        return {
            "reviewer": cls._collect_for_reviewer,
            "translator": cls._collect_for_translator,
            "reviewer2": cls._collect_for_reviewer2,
            "arbitrator": cls._collect_for_arbitrator,
        }[role](job, search)

    # ── R1 / Reviewer ──────────────────────────────────────────────────

    @classmethod
    def _collect_for_reviewer(cls, job, search=""):
        """Every AIProcessingResult for the job. Manual override (if any)
        and reviewer action come from the sibling FirstReview row.

        ``search`` is applied at the SQL layer (see
        :meth:`_apply_segment_order_search`)."""
        ai_results = cls._apply_segment_order_search(
            AIProcessingResult.objects.filter(job=job, is_deleted=False),
            search,
        ).order_by("segment_order")

        # Fetch every FirstReview for the job (not just manual overrides) —
        # we need ``action`` for the ``remaining`` count regardless of the
        # cascade outcome.
        fr_map = {
            fr.ai_processing_result_id: fr
            for fr in FirstReview.objects.filter(
                job=job, is_deleted=False
            ).only(
                "ai_processing_result_id",
                "error_source",
                "error_1_category",
                "error_2_category",
                "error_3_category",
                "action",
            )
        }

        items = []
        for ai in ai_results:
            fr = fr_map.get(ai.id)
            action = fr.action if fr else "pending"
            if fr is not None and fr.error_source == "manual":
                items.append(cls._build_item(
                    segment_order=ai.segment_order,
                    ai_id=ai.id,
                    error_source="manual",
                    error_count=cls._count_categories(
                        fr.error_1_category, fr.error_2_category, fr.error_3_category
                    ),
                    source_text=ai.original_source,
                    target_text=ai.original_target,
                    action=action,
                ))
            elif cls._ai_has_active_error(ai):
                # Skip TM-suppressed slots — see _ai_slot_has_active_error.
                items.append(cls._build_item(
                    segment_order=ai.segment_order,
                    ai_id=ai.id,
                    error_source="ai",
                    error_count=cls._count_active_ai_categories(ai),
                    source_text=ai.original_source,
                    target_text=ai.original_target,
                    action=action,
                ))
            else:
                # Either AI flagged nothing, or every slot it flagged is
                # TM-suppressed — both look "clean" to downstream consumers.
                items.append(cls._build_item(
                    segment_order=ai.segment_order,
                    ai_id=ai.id,
                    error_source=None,
                    error_count=0,
                    source_text=ai.original_source,
                    target_text=ai.original_target,
                    action=action,
                ))
        return items

    # ── Translator ─────────────────────────────────────────────────────

    @classmethod
    def _collect_for_translator(cls, job, search=""):
        """Eligibility: any FirstReview where R1 confirmed at least one
        error (segment-level action accept/edit OR per-error action). Cascade
        depth: FirstReview (manual) → AI (ai). Translation has no error
        columns of its own so it doesn't override.

        ``action`` for ``remaining`` comes from the Translation row at this
        stage — looked up by the FirstReview's id. If the translator hasn't
        opened the segment yet there's no Translation row → action defaults
        to "pending".

        ``search`` is applied at the SQL layer (see
        :meth:`_apply_segment_order_search`)."""
        eligible = cls._apply_segment_order_search(
            FirstReview.objects.filter(job=job, is_deleted=False),
            search,
        ).filter(
            Q(action__in=["accept", "edit"])
            | Q(action_1__in=["accept", "edit"])
            | Q(action_2__in=["accept", "edit"])
            | Q(action_3__in=["accept", "edit"])
        ).select_related("ai_processing_result").order_by("segment_order")

        translation_actions = {
            t.first_review_id: t.action
            for t in Translation.objects.filter(
                job=job, is_deleted=False
            ).only("first_review_id", "action")
        }

        items = []
        for fr in eligible:
            ai = fr.ai_processing_result
            if fr.error_source == "manual":
                src = "manual"
                cnt = cls._count_categories(
                    fr.error_1_category, fr.error_2_category, fr.error_3_category
                )
            elif ai is not None and cls._ai_has_active_error(ai):
                # Suppression-aware — see _ai_slot_has_active_error.
                src = "ai"
                cnt = cls._count_active_ai_categories(ai)
            else:
                src, cnt = None, 0
            items.append(cls._build_item(
                segment_order=fr.segment_order,
                ai_id=ai.id if ai else None,
                error_source=src,
                error_count=cnt,
                source_text=ai.original_source if ai else "",
                target_text=ai.original_target if ai else "",
                action=translation_actions.get(fr.id, "pending"),
            ))
        return items

    # ── Reviewer 2 ─────────────────────────────────────────────────────

    @classmethod
    def _collect_for_reviewer2(cls, job, search=""):
        """Eligibility: Translations rejected by translator, excluding
        locked-everywhere segments (those where R2 has nothing actionable
        — same filter as the R2 list endpoint).

        Cascade: Reviewer2 (manual) → FirstReview (manual) → AI (ai).
        ``action`` for ``remaining`` comes from the Reviewer2 row at this
        stage; if R2 hasn't opened the segment yet, action defaults to
        ``"pending"``.
        """
        from apps.lqa.views import _locked_everywhere_segment_orders
        locked_orders = _locked_everywhere_segment_orders(job)
        eligible = cls._apply_segment_order_search(
            Translation.objects.filter(
                job=job, action="reject", is_deleted=False
            ).exclude(segment_order__in=locked_orders),
            search,
        ).select_related(
            "first_review",
            "first_review__ai_processing_result",
        ).order_by("segment_order")

        # Fetch every Reviewer2 row so we can look up both the manual
        # override fields AND the action in one shot.
        r2_map = {
            r2.translation_id: r2
            for r2 in Reviewer2.objects.filter(
                job=job, is_deleted=False
            ).only(
                "translation_id",
                "error_source",
                "reviewer2_error_1_category",
                "reviewer2_error_2_category",
                "reviewer2_error_3_category",
                "action",
            )
        }

        items = []
        for tr in eligible:
            fr = tr.first_review
            ai = fr.ai_processing_result if fr else None
            r2 = r2_map.get(tr.id)
            action = r2.action if r2 else "pending"

            if r2 is not None and r2.error_source == "manual":
                # R2 added their own errors — translator's action_N doesn't
                # apply to slots that didn't exist at translator time, so
                # count all of R2's manual slots, and treat them all as
                # actionable (R2 is the author).
                src = "manual"
                cnt = cls._count_categories(
                    r2.reviewer2_error_1_category,
                    r2.reviewer2_error_2_category,
                    r2.reviewer2_error_3_category,
                )
                actionable = cnt
            elif fr is not None and fr.error_source == "manual":
                # FR added manual errors that the translator then decided
                # on. Mirror the list serializer's trim so the sidebar
                # ``Error (N)`` chip matches what R2 sees in the pane.
                # ``actionable`` further restricts to slots the translator
                # left pending (work R2 must complete).
                src = "manual"
                cnt = sum(
                    1
                    for n in (1, 2, 3)
                    if cls._slot_visible_to_r2(
                        getattr(tr, f"action_{n}", None),
                        tr.action,
                        getattr(fr, f"action_{n}", None) if fr else None,
                    )
                    and getattr(fr, f"error_{n}_category", None)
                )
                actionable = sum(
                    1
                    for n in (1, 2, 3)
                    if cls._slot_actionable_for_r2(getattr(tr, f"action_{n}", None))
                    and getattr(fr, f"error_{n}_category", None)
                )
            elif ai is not None and cls._ai_has_active_error(ai):
                # Original AI errors that the translator decided on. Skip
                # TM-suppressed slots — see _ai_slot_has_active_error.
                src = "ai"
                cnt = sum(
                    1
                    for n in (1, 2, 3)
                    if cls._slot_visible_to_r2(
                        getattr(tr, f"action_{n}", None),
                        tr.action,
                        getattr(fr, f"action_{n}", None) if fr else None,
                    )
                    and cls._ai_slot_has_active_error(ai, n)
                )
                actionable = sum(
                    1
                    for n in (1, 2, 3)
                    if cls._slot_actionable_for_r2(getattr(tr, f"action_{n}", None))
                    and cls._ai_slot_has_active_error(ai, n)
                )
            else:
                src, cnt, actionable = None, 0, 0
            items.append(cls._build_item(
                segment_order=tr.segment_order,
                ai_id=ai.id if ai else None,
                error_source=src,
                error_count=cnt,
                source_text=ai.original_source if ai else "",
                target_text=ai.original_target if ai else "",
                action=action,
                actionable_count=actionable,
            ))
        return items

    # ── Arbitrator ─────────────────────────────────────────────────────

    @classmethod
    def _collect_for_arbitrator(cls, job, search=""):
        """Eligibility: Reviewer2 with action edit/reject. Cascade:
        Arbitrator (manual) → Reviewer2 (manual) → FirstReview (manual)
        → AI (ai).

        ``action`` for ``remaining`` comes from the Arbitrator row at this
        stage; if the arbitrator hasn't opened the segment yet, action
        defaults to ``"pending"``.

        ``search`` is applied at the SQL layer (see
        :meth:`_apply_segment_order_search`)."""
        from apps.lqa.views import _reviewer2_eligible_for_arbitrator
        eligible_qs = cls._apply_segment_order_search(
            Reviewer2.objects.filter(
                job=job, action__in=["edit", "reject"], is_deleted=False
            ),
            search,
        ).select_related(
            "translation",
            "translation__first_review",
            "translation__first_review__ai_processing_result",
        ).order_by("segment_order")
        eligible = [r for r in eligible_qs if _reviewer2_eligible_for_arbitrator(r)]

        arb_map = {
            arb.reviewer2_review_id: arb
            for arb in Arbitrator.objects.filter(
                job=job, is_deleted=False
            ).only(
                "reviewer2_review_id",
                "error_source",
                "arbitrator_error_1_category",
                "arbitrator_error_2_category",
                "arbitrator_error_3_category",
                "action",
            )
        }

        items = []
        for r2 in eligible:
            tr = r2.translation
            fr = tr.first_review if tr else None
            ai = fr.ai_processing_result if fr else None
            arb = arb_map.get(r2.id)
            action = arb.action if arb else "pending"

            if arb is not None and arb.error_source == "manual":
                src = "manual"
                cnt = cls._count_categories(
                    arb.arbitrator_error_1_category,
                    arb.arbitrator_error_2_category,
                    arb.arbitrator_error_3_category,
                )
            elif r2.error_source == "manual":
                src = "manual"
                cnt = cls._count_categories(
                    r2.reviewer2_error_1_category,
                    r2.reviewer2_error_2_category,
                    r2.reviewer2_error_3_category,
                )
            elif fr is not None and fr.error_source == "manual":
                src = "manual"
                cnt = cls._count_categories(
                    fr.error_1_category, fr.error_2_category, fr.error_3_category
                )
            elif ai is not None and cls._ai_has_active_error(ai):
                # Suppression-aware — see _ai_slot_has_active_error.
                src = "ai"
                cnt = cls._count_active_ai_categories(ai)
            else:
                src, cnt = None, 0
            items.append(cls._build_item(
                segment_order=r2.segment_order,
                ai_id=ai.id if ai else None,
                error_source=src,
                error_count=cnt,
                source_text=ai.original_source if ai else "",
                target_text=ai.original_target if ai else "",
                action=action,
            ))
        return items

    # ── Search / filter / counts ───────────────────────────────────────

    @staticmethod
    def _compute_counts(items):
        return {
            "all": len(items),
            "error": sum(1 for it in items if it["error_count"] > 0),
            "no_error": sum(1 for it in items if it["error_count"] == 0),
            "by_source": {
                "ai": sum(1 for it in items if it["error_source"] == "ai"),
                "manual": sum(1 for it in items if it["error_source"] == "manual"),
            },
            # ``remaining`` = segments with at least one *actionable* error
            # slot that this stage's reviewer hasn't acted on. For R2, an
            # error slot is actionable only when the translator left it
            # ``pending`` — translator-accept and translator-reject are
            # both settled decisions and R2's input is optional. For
            # other stages ``_actionable_count`` defaults to
            # ``error_count`` so the legacy semantic ("any visible error
            # + reviewer pending") is preserved.
            "remaining": sum(
                1
                for it in items
                if it.get("_actionable_count", it["error_count"]) > 0
                and it.get("_action", "pending") == "pending"
            ),
        }

    @staticmethod
    def _apply_filter(items, filter_value):
        if filter_value == "error":
            return [it for it in items if it["error_count"] > 0]
        if filter_value == "no_error":
            return [it for it in items if it["error_count"] == 0]
        if filter_value == "remaining":
            # "Not sorted yet" — segment has at least one actionable error
            # slot AND the reviewer at THIS stage hasn't acted on it.
            return [
                it for it in items
                if it.get("_actionable_count", it["error_count"]) > 0
                and it.get("_action", "pending") == "pending"
            ]
        return items

    @staticmethod
    def _strip_internal(items):
        return [
            {k: v for k, v in it.items() if not k.startswith("_")}
            for it in items
        ]


class FileMergerRequestSerializer(serializers.Serializer):
    """Request body for POST /api/lqa/file-upload/merge/."""

    file_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        min_length=2,
        max_length=100,
        allow_empty=False,
    )
    output_name = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=False,
    )

    def validate_file_ids(self, value):
        if len(set(value)) != len(value):
            raise serializers.ValidationError("Duplicate file_ids not allowed")
        return value
