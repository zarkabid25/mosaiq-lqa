from rest_framework import serializers
from apps.quality.models import QualityFramework, QualityResult
from apps.quality.constants import SCORING_MODELS

_SCORING_MODEL_LABELS = {m["key"]: m["label"] for m in SCORING_MODELS}


class QualityFrameworkSerializer(serializers.ModelSerializer):
    client_id = serializers.IntegerField(source="client.id", read_only=True)
    scoring_model = serializers.SerializerMethodField()

    class Meta:
        model = QualityFramework
        fields = [
            "id",
            "uuid",
            "client_id",
            "name",
            "description",
            "is_active",
            "severity_weights",
            "repeated_error_severity_policy",
            "scoring_model",
            "normalization_type",
            "normalization_factor",
            "pass_threshold",
            "max_ept",
            "is_default",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "uuid", "client_id", "created_at", "updated_at"]

    def get_scoring_model(self, obj):
        return _SCORING_MODEL_LABELS.get(obj.scoring_model, obj.scoring_model)


class QualityFrameworkCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = QualityFramework
        fields = [
            "name",
            "description",
            "is_active",
            "severity_weights",
            "repeated_error_severity_policy",
            "scoring_model",
            "normalization_type",
            "normalization_factor",
            "pass_threshold",
            "max_ept",
            "is_default",
        ]


class QualityResultSerializer(serializers.ModelSerializer):
    job_id = serializers.IntegerField(source="job.id", read_only=True)
    framework_id = serializers.IntegerField(source="framework.id", read_only=True)
    severity_counts = serializers.SerializerMethodField()
    total_errors = serializers.SerializerMethodField()
    total_words = serializers.SerializerMethodField()
    total_segments = serializers.SerializerMethodField()
    normalization_type = serializers.SerializerMethodField()
    normalization_factor = serializers.SerializerMethodField()
    error_breakdown = serializers.SerializerMethodField()

    class Meta:
        model = QualityResult
        fields = [
            "job_id",
            "framework_id",
            "stage",
            "model_type",
            "wep",
            "ept",
            "score_percent",
            "is_pass",
            "details",
            "severity_counts",
            "total_errors",
            "total_words",
            "total_segments",
            "normalization_type",
            "normalization_factor",
            "error_breakdown",
            "created_at",
            "updated_at",
        ]

    def get_severity_counts(self, obj):
        try:
            return (obj.details or {}).get("severity_counts")
        except Exception:
            return None

    def get_total_words(self, obj):
        try:
            return (obj.details or {}).get("total_words")
        except Exception:
            return None

    def get_total_segments(self, obj):
        try:
            return (obj.details or {}).get("total_segments")
        except Exception:
            return None

    def get_normalization_type(self, obj):
        try:
            return (obj.details or {}).get("normalization_type")
        except Exception:
            return None

    def get_total_errors(self, obj):
        try:
            return (obj.details or {}).get("total_errors")
        except Exception:
            return None

    def get_normalization_factor(self, obj):
        try:
            return (obj.details or {}).get("normalization_factor")
        except Exception:
            return None

    def get_error_breakdown(self, obj):
        try:
            return (obj.details or {}).get("error_breakdown")
        except Exception:
            return None
