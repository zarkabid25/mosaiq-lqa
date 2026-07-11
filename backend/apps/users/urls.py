from django.urls import path

from apps.users.views import (
    public,
    continue_with_microsoft,
    UserLogoutAPIView,
    MeAPIView,
    UserBulkActionsAPIView,
    bulk_delete_users_api,
    UserStatsAPIView,
    UserListAPIView,
    UserInvitationAPIView,
    ResendInvitationAPIView,
    PasswordSetupAPIView,
    PasswordUpdateAPIView,
    UserUpdateAPIView,
    UserDeleteAPIView,
    UserToggleStatusAPIView,
)

urlpatterns = [
    path("public/", public, name="public"),
    path("microsoft/", continue_with_microsoft, name="continue_with_microsoft"),
    path("logout/", UserLogoutAPIView.as_view(), name="user-logout"),
    path("me/", MeAPIView.as_view(), name="user-me"),
    path("bulk-actions/", UserBulkActionsAPIView.as_view(), name="user_bulk_actions"),
    path("bulk-delete/", bulk_delete_users_api, name="users-bulk-delete"),
    path("stats/", UserStatsAPIView.as_view(), name="user_stats"),
    path("list/", UserListAPIView.as_view(), name="user-list"),
    path("create/", UserInvitationAPIView.as_view(), name="user-created"),
    path(
        "resend-invitation/",
        ResendInvitationAPIView.as_view(),
        name="user-resend-invitation",
    ),
    path("setup-password/", PasswordSetupAPIView.as_view(), name="user-setup-password"),
    path(
        "update-password/", PasswordUpdateAPIView.as_view(), name="user-update-password"
    ),
    path("update/<int:user_id>/", UserUpdateAPIView.as_view(), name="user-update"),
    path("delete/<int:user_id>/", UserDeleteAPIView.as_view(), name="user-delete"),
    path(
        "toggle-status/<int:user_id>/",
        UserToggleStatusAPIView.as_view(),
        name="user-toggle-status",
    ),
]
