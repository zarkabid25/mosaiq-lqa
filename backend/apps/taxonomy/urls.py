from django.urls import path

from apps.taxonomy.views import (
    TaxonomyCategoryDetailAPIView,
    TaxonomyCategoryListCreateAPIView,
    TaxonomyResetAPIView,
    TaxonomySubcategoryCreateAPIView,
    TaxonomySubcategoryDetailAPIView,
)

urlpatterns = [
    path(
        "categories/",
        TaxonomyCategoryListCreateAPIView.as_view(),
        name="taxonomy-category-list",
    ),
    path(
        "categories/<int:category_id>/",
        TaxonomyCategoryDetailAPIView.as_view(),
        name="taxonomy-category-detail",
    ),
    path(
        "categories/<int:category_id>/subcategories/",
        TaxonomySubcategoryCreateAPIView.as_view(),
        name="taxonomy-subcategory-create",
    ),
    path(
        "categories/<int:category_id>/subcategories/<int:subcategory_id>/",
        TaxonomySubcategoryDetailAPIView.as_view(),
        name="taxonomy-subcategory-detail",
    ),
    path(
        "reset/",
        TaxonomyResetAPIView.as_view(),
        name="taxonomy-reset",
    ),
]
