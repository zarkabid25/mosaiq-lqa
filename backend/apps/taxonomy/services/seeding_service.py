from django.db import transaction

from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory


DEFAULT_TAXONOMY: list[tuple[str, list[str]]] = [
    ("Accuracy", ["Mistranslation", "Omission", "Addition"]),
    ("Terminology", ["Inconsistent term", "Wrong term"]),
    ("Grammar", ["Syntax", "Agreement"]),
    ("Style", ["Register", "Awkward phrasing", "Tone"]),
    (
        "Locale conventions",
        ["Punctuation", "Date format", "Time format", "Number format"],
    ),
    ("Formatting", ["Whitespace", "Tags / markup"]),
]


class TaxonomySeedingService:
    @classmethod
    @transaction.atomic
    def seed_for_client(cls, client) -> int:
        if TaxonomyCategory.objects.filter(
            client=client, origin=TaxonomyCategory.SYSTEM
        ).exists():
            return 0
        return cls._create_defaults(client)

    @classmethod
    @transaction.atomic
    def reset_for_client(cls, client) -> int:
        TaxonomyCategory.objects.filter(client=client).delete()
        return cls._create_defaults(client)

    @staticmethod
    def _create_defaults(client) -> int:
        created_categories = 0
        for cat_name, sub_names in DEFAULT_TAXONOMY:
            category = TaxonomyCategory.objects.create(
                client=client,
                name=cat_name,
                origin=TaxonomyCategory.SYSTEM,
            )
            created_categories += 1
            TaxonomySubcategory.objects.bulk_create(
                [
                    TaxonomySubcategory(
                        category=category,
                        name=sub,
                        origin=TaxonomyCategory.SYSTEM,
                    )
                    for sub in sub_names
                ]
            )
        return created_categories
