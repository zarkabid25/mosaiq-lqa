from django.urls import path

from apps.translation_memory.views import (
    TranslationMemoryColumnSelectionAPIView,
    TranslationMemoryDeleteAPIView,
    TranslationMemoryDetailAPIView,
    TranslationMemoryListAPIView,
    TranslationMemoryReplaceFileAPIView,
    TranslationMemoryUploadAPIView,
)

urlpatterns = [
    path("list/", TranslationMemoryListAPIView.as_view(), name="translation_memory_list"),
    path("upload/", TranslationMemoryUploadAPIView.as_view(), name="translation_memory_upload"),
    path(
        "<int:tm_id>/column-selection/",
        TranslationMemoryColumnSelectionAPIView.as_view(),
        name="translation_memory_column_selection",
    ),
    # GET + PATCH share this URL (detail view + partial update on the same resource).
    path("<int:tm_id>/", TranslationMemoryDetailAPIView.as_view(), name="translation_memory_detail"),
    path(
        "<int:tm_id>/replace-file/",
        TranslationMemoryReplaceFileAPIView.as_view(),
        name="translation_memory_replace_file",
    ),
    path(
        "<int:tm_id>/delete/",
        TranslationMemoryDeleteAPIView.as_view(),
        name="translation_memory_delete",
    ),
]
