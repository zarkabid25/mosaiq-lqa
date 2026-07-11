from django.db import transaction

from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory


class TaxonomyCategoryService:
    @staticmethod
    @transaction.atomic
    def create_with_subcategories(
        client, name: str, subcategory_names: list[str]
    ) -> TaxonomyCategory:
        category = TaxonomyCategory.objects.create(
            client=client,
            name=name,
            origin=TaxonomyCategory.CUSTOM,
        )
        if subcategory_names:
            TaxonomySubcategory.objects.bulk_create(
                [
                    TaxonomySubcategory(
                        category=category,
                        name=sub_name,
                        origin=TaxonomyCategory.CUSTOM,
                    )
                    for sub_name in subcategory_names
                ]
            )
        return category
