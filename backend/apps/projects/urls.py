from django.urls import path

from apps.projects.views import (
    ProjectListView,
    ProjectDetailAPIView,
    ProjectCreateAPIView,
    ProjectUpdateAPIView,
    ProjectDeleteAPIView,
    ProjectBulkDeleteAPIView,
    ProjectJobListView,
    project_logs,
    delete_log,
    restore_log,
    project_analytics,
    ProjectSourceLanguagesAPIView,
    ProjectAllDataAPIView,
    ProjectTargetLanguagesAPIView,
    ClientProjectAPIView,
)
from apps.style_guide.views import StyleGuideListingAPIView
from apps.term_base.views import TermBaseListingAPIView

app_name = "projects"

urlpatterns = [
    # Project CRUD operations
    path("list/", ProjectListView.as_view(), name="project_list"),
    path("create/", ProjectCreateAPIView.as_view(), name="project_create"),
    path("<int:project_id>/", ProjectDetailAPIView.as_view(), name="project_detail"),
    path(
        "<int:project_id>/update/",
        ProjectUpdateAPIView.as_view(),
        name="project_update",
    ),
    path(
        "<int:project_id>/delete/",
        ProjectDeleteAPIView.as_view(),
        name="project_delete",
    ),
    path(
        "bulk-delete/", ProjectBulkDeleteAPIView.as_view(), name="project_bulk_delete"
    ),
    # Project logs
    path("logs/<int:project_id>/", project_logs, name="project_logs"),
    path("logs/delete/<int:log_id>/", delete_log, name="delete_log"),
    path("logs/restore/<int:log_id>/", restore_log, name="restore_log"),
    path("analytics/<int:project_id>/", project_analytics, name="project_analytics"),
    # Project jobs
    path(
        "<int:project_id>/jobs/", ProjectJobListView.as_view(), name="project_job_list"
    ),
    path(
        "<int:project_id>/all-data/",
        ProjectAllDataAPIView.as_view(),
        name="project_source_languages",
    ),
    path(
        "<int:project_id>/languages/source/",
        ProjectSourceLanguagesAPIView.as_view(),
        name="project_source_languages",
    ),
    path(
        "<int:project_id>/languages/target/",
        ProjectTargetLanguagesAPIView.as_view(),
        name="project_target_languages",
    ),
    # Style guide operations
    path(
        "<int:project_id>/style-guide/list/",
        StyleGuideListingAPIView.as_view(),
        name="project_style_guide_list",
    ),
    # Term base operations
    path(
        "<int:project_id>/term-base/list/",
        TermBaseListingAPIView.as_view(),
        name="project_term_base_list",
    ),
    # Client-based operations
    path(
        "clients/<int:client_id>/",
        ClientProjectAPIView.as_view(),
        name="client_projects",
    ),
]
