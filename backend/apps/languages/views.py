from django.db.models import Case, Count, IntegerField, Q, Value, When
from django_filters.rest_framework import DjangoFilterBackend
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.filters import SearchFilter
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.languages.models import Language
from apps.languages.serializers import (
    LanguageCreateSerializer,
    LanguageListSerializer,
)
from apps.projects.models import Project
from apps.vendors.models import VendorProfile


class LanguageCreateAPIView(APIView):
    @swagger_auto_schema(request_body=LanguageCreateSerializer)
    def post(self, request):
        serializer = LanguageCreateSerializer(data=request.data)
        if serializer.is_valid():
            language = serializer.save()
            return Response(
                {"message": "Language created", "id": language.id},
                status=status.HTTP_201_CREATED,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LanguageListAPIView(ListAPIView):
    queryset = Language.objects.all()
    serializer_class = LanguageListSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter]
    search_fields = ["name", "native_name", "code", "client_code"]
    filterset_fields = []

    def get_queryset(self):
        queryset = Language.objects.all()
        search_query = self.request.query_params.get("search", None)

        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query)
                | Q(native_name__icontains=search_query)
                | Q(code__icontains=search_query)
                | Q(client_code__icontains=search_query)
            )
            # Prioritize: exact match > starts with > code contains > name contains
            queryset = queryset.annotate(
                search_rank=Case(
                    When(name__iexact=search_query, then=Value(0)),
                    When(code__iexact=search_query, then=Value(0)),
                    When(client_code__iexact=search_query, then=Value(0)),
                    When(name__istartswith=search_query, then=Value(1)),
                    When(native_name__istartswith=search_query, then=Value(1)),
                    When(code__istartswith=search_query, then=Value(2)),
                    When(client_code__istartswith=search_query, then=Value(2)),
                    default=Value(3),
                    output_field=IntegerField(),
                )
            ).order_by("search_rank", "name")
        else:
            queryset = queryset.order_by("name")

        return queryset

    @swagger_auto_schema(
        operation_summary="Get Languages List with Fuzzy Search",
        operation_description="""
        **Get Languages List with Fuzzy Search**
        
        Retrieve a paginated list of languages with optional fuzzy search functionality.
        
        **Search Features:**
        - Case-insensitive partial matching
        - Searches only in the language name field
        - Returns search metadata in response
        
        **Query Parameters:**
        - search: Optional search term for fuzzy matching in language name
        - page: Page number for pagination (default: 1)
        - page_size: Number of results per page (default: 20)
        
        **Response includes:**
        - Paginated language results
        - Search query and result count (when searching)
        - Standard pagination metadata
        """,
        responses={
            200: openapi.Response(
                description="Languages retrieved successfully",
                examples={
                    "application/json": {
                        "count": 25,
                        "next": "http://example.com/api/languages/list/?page=2&search=english",
                        "previous": None,
                        "results": [
                            {
                                "id": 1,
                                "name": "English",
                                "native_name": "English",
                                "code": "en",
                                "client_code": "en-US",
                                "region": "North America",
                                "direction": "LTR",
                                "status": "Active",
                                "created_at": "2024-01-01T00:00:00Z",
                                "updated_at": "2024-01-01T00:00:00Z",
                            }
                        ],
                        "search_query": "english",
                        "search_results_count": 25,
                    }
                },
            ),
        },
        tags=["Languages"],
    )
    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            paginated_response = self.get_paginated_response(serializer.data)

            search_query = request.query_params.get("search", None)
            if search_query:
                paginated_response.data["search_query"] = search_query
                paginated_response.data["search_results_count"] = queryset.count()

            return paginated_response

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class LanguageStatsAPIView(APIView):
    def get(self, request):
        total_languages = Language.objects.count()
        active_languages = Language.objects.filter(status="Active").count()
        rtl_languages = Language.objects.filter(direction="RTL").count()

        total_projects = Project.objects.count()
        total_vendors = VendorProfile.objects.count()

        data = {
            "total_languages": total_languages,
            "active_languages": active_languages,
            "rtl_languages": rtl_languages,
            "total_projects": total_projects,
            "total_vendors": total_vendors,
        }
        return Response(data, status=status.HTTP_200_OK)


class LanguageWithStatsAPIView(APIView):
    def get(self, request):
        languages = Language.objects.all()

        result = []
        for lang in languages:
            project_count = (
                Project.objects.filter(
                    Q(source_languages=lang) | Q(target_languages=lang)
                )
                .distinct()
                .count()
            )

            vendor_count = (
                VendorProfile.objects.filter(language_specializations=lang)
                .distinct()
                .count()
            )

            result.append(
                {
                    "id": lang.id,
                    "name": lang.name,
                    "code": lang.code,
                    "project_count": project_count,
                    "vendor_count": vendor_count,
                    "status": lang.status,
                    "direction": lang.direction,
                    "created_at": lang.created_at,
                    "updated_at": lang.updated_at,
                    "direction": lang.direction,
                    "region": lang.region,
                }
            )

        return Response(result, status=status.HTTP_200_OK)


