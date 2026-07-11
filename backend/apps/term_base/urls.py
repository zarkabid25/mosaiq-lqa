from django.urls import path

from apps.term_base.views import (
    TermBaseListingAPIView,
    TermBaseByClientAPIView,
    TermBaseUploadAPIView,
    TermBaseViewSet,
    TermBaseAPIView,
    JobTermBaseAPIView,
    TermBaseSettingsAPIView,
    TermBaseMatchesAPIView,
    TermBaseDataDisplayAPIView,
    TermBaseDataBulkAPIView,
    TermBaseDataUpdateAPIView,
    TermBaseDeleteAPIView,
    TermBaseSetDefaultAPIView,
)

urlpatterns = [
    path("list/", TermBaseListingAPIView.as_view(), name="term_base_list"),
    path(
        "client/<int:client_id>/",
        TermBaseByClientAPIView.as_view(),
        name="term_base_by_client",
    ),
    # File upload endpoint (client-centric)
    path(
        "client/<int:client_id>/upload/",
        TermBaseUploadAPIView.as_view(),
        name="term-base-upload",
    ),
    # CRUD endpoints for term bases (client-centric)
    # Note: Create is disabled - use upload endpoint instead
    path(
        "client/<int:client_id>/term-bases/",
        TermBaseViewSet.as_view({"get": "list"}),
        name="term-base-list",
    ),
    path(
        "client/<int:client_id>/term-bases/<int:pk>/",
        TermBaseViewSet.as_view(
            {
                "get": "retrieve",
                "put": "update",
                "patch": "partial_update",
                "delete": "destroy",
            }
        ),
        name="term-base-detail",
    ),
    # Term Base operations endpoints
    path("upload/", TermBaseAPIView.as_view(), name="term_base_upload"),
    path(
        "update-terms/",
        TermBaseSettingsAPIView.as_view(),
        name="term_base_update_settings",
    ),
    path(
        "jobs/<int:job_id>/term-base/",
        JobTermBaseAPIView.as_view(),
        name="job_term_base",
    ),
    path(
        "matches/<int:job_id>/",
        TermBaseMatchesAPIView.as_view(),
        name="term_base_matches",
    ),
    # Display term base data in source/target format
    path(
        "<int:term_base_id>/data/",
        TermBaseDataDisplayAPIView.as_view(),
        name="term_base_data_display",
    ),
    path(
        "<int:term_base_id>/data/add/",
        TermBaseDataBulkAPIView.as_view(),
        name="term_base_data_create",
    ),
    # Bulk delete endpoint (DELETE with indices in body)
    path(
        "<int:term_base_id>/data/bulk-delete/",
        TermBaseDataBulkAPIView.as_view(),
        name="term_base_data_bulk_delete",
    ),
    path(
        "<int:term_base_id>/data/<int:index>/",
        TermBaseDataUpdateAPIView.as_view(),
        name="term_base_data_update",
    ),
    path(
        "<int:term_base_id>/delete/",
        TermBaseDeleteAPIView.as_view(),
        name="term_base_delete",
    ),
    # Set default toggle (client-scoped)
    path(
        "client/<int:client_id>/term-bases/<int:term_base_id>/set-default/",
        TermBaseSetDefaultAPIView.as_view(),
        name="term_base_set_default",
    ),
    # Set default toggle (without client scope)
    path(
        "<int:term_base_id>/set-default/",
        TermBaseSetDefaultAPIView.as_view(),
        name="term_base_set_default_direct",
    ),
]
