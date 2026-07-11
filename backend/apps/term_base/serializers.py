
# WARNING: Potential circular import detected. Consider refactoring.

"""
Consolidated Serializers for Term_Base App
Source files: 4
"""

# ==============================================================================
# TermBaseCRUDSerializer.py
# ==============================================================================

# serializers/TermBaseCRUDSerializer.py

from rest_framework import serializers
from apps.term_base.models import TermBaseConfig, TermBaseEntry
from apps.languages.models import Language
from apps.clients.models import Client


class TermBaseConfigListSerializer(serializers.ModelSerializer):
    """Serializer for listing TermBaseConfig model"""

    source_language = serializers.SerializerMethodField()
    target_language = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()
    client_name = serializers.CharField(source="client.name", read_only=True)
    entry_count = serializers.SerializerMethodField()

    class Meta:
        model = TermBaseConfig
        fields = [
            "id",
            "uuid",
            "name",
            "source_language",
            "target_language",
            "client_name",
            "is_processed",
            "is_saved",
            "file_name",
            "src_header",
            "trg_header",
            "created_at",
            "updated_at",
            "created_by",
            "entry_count",
            "is_default",
        ]
        read_only_fields = ["id", "uuid", "created_at", "updated_at", "created_by"]

    def get_source_language(self, obj):
        """Get source language details"""
        if obj.source_language:
            return {
                "id": obj.source_language.id,
                "code": obj.source_language.code,
                "name": obj.source_language.name,
            }
        return None

    def get_target_language(self, obj):
        """Get target language details"""
        if obj.target_language:
            return {
                "id": obj.target_language.id,
                "code": obj.target_language.code,
                "name": obj.target_language.name,
            }
        return None

    def get_created_by(self, obj):
        """Get creator email"""
        return obj.created_by.email if obj.created_by else None

    def get_entry_count(self, obj):
        """Get count of active entries for this term base"""
        entry_count = TermBaseEntry.objects.filter(term_base=obj, is_active=True).count()
        # Fallback to dataframe_backup count if no entries
        if not entry_count and obj.dataframe_backup:
            entry_count = len(obj.dataframe_backup) if isinstance(obj.dataframe_backup, list) else 0
        return entry_count


class TermBaseConfigDetailSerializer(TermBaseConfigListSerializer):
    """Serializer for TermBaseConfig detail view with additional fields"""

    class Meta(TermBaseConfigListSerializer.Meta):
        fields = TermBaseConfigListSerializer.Meta.fields + [
            "dataframe_backup",
            "processing_error",
            "file_path",
        ]


class TermBaseConfigCreateUpdateSerializer(serializers.ModelSerializer):
    """Serializer for creating and updating TermBaseConfig"""

    source_language_id = serializers.IntegerField(required=False, allow_null=True)
    target_language_id = serializers.IntegerField(required=False, allow_null=True)

    class Meta:
        model = TermBaseConfig
        fields = [
            "name",
            "source_language_id",
            "target_language_id",
            "dataframe_backup",
            "src_header",
            "trg_header",
            "is_processed",
            "is_saved",
            "file_name",
            "file_path",
        ]

    def validate_source_language_id(self, value):
        """Validate source language exists"""
        if value is not None:
            try:
                Language.objects.get(id=value)
            except Language.DoesNotExist:
                raise serializers.ValidationError("Source language not found.")
        return value

    def validate_target_language_id(self, value):
        """Validate target language exists"""
        if value is not None:
            try:
                Language.objects.get(id=value)
            except Language.DoesNotExist:
                raise serializers.ValidationError("Target language not found.")
        return value

    def create(self, validated_data):
        """Create term base with client from context"""
        source_language_id = validated_data.pop("source_language_id", None)
        target_language_id = validated_data.pop("target_language_id", None)
        client = self.context["client"]
        user = self.context["request"].user

        term_base = TermBaseConfig.objects.create(
            client=client,
            created_by=user,
            source_language_id=source_language_id,
            target_language_id=target_language_id,
            is_saved=True,
            **validated_data,
        )
        self._ensure_dataframe_backup(term_base, headers_changed=True)
        return term_base

    def update(self, instance, validated_data):
        """Update term base"""
        source_language_id = validated_data.pop("source_language_id", None)
        target_language_id = validated_data.pop("target_language_id", None)

        if source_language_id is not None:
            instance.source_language_id = source_language_id
        if target_language_id is not None:
            instance.target_language_id = target_language_id

        headers_changed = (
            ("src_header" in validated_data and validated_data["src_header"] != instance.src_header)
            or ("trg_header" in validated_data and validated_data["trg_header"] != instance.trg_header)
        )

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()
        self._ensure_dataframe_backup(instance, headers_changed=headers_changed)
        return instance

    @staticmethod
    def _ensure_dataframe_backup(instance, *, headers_changed: bool) -> None:
        """Build dataframe_backup when headers are set but backup is missing/stale.

        Without this, TB matching silently returns zero hits because
        ``TermBaseMatchingService`` reads from ``dataframe_backup``, not the
        raw file. The sibling ``TermBaseSettingsAPIView.put`` endpoint
        already does the same work; this keeps PUT/PATCH via the ViewSet
        consistent.
        """
        if not instance.src_header or not instance.trg_header or not instance.file_path:
            return
        needs_rebuild = headers_changed or not instance.dataframe_backup or not instance.is_processed
        if not needs_rebuild:
            return
        try:
            instance.rebuild_dataframe_backup()
        except ValueError as exc:
            instance.processing_error = str(exc)
            instance.is_processed = False
            instance.save(update_fields=["processing_error", "is_processed", "updated_at"])



