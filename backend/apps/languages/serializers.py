from rest_framework import serializers

from apps.languages.models import Language


class LanguageCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Language
        fields = [
            "name",
            "native_name",
            "code",
            "client_code",
            "region",
            "direction",
            "status",
        ]


class LanguageListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Language
        fields = [
            "id",
            "name",
            "native_name",
            "code",
            "client_code",
            "region",
            "direction",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class LanguageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Language
        fields = ["id", "name", "code"]


class LanguageStatsSerializer(serializers.ModelSerializer):
    project_count = serializers.IntegerField()
    vendor_count = serializers.IntegerField()

    class Meta:
        model = Language
        fields = ["id", "name", "code", "project_count", "vendor_count"]

