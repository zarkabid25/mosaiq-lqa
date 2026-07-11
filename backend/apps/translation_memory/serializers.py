"""DRF serializers for the Translation Memory ("References") feature."""

from rest_framework import serializers

from apps.translation_memory.models import (
    JobTranslationMemory,
    TranslationMemoryConfig,
    TranslationMemoryEntry,
)


_SUPPORTED_EXTS = (".xlsx",)


class TranslationMemoryUploadSerializer(serializers.Serializer):
    """Phase 1 of upload: receive the file + scope. Returns extracted headers
    so the client can show the column-picker UI in phase 2.
    """

    file = serializers.FileField()
    name = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    client_id = serializers.IntegerField()
    source_language_id = serializers.IntegerField()
    target_language_id = serializers.IntegerField()

    def validate_file(self, value):
        name = (value.name or "").lower()
        if not any(name.endswith(ext) for ext in _SUPPORTED_EXTS):
            raise serializers.ValidationError(
                f"Unsupported file type. Supported: {', '.join(_SUPPORTED_EXTS)}"
            )
        return value


class TranslationMemoryColumnSelectionSerializer(serializers.Serializer):
    """Phase 2 of upload: user picks which columns map to source / edited_target."""

    src_header = serializers.CharField(max_length=255)
    trg_header = serializers.CharField(max_length=255)

    def validate(self, attrs):
        if attrs["src_header"].strip() == attrs["trg_header"].strip():
            raise serializers.ValidationError(
                "Source and edited-target columns must be different."
            )
        return attrs


class TranslationMemoryUpdateSerializer(serializers.Serializer):
    """PATCH /api/translation-memory/<id>/ — partial update for metadata,
    optionally re-select source/edited_target columns, and/or toggle the
    default flag for the (client, source_language, target_language) scope.

    Language pair (source_language / target_language) and owning client are
    intentionally immutable — changing them would invalidate jobs that already
    reference this TM.

    Setting ``is_default=True`` transparently unsets the prior default TM in
    the same scope inside the same transaction (see ``TranslationMemoryDetailAPIView.patch``).
    """

    name = serializers.CharField(max_length=255, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    src_header = serializers.CharField(max_length=255, required=False)
    trg_header = serializers.CharField(max_length=255, required=False)
    is_default = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("No fields provided to update.")
        src = attrs.get("src_header")
        trg = attrs.get("trg_header")
        # Both column headers must travel together — a re-column is atomic.
        if (src is None) ^ (trg is None):
            raise serializers.ValidationError(
                "Provide both src_header and trg_header together, or neither."
            )
        if src is not None and src.strip() == trg.strip():
            raise serializers.ValidationError(
                "Source and edited-target columns must be different."
            )
        return attrs


class TranslationMemoryReplaceFileSerializer(serializers.Serializer):
    """PUT /api/translation-memory/<id>/replace-file/ — swap the XLSX in place.

    The config row keeps its id/name/description/language pair. All
    ``TranslationMemoryEntry`` rows are dropped so the user must re-select
    columns afterwards (call ``column-selection/`` or PATCH with headers).
    """

    file = serializers.FileField()

    def validate_file(self, value):
        name = (value.name or "").lower()
        if not any(name.endswith(ext) for ext in _SUPPORTED_EXTS):
            raise serializers.ValidationError(
                f"Unsupported file type. Supported: {', '.join(_SUPPORTED_EXTS)}"
            )
        return value


class TranslationMemoryListSerializer(serializers.ModelSerializer):
    """Compact representation for list endpoints / job-creation dropdown."""

    source_language_code = serializers.CharField(
        source="source_language.code", read_only=True, default=""
    )
    target_language_code = serializers.CharField(
        source="target_language.code", read_only=True, default=""
    )
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = TranslationMemoryConfig
        fields = [
            "id",
            "uuid",
            "name",
            "description",
            "client",
            "source_language",
            "target_language",
            "source_language_code",
            "target_language_code",
            "src_header",
            "trg_header",
            "is_processed",
            "is_default",
            "entries_count",
            "file_name",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_created_by_name(self, obj):
        """Render uploader as 'First Last' / email / username — whatever's
        available — so the FE 'Uploaded by' column has a real value instead
        of falling back to '—'.
        """
        user = obj.created_by
        if user is None:
            return ""
        first = (getattr(user, "first_name", "") or "").strip()
        last = (getattr(user, "last_name", "") or "").strip()
        full = f"{first} {last}".strip()
        if full:
            return full
        return getattr(user, "email", None) or getattr(user, "username", "") or ""


class TranslationMemoryEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = TranslationMemoryEntry
        fields = ["id", "source_raw", "edited_target_raw"]


class TranslationMemoryWizardSlimSerializer(serializers.ModelSerializer):
    """Minimal payload for the job-creation wizard's translation_memories section.

    Only the fields the FE needs to render the dropdown (`name`), submit the
    selection (`id`), confirm the scope (`client`), and pre-select the
    default (`is_default`). Everything else (timestamps, uploader, file
    metadata, columns, entry count, language-pair codes) is excluded to keep
    the bootstrap payload small.
    """

    class Meta:
        model = TranslationMemoryConfig
        fields = ["id", "uuid", "name", "client", "is_default"]
        read_only_fields = fields


class TranslationMemoryDetailSerializer(TranslationMemoryListSerializer):
    """Detail view: list view + a small sample of entries (first 50)."""

    sample_entries = serializers.SerializerMethodField()
    extracted_headers = serializers.SerializerMethodField()

    class Meta(TranslationMemoryListSerializer.Meta):
        fields = TranslationMemoryListSerializer.Meta.fields + [
            "sample_entries",
            "extracted_headers",
            "processing_error",
        ]
        read_only_fields = fields

    def get_sample_entries(self, obj):
        qs = obj.entries.all()[:50]
        return TranslationMemoryEntrySerializer(qs, many=True).data

    def get_extracted_headers(self, obj):
        # Populated transiently in the upload-phase-1 response; not stored.
        return getattr(obj, "_extracted_headers", [])


class JobTranslationMemorySerializer(serializers.ModelSerializer):
    """Read-only join row for surfacing the TM attached to a job."""

    config = TranslationMemoryListSerializer(read_only=True)

    class Meta:
        model = JobTranslationMemory
        fields = ["id", "job", "config", "is_active", "created_at"]
        read_only_fields = fields
