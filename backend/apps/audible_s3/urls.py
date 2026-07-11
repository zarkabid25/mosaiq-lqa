from django.urls import path

from apps.audible_s3.views import (
    ContentView,
    DeliveriesListView,
    HealthView,
    IngestView,
    OutputsView,
)

app_name = "audible_s3"

# Mounted at /api/audible/s3/ — paths intentionally have no trailing slash to
# match the consumer contract in 06_S3_INTEGRATION_MOSAIQ_SPEC.md.
urlpatterns = [
    path("deliveries", DeliveriesListView.as_view(), name="deliveries"),
    path("deliveries/ingest", IngestView.as_view(), name="ingest"),
    path("deliveries/<str:uuid>/content", ContentView.as_view(), name="content"),
    path("deliveries/<str:uuid>/outputs", OutputsView.as_view(), name="outputs"),
    path("health", HealthView.as_view(), name="health"),
]
