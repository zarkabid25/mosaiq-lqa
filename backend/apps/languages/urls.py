
from apps.languages.views import *

from django.urls import path

urlpatterns = [
    path("list/", LanguageListAPIView.as_view(), name="language_list"),
    path("create/", LanguageCreateAPIView.as_view(), name="language_create"),
    path("stats/", LanguageStatsAPIView.as_view(), name="language_stats"),
    path("with-stats/", LanguageWithStatsAPIView.as_view(), name="language_with_stats"),
]
