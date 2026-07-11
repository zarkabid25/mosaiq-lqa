"""
External-facing serializers for the Projects API.

These run for callers authenticated by `ApiKeyAuthentication` (i.e. external
consumers signing requests with HMAC). They are deliberately slimmer than
the internal serializers — soft-delete bookkeeping, internal user identifiers,
and other internal-audit fields are stripped so we don't leak them to a
third party.

Kept side-by-side with the existing internal serializers (rather than via
inheritance) to avoid coupling the internal contract to the external one —
a refactor of the internal serializer must never silently change the
external payload.
"""

from rest_framework import serializers

from apps.clients.models import Client
from apps.languages.models import Language
from apps.languages.serializers import LanguageListSerializer
from apps.projects.models import Project, ProjectType


class ExternalProjectSerializer(serializers.ModelSerializer):
    """
    Read serializer used for list and detail external responses.

    Exposed fields are stable contract — adding a field is non-breaking,
    removing or renaming one is. Treat changes here like a public API change.
    """

    source_languages = LanguageListSerializer(many=True, read_only=True)
    target_languages = LanguageListSerializer(many=True, read_only=True)
    client_id = serializers.SerializerMethodField()
    client_name = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "uuid",
            "slug",
            "project_name",
            "description",
            "status",
            "project_type",
            "client_id",
            "client_name",
            "source_languages",
            "target_languages",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_client_id(self, obj) -> int | None:
        if obj.client and obj.client.client_id:
            return obj.client.client_id
        return None

    def get_client_name(self, obj) -> str | None:
        if obj.client and obj.client.client:
            return obj.client.client.name
        return None


class ExternalProjectCreateSerializer(serializers.ModelSerializer):
    """
    Write serializer for `POST /api/projects/create/` (external).

    The external caller does NOT pass a `user` — the API key represents a
    service account, not a person. The caller MAY pass `client`, but the
    view enforces that it equals the API key's bound client (see
    ProjectCreateAPIView.post).

    `project_type` is optional and defaults to "normal" so omitting it
    behaves like every other internal call.
    """

    source_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all()
    )
    target_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all()
    )
    client = serializers.PrimaryKeyRelatedField(
        queryset=Client.objects.all(), required=False, allow_null=True
    )
    project_type = serializers.ChoiceField(
        choices=ProjectType.choices,
        required=False,
        default=ProjectType.NORMAL,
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


class ExternalProjectUpdateSerializer(serializers.ModelSerializer):
    """Write serializer for PUT/PATCH external updates."""

    source_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all(), required=False
    )
    target_languages = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all(), required=False
    )
    project_type = serializers.ChoiceField(
        choices=ProjectType.choices,
        required=False,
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
