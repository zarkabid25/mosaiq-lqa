from django.urls import path

from apps.style_guide.views import (
    StyleGuideAPIView,
    JobStyleGuideAPIView,
    StyleGuideListingAPIView,
    StyleGuideByClientAPIView,
    StyleGuideTaskStatusAPIView,
    StyleGuideTaskStatusByTaskIDAPIView,
    StyleGuideUpdateAPIView,
    StyleGuideDetailAPIView,
    StyleGuideAIProcessAPIView,
    StyleGuideTextCreateAPIView,
    StyleGuideTextAPIView,
    StyleGuideViewSet,
    StyleGuideUploadAPIView,
    StyleGuideSetDefaultAPIView,
)

urlpatterns = [
    path("list/", StyleGuideListingAPIView.as_view(), name="style_guide_list"),
    path(
        "client/<int:client_id>/",
        StyleGuideByClientAPIView.as_view(),
        name="style_guide_by_client",
    ),
    # File upload endpoint (client-centric)
    path(
        "client/<int:client_id>/upload/",
        StyleGuideUploadAPIView.as_view(),
        name="style-guide-upload",
    ),
    # CRUD endpoints for style guides (client-centric)
    path(
        "client/<int:client_id>/style-guides/",
        StyleGuideViewSet.as_view({"get": "list", "post": "create"}),
        name="style-guide-list-create",
    ),
    path(
        "client/<int:client_id>/style-guides/<int:pk>/",
        StyleGuideViewSet.as_view(
            {
                "get": "retrieve",
                "put": "update",
                "patch": "partial_update",
                "delete": "destroy",
            }
        ),
        name="style-guide-detail",
    ),
    path("upload/", StyleGuideAPIView.as_view(), name="style_guide_upload"),
    path(
        "create-from-text/",
        StyleGuideTextCreateAPIView.as_view(),
        name="style_guide_create_from_text",
    ),
    path(
        "ai-process/",
        StyleGuideAIProcessAPIView.as_view(),
        name="style_guide_ai_process",
    ),
    path(
        "ai-process/<int:style_guide_id>/",
        StyleGuideAIProcessAPIView.as_view(),
        name="style_guide_ai_process_status",
    ),
    path(
        "update/<int:style_guide_id>/",
        StyleGuideUpdateAPIView.as_view(),
        name="style_guide_update",
    ),
    path(
        "status/<int:style_guide_id>/",
        StyleGuideTaskStatusAPIView.as_view(),
        name="style_guide_task_status",
    ),
    path(
        "task-status/<str:task_id>/",
        StyleGuideTaskStatusByTaskIDAPIView.as_view(),
        name="style_guide_task_status_by_id",
    ),
    path(
        "jobs/<int:job_id>/style-guide/",
        JobStyleGuideAPIView.as_view(),
        name="job_style_guide",
    ),
    path(
        "<int:style_guide_id>/",
        StyleGuideDetailAPIView.as_view(),
        name="style_guide_detail",
    ),
    path(
        "<int:style_guide_id>/text/",
        StyleGuideTextAPIView.as_view(),
        name="style_guide_text",
    ),
    # Set default toggle (client-scoped)
    path(
        "client/<int:client_id>/style-guides/<int:style_guide_id>/set-default/",
        StyleGuideSetDefaultAPIView.as_view(),
        name="style_guide_set_default",
    ),
    # Set default toggle (without client scope)
    path(
        "<int:style_guide_id>/set-default/",
        StyleGuideSetDefaultAPIView.as_view(),
        name="style_guide_set_default_direct",
    ),
]
