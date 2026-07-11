import logging

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from apps.ai_providers.models import AIProvider, DEFAULT_PROVIDER_MODELS, AIProviderChoices
from apps.ai_providers.serializers import (
    AIProviderListSerializer,
    AIProviderDetailSerializer,
    AIProviderCreateSerializer,
    AIProviderAPIKeySerializer,
)

logger = logging.getLogger(__name__)


class AIProviderListCreateAPIView(APIView):
    """
    List all AI providers or create a new one.
    """
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="List AI Providers",
        operation_description="Get all active AI providers with their models (from DEFAULT_PROVIDER_MODELS).",
        responses={200: AIProviderListSerializer(many=True)},
    )
    def get(self, request):
        """List all AI providers."""
        providers = AIProvider.objects.all().order_by("provider")
        serializer = AIProviderListSerializer(providers, many=True)
        return Response({
            "success": True,
            "data": serializer.data,
            "count": providers.count(),
        })

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Create AI Provider",
        operation_description="""
        Create a new AI provider with API key.
        
        **Request Body:**
        ```json
        {
            "provider": "openai",
            "api_key": "sk-xxx...",
            "api_base_url": "https://api.openai.com/v1",  // Optional
            "is_exceeded": false  // Optional, default false
        }
        ```
        
        **Note:** Models are automatically retrieved from DEFAULT_PROVIDER_MODELS based on provider value.
        Available providers: openai, anthropic, google
        """,
        request_body=AIProviderCreateSerializer,
        responses={
            201: AIProviderDetailSerializer,
            400: "Bad request",
        },
    )
    def post(self, request):
        """Create a new AI provider."""
        serializer = AIProviderCreateSerializer(
            data=request.data,
            context={"request": request}
        )
        
        if serializer.is_valid():
            provider = serializer.save()
            response_serializer = AIProviderDetailSerializer(provider)
            return Response({
                "success": True,
                "message": f"Provider '{provider.get_provider_display()}' created successfully",
                "data": response_serializer.data,
            }, status=status.HTTP_201_CREATED)
        
        return Response({
            "success": False,
            "errors": serializer.errors,
        }, status=status.HTTP_400_BAD_REQUEST)


class AIProviderDetailAPIView(APIView):
    """
    Retrieve, update, or delete an AI provider.
    """
    permission_classes = [IsAuthenticated]

    def get_object(self, pk):
        return get_object_or_404(AIProvider, pk=pk)

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Get AI Provider",
        operation_description="Get details of a specific AI provider with models.",
        responses={200: AIProviderDetailSerializer},
    )
    def get(self, request, pk):
        """Get provider details."""
        provider = self.get_object(pk)
        serializer = AIProviderDetailSerializer(provider)
        return Response({
            "success": True,
            "data": serializer.data,
        })

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Update AI Provider (Full)",
        operation_description="Update all fields of an AI provider.",
        request_body=AIProviderCreateSerializer,
        responses={200: AIProviderDetailSerializer},
    )
    def put(self, request, pk):
        """Update provider (full update)."""
        provider = self.get_object(pk)
        serializer = AIProviderCreateSerializer(
            provider,
            data=request.data,
            context={"request": request}
        )
        
        if serializer.is_valid():
            provider = serializer.save()
            response_serializer = AIProviderDetailSerializer(provider)
            return Response({
                "success": True,
                "message": f"Provider '{provider.get_provider_display()}' updated successfully",
                "data": response_serializer.data,
            })
        
        return Response({
            "success": False,
            "errors": serializer.errors,
        }, status=status.HTTP_400_BAD_REQUEST)

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Update AI Provider (Partial)",
        operation_description="Partially update an AI provider.",
        request_body=AIProviderCreateSerializer,
        responses={200: AIProviderDetailSerializer},
    )
    def patch(self, request, pk):
        """Update provider (partial update)."""
        provider = self.get_object(pk)
        serializer = AIProviderCreateSerializer(
            provider,
            data=request.data,
            partial=True,
            context={"request": request}
        )
        
        if serializer.is_valid():
            provider = serializer.save()
            response_serializer = AIProviderDetailSerializer(provider)
            return Response({
                "success": True,
                "message": f"Provider '{provider.get_provider_display()}' updated successfully",
                "data": response_serializer.data,
            })
        
        return Response({
            "success": False,
            "errors": serializer.errors,
        }, status=status.HTTP_400_BAD_REQUEST)

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Delete AI Provider",
        operation_description="Delete an AI provider permanently.",
        responses={200: "Provider deleted successfully"},
    )
    def delete(self, request, pk):
        """Delete a provider permanently."""
        provider = self.get_object(pk)
        provider.delete()
        
        return Response({
            "success": True,
            "message": f"Provider '{provider.get_provider_display()}' deleted successfully",
        })


