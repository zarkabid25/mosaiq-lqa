"""
Consolidated Serializers for Vendors App
Source files: 2
"""

# ==============================================================================
# VendorCreateSerializer.py
# ==============================================================================

# vendor_app/serializers.py

from rest_framework import serializers
from django.contrib.auth import get_user_model
from apps.languages.models import Language
from apps.vendors.models import VendorProfile
from apps.users.choices.CustomUser import ROLE_CHOICES
from django.db import transaction

User = get_user_model()


class VendorCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    locale = serializers.ChoiceField(
        choices=VendorProfile._meta.get_field("locale").choices
    )
    language_specializations = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Language.objects.all()
    )
    display_name = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )

    def validate(self, attrs):
        # Check email uniqueness
        if User.objects.filter(email=attrs["email"]).exists():
            raise serializers.ValidationError(
                {"email": "User with this email already exists."}
            )

        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    email=validated_data["email"],
                    password=validated_data["password"],
                    display_name=validated_data.get("display_name", ""),
                    role=ROLE_CHOICES.VENDOR,
                )

                vendor = VendorProfile.objects.create(
                    user=user,
                    locale=validated_data["locale"],
                    display_id=f"VEN-{VendorProfile.objects.count() + 1:03d}",
                )
                vendor.language_specializations.set(
                    validated_data["language_specializations"]
                )

                return {"user": user, "vendor_profile": vendor}
        except Exception as e:
            raise serializers.ValidationError(f"Failed to create vendor user: {str(e)}")


class VendorRegistrationResponseSerializer(serializers.Serializer):
    """
    Serializer for client registration response
    
    WARNING: Potential circular import detected. Consider refactoring.
    """

    def to_representation(self, instance):
        """Convert instance to representation"""
        user = instance["user"]
        vendor_profile = instance["vendor_profile"]
        return {
            "id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "locale": getattr(vendor_profile, "locale", ""),
            "language_specializations": [
                (lang.id, lang.name, lang.client_code, lang.code)
                for lang in vendor_profile.language_specializations.all()
            ],
            "rating": getattr(vendor_profile, "rating", 0),
            "display_id": getattr(vendor_profile, "display_id", ""),
        }

# ==============================================================================
# VendorSerializer.py
# ==============================================================================

from apps.languages.serializers import LanguageListSerializer


class VendorSerializer(serializers.ModelSerializer):
    user_email = serializers.SerializerMethodField()
    user_name = serializers.SerializerMethodField()
    language_specializations = LanguageListSerializer(many=True)
    active_projects_count = serializers.IntegerField(read_only=True)
    completed_projects_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = VendorProfile
        fields = [
            "id",
            "user",
            "user_email",
            "user_name",
            "locale",
            "language_specializations",
            "rating",
            "display_id",
            "active_projects_count",
            "completed_projects_count",
        ]
        read_only_fields = ["id", "user", "rating"]

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None

    def get_user_name(self, obj):
        if obj.user:
            return (
                f"{obj.user.first_name} {obj.user.last_name}".strip() or obj.user.email
            )
        return None

