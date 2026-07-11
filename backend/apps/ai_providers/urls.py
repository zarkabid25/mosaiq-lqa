"""
AI Provider URLs

Simple REST API endpoints for AI provider management.
"""

from django.urls import path

from apps.ai_providers.views import (
    AIProviderListCreateAPIView,
    AIProviderDetailAPIView,
    AIProviderModelsAPIView,
    AIProviderAPIKeyAPIView,
    AIProviderByProviderValueAPIView,
    DefaultModelsAPIView,
    ProviderChoicesAPIView,
)

app_name = "ai_providers"

urlpatterns = [
    # Provider choices for dropdown
    path("choices/", ProviderChoicesAPIView.as_view(), name="provider_choices"),
    
    # List and Create
    path("", AIProviderListCreateAPIView.as_view(), name="provider_list_create"),
    
    # Default models (for dropdown population)
    path("default-models/", DefaultModelsAPIView.as_view(), name="default_models"),
    
    # Detail, Update, Delete by ID
    path("<int:pk>/", AIProviderDetailAPIView.as_view(), name="provider_detail"),
    
    # Models management (read-only)
    path("<int:pk>/models/", AIProviderModelsAPIView.as_view(), name="provider_models"),
    
    # API Key management
    path("<int:pk>/api-key/", AIProviderAPIKeyAPIView.as_view(), name="provider_api_key"),
    
    # Get by provider value
    path("provider/<str:provider>/", AIProviderByProviderValueAPIView.as_view(), name="provider_by_value"),
]