class AIProviderModelsAPIView(APIView):
    """
    Get models for a specific provider (read-only).
    Models come from DEFAULT_PROVIDER_MODELS based on provider value.
    """
    permission_classes = [IsAuthenticated]

    def get_object(self, pk):
        return get_object_or_404(AIProvider, pk=pk)

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Get Provider Models",
        operation_description="Get the list of models for a specific provider (from DEFAULT_PROVIDER_MODELS).",
        responses={
            200: openapi.Response(
                description="Models list",
                examples={
                    "application/json": {
                        "success": True,
                        "provider_id": 1,
                        "provider": "openai",
                        "provider_display": "OpenAI",
                        "models": ["gpt-5.4", "gpt-5.4-pro", "gpt-5-nano"],
                    }
                },
            )
        },
    )
    def get(self, request, pk):
        """Get models for a provider."""
        provider = self.get_object(pk)
        return Response({
            "success": True,
            "provider_id": provider.id,
            "provider": provider.provider,
            "provider_display": provider.get_provider_display(),
            "models": DEFAULT_PROVIDER_MODELS.get(provider.provider.lower(), []),
        })


class AIProviderAPIKeyAPIView(APIView):
    """
    Update API key for a specific provider.
    """
    permission_classes = [IsAuthenticated]

    def get_object(self, pk):
        return get_object_or_404(AIProvider, pk=pk)

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Update Provider API Key",
        operation_description="Update the API key for a provider (will be encrypted).",
        request_body=AIProviderAPIKeySerializer,
        responses={200: "API key updated successfully"},
    )
    def patch(self, request, pk):
        """Update API key."""
        provider = self.get_object(pk)
        serializer = AIProviderAPIKeySerializer(data=request.data)
        
        if serializer.is_valid():
            provider.set_api_key(serializer.validated_data["api_key"])
            provider.save(update_fields=["encrypted_api_key"])
            
            return Response({
                "success": True,
                "message": f"API key updated for provider '{provider.get_provider_display()}'",
            })
        
        return Response({
            "success": False,
            "errors": serializer.errors,
        }, status=status.HTTP_400_BAD_REQUEST)


class AIProviderByProviderValueAPIView(APIView):
    """
    Get provider by provider value (e.g., 'openai', 'anthropic').
    """
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Get Provider by Value",
        operation_description="Get provider details by provider value (case-insensitive).",
        manual_parameters=[
            openapi.Parameter(
                "provider",
                openapi.IN_PATH,
                description="Provider value (e.g., 'openai', 'anthropic', 'google')",
                type=openapi.TYPE_STRING,
            ),
        ],
        responses={
            200: AIProviderDetailSerializer,
            404: "Provider not found",
        },
    )
    def get(self, request, provider):
        """Get provider by provider value."""
        provider_obj = AIProvider.objects.filter(
            provider__iexact=provider.strip()
        ).first()
        
        if not provider_obj:
            return Response({
                "success": False,
                "error": f"Provider '{provider}' not found",
            }, status=status.HTTP_404_NOT_FOUND)
        
        serializer = AIProviderDetailSerializer(provider_obj)
        return Response({
            "success": True,
            "data": serializer.data,
        })


class ProviderChoicesAPIView(APIView):
    """
    Get available provider choices for dropdown.
    """
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Get Provider Choices",
        operation_description="""
        Get list of available provider choices for dropdown selection.
        
        Returns provider options with value and label for frontend dropdown.
        """,
        responses={
            200: openapi.Response(
                description="Provider choices",
                examples={
                    "application/json": {
                        "success": True,
                        "data": [
                            {"value": "openai", "label": "OpenAI"},
                            {"value": "anthropic", "label": "Anthropic"},
                            {"value": "google", "label": "Google AI"},
                        ]
                    }
                },
            )
        },
    )
    def get(self, request):
        """Get provider choices for dropdown."""
        choices = [
            {"value": choice[0], "label": choice[1]}
            for choice in AIProviderChoices.choices
        ]
        
        return Response({
            "success": True,
            "data": choices,
        })


class DefaultModelsAPIView(APIView):
    """
    Get default models for providers.
    """
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["AI Providers"],
        operation_summary="Get Default Models",
        operation_description="""
        Get default models for all providers or a specific provider.
        
        Query params:
        - provider: (optional) Get models for specific provider (openai, anthropic, google)
        """,
        manual_parameters=[
            openapi.Parameter(
                "provider",
                openapi.IN_QUERY,
                description="Provider value to get models for",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Default models",
                examples={
                    "application/json": {
                        "success": True,
                        "data": {
                            "openai": ["gpt-5.4", "gpt-5.4-pro", "gpt-5-nano"],
                            "anthropic": ["claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5-20251001"],
                            "google": ["gemini-3.1-pro-preview", "gemini-3.1-flash-lite-preview", "gemini-3-flash-preview", "gemini-2.5-flash"],
                        }
                    }
                },
            )
        },
    )
    def get(self, request):
        """Get default models."""
        provider_value = request.query_params.get("provider")
        
        if provider_value:
            # Get models for specific provider
            provider_value_lower = provider_value.lower().strip()
            models = DEFAULT_PROVIDER_MODELS.get(provider_value_lower, [])
            
            return Response({
                "success": True,
                "provider": provider_value_lower,
                "models": models,
            })
        
        # Return all default models
        return Response({
            "success": True,
            "data": DEFAULT_PROVIDER_MODELS,
        })
