from django.urls import path

from apps.vendors.views import (
    VendorListAPIView,
    VendorCreateAPIView,
    LinguistActiveJobsAPIView,
    LinguistCompletedTasksAPIView,
    CompletedJobDetailAPIView,
    SegmentDetailAPIView,
    LinguistNotificationsAPIView,
    JobNotificationActionAPIView,
    JobNotificationDetailAPIView,
)

urlpatterns = [
    path("list/", VendorListAPIView.as_view(), name="vendor_list"),
    path("create/", VendorCreateAPIView.as_view(), name="vendor_create"),
    # Vendor Dashboard APIs
    path(
        "active-jobs/",
        LinguistActiveJobsAPIView.as_view(),
        name="linguist-active-jobs",
    ),
    path(
        "completed-tasks/",
        LinguistCompletedTasksAPIView.as_view(),
        name="linguist-completed-tasks",
    ),
    path(
        "jobs/<int:job_id>/detail/",
        CompletedJobDetailAPIView.as_view(),
        name="completed-job-detail",
    ),
    path(
        "jobs/<int:job_id>/segments/<int:segment_order>/",
        SegmentDetailAPIView.as_view(),
        name="segment-detail",
    ),
    # Notification APIs for Vendor Dashboard
    path(
        "notifications/",
        LinguistNotificationsAPIView.as_view(),
        name="linguist-notifications",
    ),
    path(
        "notifications/<int:notification_id>/",
        JobNotificationDetailAPIView.as_view(),
        name="notification-detail",
    ),
    path(
        "notifications/<int:notification_id>/action/",
        JobNotificationActionAPIView.as_view(),
        name="notification-action",
    ),
]