# ==============================================================================
# TermBaseConfigSerializer.py
# ==============================================================================

from apps.term_base.models import TermBaseConfig


class TermBaseConfigSerializer(serializers.ModelSerializer):
    source_language = serializers.CharField(
        source="source_language.code", read_only=True
    )
    target_language = serializers.CharField(
        source="target_language.code", read_only=True
    )
    created_by = serializers.CharField(source="created_by.email", read_only=True)
    client = serializers.CharField(source="client.client.name", read_only=True)

    class Meta:
        model = TermBaseConfig
        fields = [
            "id",
            "uuid",
            "name",
            "source_language",
            "target_language",
            "client",
            "created_by",
            "dataframe_backup",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "uuid", "created_at", "updated_at", "created_by"]

# ==============================================================================
# TermBaseEntrySerializer.py
# ==============================================================================


from apps.term_base.models import TermBaseEntry


class TermBaseEntrySerializer(serializers.ModelSerializer):
    """Serializer for TermBaseEntry model"""

    class Meta:
        model = TermBaseEntry
        fields = [
            "id",
            "term_base",
            "source_term",
            "target_term",
            "context",
            "source_language",
            "target_language",
            "segment_id",
            "frequency",
            "priority",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class TermBaseEntryListSerializer(serializers.ModelSerializer):
    """Simplified serializer for listing term base entries"""

    class Meta:
        model = TermBaseEntry
        fields = [
            "id",
            "source_term",
            "target_term",
            "source_language",
            "target_language",
            "frequency",
            "priority",
            "is_active",
        ]
        read_only_fields = fields


class TermBaseEntryCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating term base entries"""

    class Meta:
        model = TermBaseEntry
        fields = [
            "source_term",
            "target_term",
        ]

    def validate(self, data):
        """Custom validation"""
        # Ensure source and target terms are not empty
        if not data.get("source_term", "").strip():
            raise serializers.ValidationError("Source term cannot be empty")

        if not data.get("target_term", "").strip():
            raise serializers.ValidationError("Target term cannot be empty")

        # Validate frequency and priority ranges
        if data.get("frequency", 1) < 1:
            raise serializers.ValidationError("Frequency must be at least 1")

        if data.get("priority", 1) < 1 or data.get("priority", 1) > 10:
            raise serializers.ValidationError("Priority must be between 1 and 10")

        return data

# ==============================================================================
# TermBaseSerializer.py
# ==============================================================================


class TermBaseSerializer(serializers.ModelSerializer):
    entries = TermBaseEntryListSerializer(many=True, read_only=True)
    total_entries = serializers.SerializerMethodField()
    source_language = serializers.CharField(
        source="source_language.code", read_only=True
    )
    target_language = serializers.CharField(
        source="target_language.code", read_only=True
    )
    created_by = serializers.CharField(source="created_by.email", read_only=True)
    client = serializers.CharField(source="client.client.name", read_only=True)

    class Meta:
        model = TermBaseConfig
        fields = [
            "id",
            "uuid",
            "name",
            "source_language",
            "target_language",
            "client",
            "created_by",
            "dataframe_backup",
            "entries",
            "total_entries",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "uuid", "created_at", "updated_at", "created_by"]

    def get_total_entries(self, obj):
        """Get total number of entries for this term base"""
        return obj.entries.filter(is_active=True).count()
