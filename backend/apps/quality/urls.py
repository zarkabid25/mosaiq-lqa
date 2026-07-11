from django.urls import path

from apps.quality.views import (
    ClientQualityFrameworkListCreateAPIView,
    QualityFrameworkDetailAPIView,
    QualityFrameworkActivateDeactivateAPIView,
    QualityFrameworkSetDefaultAPIView,
    ClientDefaultQualityFrameworkAPIView,
    ClientJobsQualityListAPIView,
    QualityMetaAPIView,
)

urlpatterns = [
    path(
        "clients/<int:client_id>/quality-frameworks",
        ClientQualityFrameworkListCreateAPIView.as_view(),
        name="quality-frameworks-list-create",
    ),
    path(
        "clients/<int:client_id>/quality-frameworks/default",
        ClientDefaultQualityFrameworkAPIView.as_view(),
        name="quality-frameworks-default",
    ),
    path(
        "quality-frameworks/<int:framework_id>",
        QualityFrameworkDetailAPIView.as_view(),
        name="quality-frameworks-detail",
    ),
    path(
        "quality-frameworks/<int:framework_id>/activate",
        QualityFrameworkActivateDeactivateAPIView.as_view(),
        name="quality-framework-activate",
    ),
    path(
        "clients/<int:client_id>/quality-frameworks/<int:framework_id>/set-default",
        QualityFrameworkSetDefaultAPIView.as_view(),
        name="quality-frameworks-set-default",
    ),
    path(
        "clients/<int:client_id>/jobs-quality",
        ClientJobsQualityListAPIView.as_view(),
        name="client-jobs-quality",
    ),
    path("meta", QualityMetaAPIView.as_view(), name="quality-meta"),
]
