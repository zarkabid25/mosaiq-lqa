from django.conf import settings
from typing import Dict, Any, List


class ModelConfig:
    """Configuration for model behavior"""

    # Cache settings
    CACHE_TIMEOUT = getattr(settings, "MODEL_CACHE_TIMEOUT", 300)
    CACHE_PREFIX = getattr(settings, "MODEL_CACHE_PREFIX", "model")

    # Search settings
    SEARCH_FIELDS = {
        "ClientProfile": ["client__domain"],
        "VendorProfile": [
            "display_id",
            "user__email",
            "user__first_name",
            "user__last_name",
        ],
        "Project": ["name", "description"],
        "Job": ["name", "description", "project__name"],
        "Document": ["name", "description"],
    }

    # Pagination settings
    DEFAULT_PAGE_SIZE = getattr(settings, "DEFAULT_PAGE_SIZE", 20)
    MAX_PAGE_SIZE = getattr(settings, "MAX_PAGE_SIZE", 100)

    # Bulk operations
    BULK_CREATE_BATCH_SIZE = getattr(settings, "BULK_CREATE_BATCH_SIZE", 100)

    @classmethod
    def get_search_fields(cls, model_name: str) -> List[str]:
        """Get search fields for model"""
        return cls.SEARCH_FIELDS.get(model_name, [])

    @classmethod
    def get_cache_key(cls, model_name: str, operation: str, **kwargs) -> str:
        """Generate cache key"""
        key_parts = [cls.CACHE_PREFIX, model_name.lower(), operation]
        if kwargs:
            key_parts.append(str(hash(frozenset(kwargs.items()))))
        return ":".join(key_parts)


# Django settings additions
MODEL_SETTINGS = {
    "MODEL_CACHE_TIMEOUT": 300,
    "MODEL_CACHE_PREFIX": "mosaic_model",
    "DEFAULT_PAGE_SIZE": 20,
    "MAX_PAGE_SIZE": 100,
    "BULK_CREATE_BATCH_SIZE": 100,
}
