from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcceptAssignmentAPIView,
    AIProcessingResultsAPIView,
    AITaskListAPIView,
    AITaskMonitoringAPIView,
    ArbitratorAPIView,
    ArbitratorBySegmentAPIView,
    BulkFileUploadV2View,
    CostEstimationAPIView,
    ErrorReportPreviewAPIView,
    FailedAIProcessingDetailAPIView,
    FailedAIProcessingListAPIView,
    FailedAIProcessingStatsAPIView,
    FileDetailsAPIView,
    FileDownloadAPIView,
    FileMergerV2View,
    FileUploadAPIView,
    FileUploadUpdateAPIView,
    FirstReviewAPIView,
    FirstReviewBySegmentAPIView,
    JobAssignmentUpdateAPIView,
    JobCostEstimationAPIView,
    JobProcessingStatisticsAPIView,
    LQAConfigurationViewSet,
    LQALogViewSet,
    LQASegmentViewSet,
    LQASessionByJobView,
    LQASessionByProjectView,
    LQASessionViewSet,
    LQAStageFiltersAPIView,
    ModelPricingListAPIView,
    MyAssignedJobsAPIView,
    MyCompletedJobsAPIView,
    Reviewer2APIView,
    Reviewer2BySegmentAPIView,
    ScorecardAPIView,
    ScorecardPreviewAPIView,
    SegmentsIndexAPIView,
    SubmitArbitratorAPIView,
    SubmitFirstReviewAPIView,
    SubmitReviewer2APIView,
    SubmitTranslationAPIView,
    TranslationAPIView,
    TranslationBySegmentAPIView,
)

# Create router for ViewSets
router = DefaultRouter()
router.register(
    r"configurations", LQAConfigurationViewSet, basename="lqa-configuration"
)
router.register(r"sessions", LQASessionViewSet, basename="lqa-session")
router.register(r"segments", LQASegmentViewSet, basename="lqa-segment")
router.register(r"logs", LQALogViewSet, basename="lqa-log")

