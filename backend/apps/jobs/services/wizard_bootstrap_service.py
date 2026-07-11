import logging

from apps.ai_providers.models import DEFAULT_PROVIDER_MODELS, AIProvider
from apps.clients.models import Client
from apps.projects.models import Project
from apps.quality.models import QualityFramework
from apps.style_guide.models import StyleGuideConfig

logger = logging.getLogger(__name__)

_UNSET = object()


class JobWizardBootstrapService:

    PAGINATED_SECTIONS = ("users", "project_style_guides")
    DEFAULT_LIMIT = 20
    MAX_LIMIT = 100

    USER_FILTER_PARAM_MAP = {
        "users_search": "search",
        "users_role": "role",
        "users_status": "status",
        "users_ordering": "ordering",
        "users_has_projects": "has_projects",
        "users_date_from": "date_from",
        "users_date_to": "date_to",
    }

    def __init__(
        self,
        *,
        client_id: int,
        project_id: int,
        section: str | None,
        offset: int,
        limit: int,
        user_filter_params: dict,
        source_language_id: int | None = None,
        target_language_id: int | None = None,
    ):
        self.client_id = client_id
        self.project_id = project_id
        self.section = section if section in self.PAGINATED_SECTIONS else None
        self.offset = offset
        self.limit = limit
        self.user_filter_params = user_filter_params or {}
        # Optional language-pair scope for the translation_memory_default
        # section. When both are provided, the section returns the single
        # default TM for (client, source_lang, target_lang) or null. When
        # either is missing, the section returns null (scope undetermined).
        self.source_language_id = source_language_id
        self.target_language_id = target_language_id
        self._project_cache = _UNSET

    @classmethod
    def parse_pagination(cls, query_params) -> tuple[str | None, int, int]:
        raw_section = (query_params.get("section") or "").strip()
        section = raw_section if raw_section in cls.PAGINATED_SECTIONS else None

        try:
            offset = int(query_params.get("offset", "0") or "0")
            if offset < 0:
                offset = 0
        except (TypeError, ValueError):
            offset = 0

        try:
            limit = int(query_params.get("limit", str(cls.DEFAULT_LIMIT)) or cls.DEFAULT_LIMIT)
            if limit < 1:
                limit = cls.DEFAULT_LIMIT
            if limit > cls.MAX_LIMIT:
                limit = cls.MAX_LIMIT
        except (TypeError, ValueError):
            limit = cls.DEFAULT_LIMIT

        return section, offset, limit

    @classmethod
    def remap_user_filter_params(cls, query_params) -> dict:
        forwarded = {}
        for src, dst in cls.USER_FILTER_PARAM_MAP.items():
            value = query_params.get(src)
            if value is not None and value != "":
                forwarded[dst] = value
        return forwarded

    def build(self) -> dict:
        sections = [
            self._section_source_languages(),
            self._section_target_languages(),
            self._section_style_guides(
                offset=(self.offset if self.section == "project_style_guides" else 0),
                limit=(self.limit if self.section == "project_style_guides" else self.DEFAULT_LIMIT),
            ),
            self._section_users(),
            self._section_ai_providers(),
            self._section_default_models(),
            self._section_quality_frameworks(),
            self._section_translation_memories(),
        ]
        return {
            "success": True,
            "client_id": self.client_id,
            "project_id": self.project_id,
            "paginated_section": self.section,
            "sections": sections,
        }

    # ------------------------------------------------------------------ #
    # Section builders                                                   #
    # ------------------------------------------------------------------ #

    def _section_source_languages(self) -> dict:
        project = self._get_project()
        if project is None:
            return self._error_section(
                key="project_source_languages",
                endpoint=f"/api/projects/{self.project_id}/languages/source/",
                message="Project not found",
                http_status=404,
            )
        source = list(project.source_languages.all().values("id", "name", "code"))
        return {
            "key": "project_source_languages",
            "endpoint": f"/api/projects/{self.project_id}/languages/source/",
            "status": 200,
            "response": {
                "project_id": project.id,
                "source_languages": source,
            },
        }

    def _section_target_languages(self) -> dict:
        project = self._get_project()
        if project is None:
            return self._error_section(
                key="project_target_languages",
                endpoint=f"/api/projects/{self.project_id}/languages/target/",
                message="Project not found",
                http_status=404,
            )
        target = list(project.target_languages.all().values("id", "name", "code"))
        return {
            "key": "project_target_languages",
            "endpoint": f"/api/projects/{self.project_id}/languages/target/",
            "status": 200,
            "response": {
                "project_id": project.id,
                "target_languages": target,
            },
        }

    def _section_style_guides(self, *, offset: int, limit: int) -> dict:
        from apps.style_guide.serializers import StyleGuideConfigSerializer

        project = self._get_project()
        if project is None:
            return self._error_section(
                key="project_style_guides",
                endpoint=f"/api/projects/{self.project_id}/style-guide/list/",
                message=f"Project with ID {self.project_id} not found",
                http_status=404,
            )

        client = None
        client_profile = project.client
        if client_profile and client_profile.client:
            client = client_profile.client

        queryset = (
            StyleGuideConfig.objects.filter(client=client, is_processed=True).order_by("-id")
            if client
            else StyleGuideConfig.objects.none()
        )

        total = queryset.count()
        sliced = queryset[offset : offset + limit]
        data = StyleGuideConfigSerializer(sliced, many=True).data

        return {
            "key": "project_style_guides",
            "endpoint": f"/api/projects/{self.project_id}/style-guide/list/",
            "status": 200,
            "response": {
                "status": "success",
                "message": "Style guides retrieved successfully",
                "data": data,
                "pagination": self._offset_pagination_block(offset, limit, total),
            },
        }

    def _section_users(self) -> dict:
        # Wizard humans step only assigns linguists — force role=linguist and
        # skip pagination so the FE dropdown gets every linguist in one shot.
        from apps.users.serializers import UserListSerializer
        from apps.users.services.user_query_service import UserQueryService

        try:
            params = dict(self.user_filter_params)
            params["role"] = "linguist"
            queryset, applied_filters = UserQueryService(params).build()
            search_query = (params.get("search") or "").strip()

            total = queryset.count()
            active_count = queryset.filter(is_active=True).count()
            staff_count = queryset.filter(is_staff=True).count()
            data = UserListSerializer(list(queryset), many=True).data
        except Exception as exc:
            logger.exception("Wizard bootstrap: users section failed")
            return self._error_section(
                key="users",
                endpoint="/api/users/list/",
                message=str(exc),
                http_status=500,
            )

        return {
            "key": "users",
            "endpoint": "/api/users/list/",
            "status": 200,
            "response": {
                "status": "success",
                "message": "Users retrieved successfully",
                "data": data,
                "meta": {
                    "filters_applied": applied_filters,
                    "search_query": search_query,
                    "search_results_count": total,
                    "total_users": total,
                    "active_users": active_count,
                    "staff_users": staff_count,
                },
            },
        }

    def _section_ai_providers(self) -> dict:
        from apps.ai_providers.serializers import AIProviderListSerializer

        providers = AIProvider.objects.all().order_by("provider")
        data = AIProviderListSerializer(providers, many=True).data
        return {
            "key": "ai_providers",
            "endpoint": "/api/ai-providers/",
            "status": 200,
            "response": {
                "success": True,
                "data": data,
                "count": len(data),
            },
        }

    def _section_default_models(self) -> dict:
        return {
            "key": "ai_default_models",
            "endpoint": "/api/ai-providers/default-models/",
            "status": 200,
            "response": {
                "success": True,
                "data": DEFAULT_PROVIDER_MODELS,
            },
        }

    def _section_quality_frameworks(self) -> dict:
        from apps.quality.serializers import QualityFrameworkSerializer

        try:
            client = Client.objects.get(id=self.client_id)
        except Client.DoesNotExist:
            return self._error_section(
                key="quality_frameworks",
                endpoint=f"/api/quality/clients/{self.client_id}/quality-frameworks",
                message=f"Client with ID {self.client_id} not found",
                http_status=404,
            )

        frameworks = QualityFramework.objects.filter(client=client).order_by("-created_at")
        data = QualityFrameworkSerializer(frameworks, many=True).data
        return {
            "key": "quality_frameworks",
            "endpoint": f"/api/quality/clients/{self.client_id}/quality-frameworks",
            "status": 200,
            "response": data,
        }

    def _section_translation_memories(self) -> dict:
        """Return Translation Memories for the wizard's TM step.

        Each row carries ``is_default`` and language-pair codes so the FE
        can populate its dropdown and pre-select the default once the user
        picks a language pair.

        Filtering:

        * If BOTH ``source_language_id`` and ``target_language_id`` are
          provided, returns the TMs matching that exact
          (client, source_lang, target_lang) scope — the focused list the
          wizard step will actually render.
        * Otherwise returns ALL non-deleted TMs for the client across every
          language pair, so the FE has enough data to filter locally once
          the user picks the pair. The FE filters by
          ``source_language == picked_source && target_language == picked_target``
          and pre-selects the row where ``is_default === true``.

        Ordering: ``-is_default, -updated_at`` so the default (if any) is at
        index 0. The partial unique index ``tm_one_default_per_scope``
        guarantees at most one ``is_default=True`` row per scope, but across
        multiple language pairs the result can contain several
        ``is_default=True`` rows (one per pair).
        """
        from apps.translation_memory.models import TranslationMemoryConfig
        from apps.translation_memory.serializers import (
            TranslationMemoryWizardSlimSerializer,
        )

        endpoint = (
            "/api/translation-memory/list/"
            f"?client_id={self.client_id}"
            f"&source_language_id={self.source_language_id or ''}"
            f"&target_language_id={self.target_language_id or ''}"
        )

        queryset = TranslationMemoryConfig.objects.filter(
            client_id=self.client_id,
            is_deleted=False,
        )
        if self.source_language_id and self.target_language_id:
            queryset = queryset.filter(
                source_language_id=self.source_language_id,
                target_language_id=self.target_language_id,
            )
        queryset = queryset.order_by("-is_default", "-updated_at")

        # Slim serializer — wizard only needs id/name/client/is_default per row.
        data = TranslationMemoryWizardSlimSerializer(queryset, many=True).data
        return {
            "key": "translation_memories",
            "endpoint": endpoint,
            "status": 200,
            "response": data,
        }

    # ------------------------------------------------------------------ #
    # Helpers                                                            #
    # ------------------------------------------------------------------ #

    def _get_project(self):
        if self._project_cache is _UNSET:
            try:
                self._project_cache = (
                    Project.objects.select_related("client__client").get(pk=self.project_id)
                )
            except Project.DoesNotExist:
                self._project_cache = None
        return self._project_cache

    @staticmethod
    def _error_section(*, key: str, endpoint: str, message: str, http_status: int) -> dict:
        return {
            "key": key,
            "endpoint": endpoint,
            "status": http_status,
            "response": {"error": message},
        }

    @staticmethod
    def _offset_pagination_block(offset: int, limit: int, total: int) -> dict:
        return {
            "offset": offset,
            "limit": limit,
            "total_items": total,
            "has_more": offset + limit < total,
        }
