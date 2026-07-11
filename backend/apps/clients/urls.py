from django.urls import path

from apps.clients.views import (
    ClientProfileListAPIView,
    ClientRegistrationAPIView,
    ClientStatsAPIView,
    bulk_delete_clients_api,
    ClientDetailAPIView,
    CustomerUserCreateAPIView,
    CustomerUserResendInvitationAPIView,
    CustomerUserListAPIView,
    CustomerUserPasswordSetupAPIView,
    CustomerUserUpdateAPIView,
    CustomerUserDeleteAPIView,
    bulk_delete_customer_users_api,
    GetClientByUserIdAPIView,
)
from apps.clients.views_analytics import (
    ClientAnalyticsSummaryAPIView,
    ClientAnalyticsErrorBreakdownAPIView,
    ClientAnalyticsQualityTrendAPIView,
    ClientAnalyticsRiskMatrixAPIView,
    ClientAnalyticsInsightsAPIView,
    ClientAnalyticsJobsEfficiencyAPIView,
    ClientAnalyticsFiltersAPIView,
)

urlpatterns = [
    path("list/", ClientProfileListAPIView.as_view(), name="client-list"),
    path("create/", ClientRegistrationAPIView.as_view(), name="client_create"),
    path("stats/", ClientStatsAPIView.as_view(), name="client-stats"),
    path("bulk-delete/", bulk_delete_clients_api, name="clients-bulk-delete"),
    path("<int:client_id>/", ClientDetailAPIView.as_view(), name="client-detail"),
    path("users/create/", CustomerUserCreateAPIView.as_view(), name="user-create"),
    path(
        "users/resend-invitation/",
        CustomerUserResendInvitationAPIView.as_view(),
        name="client-user-resend-invitation",
    ),
    path(
        "<int:client_id>/users/",
        CustomerUserListAPIView.as_view(),
        name="client-user-list",
    ),
    path(
        "users/set-password/",
        CustomerUserPasswordSetupAPIView.as_view(),
        name="user-set-password",
    ),
    path(
        "users/update/<int:customer_user_id>/",
        CustomerUserUpdateAPIView.as_view(),
        name="user-update",
    ),
    path(
        "users/delete/<int:customer_user_id>/",
        CustomerUserDeleteAPIView.as_view(),
        name="user-delete",
    ),
    path(
        "users/bulk-delete/",
        bulk_delete_customer_users_api,
        name="customer-users-bulk-delete",
    ),
    path(
        "by-user/<int:user_id>/",
        GetClientByUserIdAPIView.as_view(),
        name="client-by-user-id",
    ),
    # Analytics endpoints
    path(
        "<int:client_id>/analytics/summary/",
        ClientAnalyticsSummaryAPIView.as_view(),
        name="client-analytics-summary",
    ),
    path(
        "<int:client_id>/analytics/error-breakdown/",
        ClientAnalyticsErrorBreakdownAPIView.as_view(),
        name="client-analytics-error-breakdown",
    ),
    path(
        "<int:client_id>/analytics/quality-trend/",
        ClientAnalyticsQualityTrendAPIView.as_view(),
        name="client-analytics-quality-trend",
    ),
    path(
        "<int:client_id>/analytics/risk-matrix/",
        ClientAnalyticsRiskMatrixAPIView.as_view(),
        name="client-analytics-risk-matrix",
    ),
    path(
        "<int:client_id>/analytics/insights/",
        ClientAnalyticsInsightsAPIView.as_view(),
        name="client-analytics-insights",
    ),
    path(
        "<int:client_id>/analytics/jobs-efficiency/",
        ClientAnalyticsJobsEfficiencyAPIView.as_view(),
        name="client-analytics-jobs-efficiency",
    ),
    path(
        "<int:client_id>/analytics/filters/",
        ClientAnalyticsFiltersAPIView.as_view(),
        name="client-analytics-filters",
    ),
]
