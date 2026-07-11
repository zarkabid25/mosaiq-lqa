from django.db import models


class TaxonomyCategory(models.Model):
    SYSTEM = "system"
    CUSTOM = "custom"
    ORIGIN_CHOICES = [(SYSTEM, "System"), (CUSTOM, "Custom")]

    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="taxonomy_categories",
    )
    name = models.CharField(max_length=255)
    origin = models.CharField(
        max_length=8, choices=ORIGIN_CHOICES, default=CUSTOM
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taxonomy_categories"
        # "system" > "custom" lex; -origin DESC sorts system rows first.
        ordering = ["-origin", "id"]
        indexes = [models.Index(fields=["client", "origin"])]

    def __str__(self) -> str:
        return f"{self.name} ({self.origin})"


class TaxonomySubcategory(models.Model):
    category = models.ForeignKey(
        TaxonomyCategory,
        on_delete=models.CASCADE,
        related_name="subcategories",
    )
    name = models.CharField(max_length=255)
    origin = models.CharField(
        max_length=8,
        choices=TaxonomyCategory.ORIGIN_CHOICES,
        default=TaxonomyCategory.CUSTOM,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taxonomy_subcategories"
        ordering = ["-origin", "id"]
        indexes = [models.Index(fields=["category", "origin"])]

    def __str__(self) -> str:
        return f"{self.name} ({self.origin})"
