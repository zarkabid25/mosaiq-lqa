from django.urls import path

from apps.mqm_audible_apis.views import (
    ExternalClientsListAPIView,
    ExternalJobAIResultsAPIView,
)


app_name = "external_api"


urlpatterns = [
    path("clients/", ExternalClientsListAPIView.as_view(), name="clients_list"),
    path(
        "projects/<int:project_id>/jobs/<int:job_id>/ai-results/",
        ExternalJobAIResultsAPIView.as_view(),
        name="job_ai_results",
    ),
]
