from rest_framework import serializers

from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory
from apps.taxonomy.services.category_service import TaxonomyCategoryService


def _normalize_name(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise serializers.ValidationError("Name cannot be empty.")
    return value


class TaxonomySubcategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxonomySubcategory
        fields = ["id", "name", "origin"]
        read_only_fields = ["id", "origin"]

    def validate_name(self, value: str) -> str:
        return _normalize_name(value)


class TaxonomyCategoryListSerializer(serializers.ModelSerializer):
    subcategories = TaxonomySubcategorySerializer(many=True, read_only=True)

    class Meta:
        model = TaxonomyCategory
        fields = ["id", "name", "origin", "subcategories"]
        read_only_fields = ["id", "origin", "subcategories"]


class TaxonomyCategoryCreateSerializer(serializers.ModelSerializer):
    subcategories = serializers.ListField(
        child=serializers.CharField(max_length=255),
        required=False,
        default=list,
    )

    class Meta:
        model = TaxonomyCategory
        fields = ["id", "name", "origin", "subcategories"]
        read_only_fields = ["id", "origin"]

    def validate_name(self, value: str) -> str:
        return _normalize_name(value)

    def validate_subcategories(self, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for raw in value:
            name = (raw or "").strip()
            if not name:
                raise serializers.ValidationError(
                    "Subcategory names cannot be empty."
                )
            cleaned.append(name)
        return cleaned

    def create(self, validated_data) -> TaxonomyCategory:
        subcategory_names = validated_data.pop("subcategories", [])
        return TaxonomyCategoryService.create_with_subcategories(
            client=validated_data["client"],
            name=validated_data["name"],
            subcategory_names=subcategory_names,
        )


class TaxonomyCategoryRenameSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxonomyCategory
        fields = ["id", "name", "origin"]
        read_only_fields = ["id", "origin"]

    def validate_name(self, value: str) -> str:
        return _normalize_name(value)
