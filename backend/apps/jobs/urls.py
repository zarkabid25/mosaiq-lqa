from django.urls import path, include
from rest_framework.routers import DefaultRouter

from apps.jobs.views import (
    JobCreateAPIView,
    JobUpdateAPIView,
    JobListAPIView,
    JobDetailView,
    JobSourceFileUpdateView,
    JobStyleGuideCreateAPIView,
    JobAgentCreateAPIView,
    JobFileDataAPIView,
    JobFileDataFilterAPIView,
    JobFileCancelAPIView,
    JobDraftCreateAPIView,
    JobDraftUpdateAPIView,
    JobDraftSubmitAPIView,
    JobDraftListAPIView,
    MQMAudibleDashboardView,
    start_ai_processing_api,
    restart_ai_processing_api,
    get_ai_processing_progress_unified,
    stop_ai_processing,
    resume_ai_processing,
    switch_ai_model,
    bulk_delete_jobs_api,
    get_project_name_by_job_id,
    get_job_processing_info_api,
    get_job_status_api,
    validate_job_start_api,
    job_current_status_api,
    get_queue_status,
    get_available_orders,
    add_job_to_queue,
    cancel_job_from_queue,
    retry_failed_job,
    start_pending_jobs,
    change_job_priority,
    undo_job_to_stage,
    toggle_segment_action,
    generate_job_processing_report,
    get_job_processing_report,
    download_job_processing_report,
    get_job_processing_logs,
    rerun_term_base_matching_api,
    JobWizardBootstrapAPIView,
)
# Vendor read-only endpoint: a job's client's taxonomy. Lives in the taxonomy
# app (reuses its serializer + query helpers) but is routed under /api/jobs/
# because the vendor app only knows the job id, never the client id.
from apps.taxonomy.views import JobTaxonomyAPIView

router = DefaultRouter()

urlpatterns = [
    path("", include(router.urls)),
    path("create/", JobCreateAPIView.as_view(), name="job-create"),
    path("<int:job_id>/update/", JobUpdateAPIView.as_view(), name="job-update"),
    path("list/", JobListAPIView.as_view(), name="job-list"),
    path("<int:pk>/", JobDetailView.as_view(), name="job-detail"),
    path(
        "<int:pk>/mqm-audible-dashboard/",
        MQMAudibleDashboardView.as_view(),
        name="job-mqm-audible-dashboard",
    ),
    path(
        "source-file-update/",
        JobSourceFileUpdateView.as_view(),
        name="job-source-file-update",
    ),
    path(
        "<int:job_id>/style-guide/create/",
        JobStyleGuideCreateAPIView.as_view(),
        name="job-style-guide-create",
    ),
    path(
        "<int:job_id>/agent/create/",
        JobAgentCreateAPIView.as_view(),
        name="job-agent-create",
    ),
    # Job Start API endpoints
    path("validate-start/", validate_job_start_api, name="job-validate-start"),
    path(
        "<int:job_id>/processing-info/",
        get_job_processing_info_api,
        name="job-processing-info",
    ),
    path("<int:job_id>/status/", get_job_status_api, name="job-status"),
    path("ai-processing/start/", start_ai_processing_api, name="ai-processing-start"),
    path(
        "<int:job_id>/ai-processing/restart/",
        restart_ai_processing_api,
        name="ai-processing-restart",
    ),
    # AI Processing Progress endpoint (unified)
    path(
        "<int:job_id>/ai-processing/progress/",
        get_ai_processing_progress_unified,
        name="ai-processing-progress",
    ),
    # Stop / Resume / Switch-Model endpoints
    path("<int:job_id>/ai-processing/stop/",         stop_ai_processing,  name="ai-processing-stop"),
    path("<int:job_id>/ai-processing/resume/",        resume_ai_processing, name="ai-processing-resume"),
    path("<int:job_id>/ai-processing/switch-model/",  switch_ai_model,     name="ai-processing-switch-model"),
    # AI Processing Queue Management endpoints
    path(
        "ai-processing/queue/status/",
        get_queue_status,
        name="ai-processing-queue-status",
    ),
    path(
        "ai-processing/queue/available-orders/",
        get_available_orders,
        name="ai-processing-queue-available-orders",
    ),
    path("ai-processing/queue/add/", add_job_to_queue, name="ai-processing-queue-add"),
    path(
        "ai-processing/queue/cancel/",
        cancel_job_from_queue,
        name="ai-processing-queue-cancel",
    ),
    path(
        "ai-processing/queue/retry/", retry_failed_job, name="ai-processing-queue-retry"
    ),
    path(
        "ai-processing/queue/start-pending/",
        start_pending_jobs,
        name="ai-processing-queue-start-pending",
    ),
    path(
        "ai-processing/queue/change-priority/",
        change_job_priority,
        name="ai-processing-queue-change-priority",
    ),
    # Processing log report endpoints
    path("<int:job_id>/processing-report/generate/", generate_job_processing_report, name="job-processing-report-generate"),
    path("<int:job_id>/processing-report/download/", download_job_processing_report, name="job-processing-report-download"),
    path("<int:job_id>/processing-report/", get_job_processing_report, name="job-processing-report"),
    path("<int:job_id>/processing-logs/", get_job_processing_logs, name="job-processing-logs"),
    path("<int:job_id>/file-data/", JobFileDataAPIView.as_view(), name="job-file-data"),
    path(
        "<int:job_id>/file-data/filters/",
        JobFileDataFilterAPIView.as_view(),
        name="job-file-data-filters",
    ),
    path(
        "<int:job_id>/file/cancel/",
        JobFileCancelAPIView.as_view(),
        name="job-file-cancel",
    ),
    path("<int:job_id>/project/", get_project_name_by_job_id, name="job-config"),
    # Read the job's client's taxonomy for the vendor segment-review dropdown.
    path(
        "<int:job_id>/taxonomy/",
        JobTaxonomyAPIView.as_view(),
        name="job-taxonomy",
    ),
    path("bulk-delete/", bulk_delete_jobs_api, name="jobs-bulk-delete"),
    path(
        "<str:job_ids>/current-status/",
        job_current_status_api,
        name="job-current-status",
    ),
    # Simple Undo API endpoint
    path("<int:job_id>/undo/", undo_job_to_stage, name="job-undo"),
    # Re-run term base matching for a stuck job
    path(
        "<int:job_id>/term-base/rematch/",
        rerun_term_base_matching_api,
        name="job-term-base-rematch",
    ),
    # Segment action toggle API (PM only)
    path(
        "<int:job_id>/stages/<str:stage>/segments/toggle-action/",
        toggle_segment_action,
        name="job-segment-toggle-action",
    ),
    # Job-creation wizard bootstrap — aggregates 7 static GETs in one call
    path(
        "wizard-bootstrap/",
        JobWizardBootstrapAPIView.as_view(),
        name="job-wizard-bootstrap",
    ),
    path("draft/", JobDraftCreateAPIView.as_view(), name="job-draft-create"),
    path("drafts/", JobDraftListAPIView.as_view(), name="job-drafts-list"),
    path("draft/<int:pk>/", JobDraftUpdateAPIView.as_view(), name="job-draft-update"),
    path(
        "draft/<int:pk>/submit/",
        JobDraftSubmitAPIView.as_view(),
        name="job-draft-submit",
    ),
]
