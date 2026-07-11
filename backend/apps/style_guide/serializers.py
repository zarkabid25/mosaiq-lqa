from rest_framework import serializers

from apps.clients.models import Client
from apps.languages.models import Language
from apps.style_guide.models import JobStyleGuide, StyleGuideConfig, StyleGuideEntry


class StyleGuideConfigListSerializer(serializers.ModelSerializer):
    source_language = serializers.SerializerMethodField()
    target_language = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()
    client_name = serializers.CharField(source="client.name", read_only=True)
    entry_count = serializers.SerializerMethodField()

    class Meta:
        model = StyleGuideConfig
        fields = [
            "id",
            "uuid",
            "name",
            "source_language",
            "target_language",
            "client_name",
            "is_processed",
            "is_saved",
            "is_multi_file",
            "created_at",
            "updated_at",
            "created_by",
            "entry_count",
            "is_default",
        ]
        read_only_fields = ["id", "uuid", "created_at", "updated_at", "created_by"]

    def get_source_language(self, obj):
        if obj.source_language:
            return {
                "id": obj.source_language.id,
                "code": obj.source_language.code,
                "name": obj.source_language.name,
            }
        return None

    def get_target_language(self, obj):
        if obj.target_language:
            return {
                "id": obj.target_language.id,
                "code": obj.target_language.code,
                "name": obj.target_language.name,
            }
        return None

    def get_created_by(self, obj):
        return obj.created_by.email if obj.created_by else None

    def get_entry_count(self, obj):
        return StyleGuideEntry.objects.filter(style_guide=obj, is_active=True).count()


class StyleGuideConfigDetailSerializer(StyleGuideConfigListSerializer):
    class Meta(StyleGuideConfigListSerializer.Meta):
        fields = StyleGuideConfigListSerializer.Meta.fields + [
            "content_backup",
            "processing_error",
            "raw_content",
        ]


class StyleGuideConfigCreateUpdateSerializer(serializers.ModelSerializer):
    source_language_id = serializers.IntegerField(required=False, allow_null=True)
    target_language_id = serializers.IntegerField(required=False, allow_null=True)

    class Meta:
        model = StyleGuideConfig
        fields = [
            "name",
            "source_language_id",
            "target_language_id",
            "content_backup",
            "is_processed",
            "is_saved",
            "is_multi_file",
            "raw_content",
        ]

    def validate_source_language_id(self, value):
        if value is not None:
            try:
                Language.objects.get(id=value)
            except Language.DoesNotExist:
                raise serializers.ValidationError("Source language not found.")
        return value

    def validate_target_language_id(self, value):
        if value is not None:
            try:
                Language.objects.get(id=value)
            except Language.DoesNotExist:
                raise serializers.ValidationError("Target language not found.")
        return value

    def create(self, validated_data):
        source_language_id = validated_data.pop("source_language_id", None)
        target_language_id = validated_data.pop("target_language_id", None)
        client = self.context["client"]
        user = self.context["request"].user

        style_guide = StyleGuideConfig.objects.create(
            client=client,
            created_by=user,
            source_language_id=source_language_id,
            target_language_id=target_language_id,
            **validated_data,
        )
        return style_guide

    def update(self, instance, validated_data):
        source_language_id = validated_data.pop("source_language_id", None)
        target_language_id = validated_data.pop("target_language_id", None)

        if source_language_id is not None:
            instance.source_language_id = source_language_id
        if target_language_id is not None:
            instance.target_language_id = target_language_id

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()
        return instance


class StyleGuideConfigSerializer(serializers.ModelSerializer):
    source_language = serializers.CharField(
        source="source_language.code", read_only=True
    )
    target_language = serializers.CharField(
        source="target_language.code", read_only=True
    )
    created_by = serializers.CharField(source="created_by.email", read_only=True)
    client = serializers.CharField(source="client.name", read_only=True)
    entry_count = serializers.SerializerMethodField()

    class Meta:
        model = StyleGuideConfig
        fields = [
            "id",
            "uuid",
            "name",
            "source_language",
            "target_language",
            "client",
            "created_at",
            "updated_at",
            "created_by",
            "entry_count",
            "is_default",
        ]
        read_only_fields = ["id", "uuid", "created_at", "updated_at", "created_by"]

    def get_entry_count(self, obj):
        return StyleGuideEntry.objects.filter(style_guide=obj, is_active=True).count()


class StyleGuideEntrySerializer(serializers.ModelSerializer):
    source_language = serializers.CharField(
        source="source_language.code", read_only=True
    )
    target_language = serializers.CharField(
        source="target_language.code", read_only=True
    )

    class Meta:
        model = StyleGuideEntry
        fields = [
            "id",
            "style_guide",
            "category",
            "rule_title",
            "rule_content",
            "examples",
            "source_language",
            "target_language",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class StyleGuideEntryListSerializer(serializers.ModelSerializer):
    source_language = serializers.CharField(
        source="source_language.code", read_only=True
    )
    target_language = serializers.CharField(
        source="target_language.code", read_only=True
    )

    class Meta:
        model = StyleGuideEntry
        fields = [
            "id",
            "category",
            "rule_title",
            "rule_content",
            "examples",
            "source_language",
            "target_language",
            "priority",
            "is_active",
        ]


class JobStyleGuideSerializer(serializers.ModelSerializer):
    source_language = serializers.CharField(
        source="source_language.code", read_only=True
    )
    target_language = serializers.CharField(
        source="target_language.code", read_only=True
    )
    style_guide_name = serializers.CharField(source="style_guide.name", read_only=True)

    class Meta:
        model = JobStyleGuide
        fields = [
            "id",
            "job",
            "style_guide",
            "style_guide_name",
            "source_language",
            "target_language",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
