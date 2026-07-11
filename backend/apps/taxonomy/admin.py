from django.contrib import admin

from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory


class TaxonomySubcategoryInline(admin.TabularInline):
    model = TaxonomySubcategory
    extra = 0
    fields = ("name", "origin", "created_at")
    readonly_fields = ("created_at",)


@admin.register(TaxonomyCategory)
class TaxonomyCategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "origin", "client", "created_at")
    list_filter = ("origin",)
    search_fields = ("name", "client__name")
    inlines = [TaxonomySubcategoryInline]


@admin.register(TaxonomySubcategory)
class TaxonomySubcategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "origin", "category", "created_at")
    list_filter = ("origin",)
    search_fields = ("name", "category__name")
