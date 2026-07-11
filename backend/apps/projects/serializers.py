from rest_framework import serializers

from apps.clients.models import Client, ClientProfile
from apps.jobs.models import Job
from apps.languages.models import Language
from apps.languages.serializers import LanguageListSerializer, LanguageSerializer
from apps.projects.models import Project
from apps.quality.serializers import QualityResultSerializer


class ProjectCreateSerializer(serializers.ModelSerializer):
    source_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all()
    )
    target_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all()
    )
    client = serializers.PrimaryKeyRelatedField(
        queryset=Client.objects.all(), required=False, allow_null=True
    )

    class Meta:
        model = Project
        fields = [
            "project_name",
            "description",
            "client",
            "source_languages",
            "target_languages",
            "status",
            "project_type",
        ]
        extra_kwargs = {
            "project_type": {"required": False},
        }

    def create(self, validated_data):
        source_languages = validated_data.pop("source_languages", [])
        target_languages = validated_data.pop("target_languages", [])
        client = validated_data.pop("client", None)

        client_profile = None
        if client:
            user = self.context["request"].user
            client_profile, created = ClientProfile.objects.get_or_create(
                user=user, client=client, defaults={"is_primary": True}
            )

        user = self.context["request"].user
        project = Project.objects.create(
            client=client_profile, user=user, **validated_data
        )

        project.source_languages.set(source_languages)
        project.target_languages.set(target_languages)

        return project


class ProjectJobSerializer(serializers.ModelSerializer):
    source_language = LanguageListSerializer()
    target_language = LanguageListSerializer()
    user_email = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()
    quality_score = serializers.SerializerMethodField()
    project_type = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = [
            "id",
            "uuid",
            "slug",
            "name",
            "description",
            "user",
            "user_email",
            "created_by",
            "source_language",
            "target_language",
            "status",
            "current_step",
            "completed_steps",
            "is_draft",
            "project_type",
            "quality_score",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at", "uuid", "slug"]

    def get_project_type(self, obj):
        return obj.project.project_type if obj.project_id else None

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None

    def get_quality_score(self, obj):
        stage_priority = ["arbitrator", "reviewer", "translator", "ai_processing"]
        results_by_stage = {
            result.stage: result for result in obj.quality_results.all()
        }

        for stage in stage_priority:
            result = results_by_stage.get(stage)
            if result:
                return QualityResultSerializer(result, context=self.context).data

        return None

    def get_created_by(self, obj):
        if obj.user:
            if obj.user.display_name:
                return obj.user.display_name
            elif obj.user.first_name and obj.user.last_name:
                return f"{obj.user.first_name} {obj.user.last_name}".strip()
            elif obj.user.first_name:
                return obj.user.first_name
            else:
                return obj.user.email
        return None


class ProjectListSerializer(serializers.ModelSerializer):
    source_languages = LanguageListSerializer(many=True)
    target_languages = LanguageListSerializer(many=True)
    user_email = serializers.SerializerMethodField()
    client_name = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "uuid",
            "slug",
            "project_name",
            "description",
            "user",
            "user_email",
            "created_by",
            "client",
            "client_name",
            "source_languages",
            "target_languages",
            "status",
            "project_type",
            "created_at",
            "updated_at",
            "is_deleted",
            "deleted_at",
            "deleted_by",
        ]
        read_only_fields = ["created_at", "updated_at", "deleted_at", "deleted_by", "uuid", "slug"]

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None

    def get_created_by(self, obj):
        if obj.user:
            if obj.user.display_name:
                return obj.user.display_name
            elif obj.user.first_name and obj.user.last_name:
                return f"{obj.user.first_name} {obj.user.last_name}".strip()
            elif obj.user.first_name:
                return obj.user.first_name
            else:
                return obj.user.email
        return None

    def get_client_name(self, obj):
        if obj.client and obj.client.user:
            return (
                f"{obj.client.user.first_name} {obj.client.user.last_name}".strip()
                or obj.client.user.email
            )
        return None


class ProjectSerializer(serializers.ModelSerializer):
    source_languages = LanguageListSerializer(many=True)
    target_languages = LanguageListSerializer(many=True)
    user_email = serializers.SerializerMethodField()
    client = serializers.SerializerMethodField()
    client_name = serializers.SerializerMethodField()
    created_by = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "uuid",
            "slug",
            "project_name",
            "description",
            "user",
            "user_email",
            "created_by",
            "client",
            "client_name",
            "source_languages",
            "target_languages",
            "status",
            "project_type",
            "created_at",
            "updated_at",
            "is_deleted",
            "deleted_at",
            "deleted_by",
        ]
        read_only_fields = ["created_at", "updated_at", "deleted_at", "deleted_by", "uuid", "slug"]

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None

    def get_client(self, obj):
        return obj.client.client.id if obj.client and obj.client.client else None

    def get_created_by(self, obj):
        if obj.user:
            if obj.user.display_name:
                return obj.user.display_name
            elif obj.user.first_name and obj.user.last_name:
                return f"{obj.user.first_name} {obj.user.last_name}".strip()
            elif obj.user.first_name:
                return obj.user.first_name
            else:
                return obj.user.email
        return None

    def get_client_name(self, obj):
        if obj.client and obj.client.client:
            return obj.client.client.name
        return None


class ProjectUpdateSerializer(serializers.ModelSerializer):
    source_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all(), required=False
    )
    target_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all(), required=False
    )

    class Meta:
        model = Project
        fields = [
            "project_name",
            "description",
            "source_languages",
            "target_languages",
            "status",
            "project_type",
        ]
        extra_kwargs = {
            "project_type": {"required": False},
        }

    def update(self, instance, validated_data):
        source_languages = validated_data.pop("source_languages", None)
        target_languages = validated_data.pop("target_languages", None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()

        if source_languages is not None:
            instance.source_languages.set(source_languages)

        if target_languages is not None:
            instance.target_languages.set(target_languages)

        return instance



class ProjectAllDataSerializer(serializers.ModelSerializer):
    source_languages = LanguageSerializer(many=True, read_only=True)
    target_languages = LanguageSerializer(many=True, read_only=True)

    created_by = serializers.SerializerMethodField()

    user_email = serializers.EmailField(source="user.email", read_only=True)
    client = serializers.IntegerField(source="client.client.id", read_only=True)
    client_name = serializers.CharField(source="client.client.name", read_only=True)

    class Meta:
        model = Project
        fields = [
            "id", "project_name", "status", "project_type",
            "user", "user_email",
            "client", "client_name",
            "created_by", "created_at", "updated_at",
            "is_deleted", "deleted_at", "deleted_by",
            "source_languages", "target_languages",
        ]
        read_only_fields = ["created_at", "updated_at", "deleted_at", "deleted_by"]

    def get_created_by(self, obj):
        return obj.user.get_display_name() if obj.user else None