urlpatterns = [
    path("", include(router.urls)),
    path(
        "projects/<int:project_id>/sessions/",
        LQASessionByProjectView.as_view(),
        name="lqa-sessions-by-project",
    ),
    path(
        "jobs/<int:job_id>/sessions/",
        LQASessionByJobView.as_view(),
        name="lqa-sessions-by-job",
    ),
    path("file-upload/", FileUploadAPIView.as_view(), name="file_upload"),
    path(
        "file-upload/<int:file_id>/",
        FileUploadUpdateAPIView.as_view(),
        name="file_upload_update",
    ),
    # bulk file-upload (generic parser + strict validation)
    path(
        "file-upload/bulk/",
        BulkFileUploadV2View.as_view(),
        name="file_upload_bulk",
    ),
    # merge N already-uploaded files of the same extension into one
    path(
        "file-upload/merge/",
        FileMergerV2View.as_view(),
        name="file_upload_merge",
    ),
    # AI Task Monitoring URLs
    path("ai-tasks/", AITaskListAPIView.as_view(), name="ai-task-list"),
    path(
        "ai-tasks/<int:job_id>/",
        AITaskMonitoringAPIView.as_view(),
        name="ai-task-monitoring",
    ),
    # AI Processing Results URLs
    path(
        "ai-results/<int:job_id>/",
        AIProcessingResultsAPIView.as_view(),
        name="ai-processing-results",
    ),
    # Scorecard APIs
    path(
        "scorecard/<int:job_id>/", ScorecardAPIView.as_view(), name="scorecard-generate"
    ),
    path(
        "scorecard/<int:job_id>/preview/",
        ScorecardPreviewAPIView.as_view(),
        name="scorecard-preview",
    ),
    # Error Report Preview API
    path(
        "jobs/<int:job_id>/error-report/preview/",
        ErrorReportPreviewAPIView.as_view(),
        name="error-report-preview",
    ),
    # Assigned jobs for current user
    path("my-jobs/", MyAssignedJobsAPIView.as_view(), name="my-assigned-jobs"),
    # Completed jobs for current user
    path(
        "my-completed-jobs/", MyCompletedJobsAPIView.as_view(), name="my-completed-jobs"
    ),
    path(
        "jobs/<int:job_id>/assignments/",
        JobAssignmentUpdateAPIView.as_view(),
        name="job-assignments",
    ),
    path(
        "jobs/<int:job_id>/assignments/accept/",
        AcceptAssignmentAPIView.as_view(),
        name="job-assignments-accept",
    ),
    # File Download URLs
    path(
        "jobs/<int:job_id>/download/",
        FileDownloadAPIView.as_view(),
        name="job-file-download",
    ),
    path(
        "jobs/<int:job_id>/file-details/",
        FileDetailsAPIView.as_view(),
        name="job-file-details",
    ),
    # Job Processing Statistics URLs
    path(
        "jobs/<int:job_id>/processing-statistics/",
        JobProcessingStatisticsAPIView.as_view(),
        name="job-processing-statistics",
    ),

    path(
        "segments-index/<int:job_id>/",
        SegmentsIndexAPIView.as_view(),
        name="segments-index",
    ),
    # First Review URLs
    path(
        "first-reviews/<int:job_id>/",
        FirstReviewAPIView.as_view(),
        name="first-reviews",
    ),
    path(
        "first-reviews/<int:job_id>/segment/<int:segment_order>/",
        FirstReviewBySegmentAPIView.as_view(),
        name="first-review-by-segment",
    ),
    path(
        "first-reviews/<int:job_id>/submit/",
        SubmitFirstReviewAPIView.as_view(),
        name="first-review-submit",
    ),
    path(
        "filters/<int:job_id>/",
        LQAStageFiltersAPIView.as_view(),
        name="lqa-stage-filters",
    ),
    # Translation URLs
    path(
        "translations/<int:job_id>/", TranslationAPIView.as_view(), name="translations"
    ),
    path(
        "translations/<int:job_id>/segment/<int:segment_order>/",
        TranslationBySegmentAPIView.as_view(),
        name="translation-by-segment",
    ),
    path(
        "translations/<int:job_id>/submit/",
        SubmitTranslationAPIView.as_view(),
        name="translation-submit",
    ),
    # Reviewer2 URLs
    path("reviewer2/<int:job_id>/", Reviewer2APIView.as_view(), name="reviewer2"),
    path(
        "reviewer2/<int:job_id>/segment/<int:segment_order>/",
        Reviewer2BySegmentAPIView.as_view(),
        name="reviewer2-by-segment",
    ),
    path(
        "reviewer2/<int:job_id>/submit/",
        SubmitReviewer2APIView.as_view(),
        name="reviewer2-submit",
    ),
    # Arbitrator URLs
    path("arbitrator/<int:job_id>/", ArbitratorAPIView.as_view(), name="arbitrator"),
    path(
        "arbitrator/<int:job_id>/segment/<int:segment_order>/",
        ArbitratorBySegmentAPIView.as_view(),
        name="arbitrator-by-segment",
    ),
    path(
        "arbitrator/<int:job_id>/submit/",
        SubmitArbitratorAPIView.as_view(),
        name="arbitrator-submit",
    ),
    # Failed AI Processing URLs
    path(
        "failed-ai-processing/",
        FailedAIProcessingListAPIView.as_view(),
        name="failed-ai-processing-list",
    ),
    path(
        "failed-ai-processing/<int:job_id>/",
        FailedAIProcessingDetailAPIView.as_view(),
        name="failed-ai-processing-detail",
    ),
    path(
        "failed-ai-processing/stats/",
        FailedAIProcessingStatsAPIView.as_view(),
        name="failed-ai-processing-stats",
    ),
    # Cost Estimation URLs
    path(
        "cost-estimate/",
        CostEstimationAPIView.as_view(),
        name="cost-estimate",
    ),
    path(
        "jobs/<int:job_id>/cost-estimate/",
        JobCostEstimationAPIView.as_view(),
        name="job-cost-estimate",
    ),
    path(
        "model-pricing/",
        ModelPricingListAPIView.as_view(),
        name="model-pricing",
    ),
]
