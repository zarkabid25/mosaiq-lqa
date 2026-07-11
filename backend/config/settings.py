import os
from datetime import timedelta
from pathlib import Path
from typing import Any

import environ

env = environ.Env()
environ.Env.read_env(".env")


BASE_DIR = Path(__file__).resolve().parent.parent


DEBUG = env.bool("DEBUG")

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")

# Frontend URL for user invitations and password reset
FRONTEND_URL = env.str("FRONTEND_URL")
VENDOR_FRONTEND_URL = env.str(
    "VENDOR_FRONTEND_URL",
    default="https://mosaiq-lqa-vendor.argosmultilingual.com",
)

# Secret key
SECRET_KEY = env.str("SECRET_KEY")

# Root URL Configuration
ROOT_URLCONF = "config.urls"

# Application definition
INSTALLED_APPS = [
    # Django apps
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third Party apps
    "rest_framework",
    "django_filters",
    "rest_framework_simplejwt.token_blacklist",
    "drf_yasg",
    "django_celery_results",
    "django_celery_beat",
    "corsheaders",
    # Project apps
    "apps.users",
    "apps.projects",
    "apps.jobs",
    "apps.documents",
    "apps.languages",
    "apps.clients",
    "apps.ai_providers",
    "apps.authentication",
    "apps.term_base",
    "apps.style_guide",
    "apps.translation_memory",
    "apps.quality",
    "apps.common",
    "apps.lqa",
    "apps.vendors",
    "apps.mqm_audible_apis",
    "apps.mqm_editor",
    "apps.contentquo",
    "apps.taxonomy",
    "apps.s3_ingest",
    "apps.audible_s3",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database configuration
DATABASES: dict[str, dict[str, Any]] = {"default": env.db("DATABASE_URL")}

# CONN_MAX_AGE=0: Celery workers run long tasks (hours) with DB idle between steps.
# Persistent connections go stale and get dropped by the server (SSL EOF). Using 0
# means each DB operation gets a fresh connection — safe for long-running workers.
DATABASES["default"]["CONN_MAX_AGE"] = 0
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True  # Verify connection health before reuse
DATABASES["default"]["OPTIONS"] = {
    "connect_timeout": 10,
    "keepalives": 1,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 5,
}

# Redis Configuration
REDIS_URL: str = env.str("CACHE_URL")

# Cache Configuration
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        },
    }
}

REDIS_HOST = env.str("REDIS_HOST")
REDIS_PORT = env.int("REDIS_PORT")
REDIS_DB = env.int("REDIS_DB")

# Rest Framework Configuration
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.mqm_audible_apis.authentication.ApiKeyAuthentication",
        "apps.authentication.authentication.DualUserJWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "rest_framework.schemas.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.standard.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.common.exceptions.handlers.custom_exception_handler",
}

# Swagger Settings
SWAGGER_SETTINGS = {
    "USE_SESSION_AUTH": False,
    "SECURITY_DEFINITIONS": {
        "Bearer": {"type": "apiKey", "name": "Authorization", "in": "header"}
    },
    "SECURITY_REQUIREMENTS": [{"Bearer": []}],
    "JSON_EDITOR": True,
    "SHOW_REQUEST_HEADERS": True,
    "DOC_EXPANSION": "list",
    "DEEP_LINKING": True,
    "OPERATIONS_SORTER": "alpha",
    "TAGS_SORTER": "alpha",
    "DEFAULT_MODEL_RENDERING": "model",
    "DEFAULT_MODEL_DEPTH": 3,
    "VALIDATOR_URL": None,
    "SHOW_COMMON_EXTENSIONS": True,
    "DISPLAY_OPERATION_ID": True,
    "PERSIST_AUTH": True,
    "REFETCH_SCHEMA_WITH_AUTH": True,
    "REFETCH_ON_LOGOUT": True,
    "FETCH_SCHEMA_WITH_QUERY": True,
    "SUPPORTED_SUBMIT_METHODS": [
        "get",
        "post",
        "put",
        "delete",
        "patch",
        "head",
        "options",
        "trace",
    ],
}

# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATIC_ROOT = os.path.join(BASE_DIR, "staticfiles")
STATICFILES_DIRS = [os.path.join(BASE_DIR, "static")]

# Media files
MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")

# S3 ingest (apps.s3_ingest). boto3 reads AWS_ACCESS_KEY_ID /
# AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN directly from the environment,
# or finds an instance role at runtime. Only AWS_S3_ENDPOINT_URL needs to
# be set explicitly (LocalStack locally; unset on staging/prod).
AWS_REGION = env.str("AWS_REGION", default="us-east-1")
AWS_S3_ENDPOINT_URL = env.str("AWS_S3_ENDPOINT_URL", default="") or None
S3_INGEST_ENABLED = env.bool("S3_INGEST_ENABLED", default=False)
S3_INGEST_MAX_LIST_RESULTS = env.int("S3_INGEST_MAX_LIST_RESULTS", default=1000)
S3_INGEST_MAX_FILE_SIZE_MB = env.int("S3_INGEST_MAX_FILE_SIZE_MB", default=200)

# ── Audible S3 transport API (apps.audible_s3) ───────────────────────
# MosAIQ-owned S3 surface for the Audible exchange. All AWS auth happens
# inside MosAIQ; the consumer never sees credentials. Dedicated AUDIBLE_AWS_*
# base creds (separate from the AWS_* vars s3_ingest uses) so the two apps
# stay independent. See backend/docs/superpowers/specs/2026-05-30-audible-s3-
# integration-design.md.
AUDIBLE_S3_ENABLED = env.bool("AUDIBLE_S3_ENABLED", default=False)
# "direct" = use base creds straight (works against the test bucket today).
# "assume_role" = base creds -> sts:AssumeRole -> refreshable temp creds (prod).
AUDIBLE_S3_AUTH_MODE = env.str("AUDIBLE_S3_AUTH_MODE", default="direct")
# Region + base creds default to the shared AWS_* env (no AUDIBLE_AWS_* copy
# needed); set the AUDIBLE_AWS_* overrides only when the two apps must diverge
# (e.g. prod, where audible uses a different account + assume_role).
AUDIBLE_AWS_REGION = env.str("AUDIBLE_AWS_REGION", default=AWS_REGION)
AUDIBLE_AWS_BUCKET = env.str("AUDIBLE_AWS_BUCKET", default="")
AUDIBLE_AWS_INBOUND_PREFIX = env.str("AUDIBLE_AWS_INBOUND_PREFIX", default="audible-to-argos/")
AUDIBLE_AWS_OUTBOUND_PREFIX = env.str("AUDIBLE_AWS_OUTBOUND_PREFIX", default="argos-to-audible/")
# Used only when AUDIBLE_S3_AUTH_MODE == "assume_role".
AUDIBLE_AWS_ROLE_ARN = env.str("AUDIBLE_AWS_ROLE_ARN", default="")
AUDIBLE_AWS_SESSION_NAME = env.str("AUDIBLE_AWS_SESSION_NAME", default="argos-audible")
AUDIBLE_AWS_EXTERNAL_ID = env.str("AUDIBLE_AWS_EXTERNAL_ID", default="")
# SSE-KMS key for outbound PutObject (must be in the bucket's region).
AUDIBLE_AWS_BUCKET_KMS_KEY_ARN = env.str("AUDIBLE_AWS_BUCKET_KMS_KEY_ARN", default="")
# Base IAM creds (direct mode, and the source identity for assume_role).
# Left blank by default — the provider then falls back to boto3's ambient
# credential chain (the same AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY already
# in the env), so no AUDIBLE_AWS_* credentials are required.
AUDIBLE_AWS_ACCESS_KEY_ID = env.str("AUDIBLE_AWS_ACCESS_KEY_ID", default="")
AUDIBLE_AWS_SECRET_ACCESS_KEY = env.str("AUDIBLE_AWS_SECRET_ACCESS_KEY", default="")
# Optional LocalStack/moto endpoint for local testing.
AUDIBLE_AWS_ENDPOINT_URL = env.str("AUDIBLE_AWS_ENDPOINT_URL", default="") or None
AUDIBLE_S3_MAX_FILE_SIZE_MB = env.int("AUDIBLE_S3_MAX_FILE_SIZE_MB", default=200)
# OQ-8: confirm final .xlsx output naming before go-live.
AUDIBLE_S3_OUTPUT_ERRORS_SUFFIX = env.str("AUDIBLE_S3_OUTPUT_ERRORS_SUFFIX", default="_errors.xlsx")
AUDIBLE_S3_OUTPUT_SURVEY_SUFFIX = env.str("AUDIBLE_S3_OUTPUT_SURVEY_SUFFIX", default="_survey.xlsx")

# Default primary key field type
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Simple JWT Configuration
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=env.int("ACCESS_TOKEN_LIFETIME", default=15)
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=env.int("REFRESH_TOKEN_LIFETIME", default=30)
    ),
    "SLIDING_TOKEN_LIFETIME": timedelta(
        minutes=env.int("SLIDING_TOKEN_LIFETIME", default=5)
    ),
    "ROTATE_REFRESH_TOKENS": env.bool("ROTATE_REFRESH_TOKENS", default=True),
    "BLACKLIST_AFTER_ROTATION": env.bool("BLACKLIST_AFTER_ROTATION", default=True),
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
    "TOKEN_TYPE_CLAIM": "token_type",
    "TOKEN_OBTAIN_SERIALIZER": "apps.authentication.serializers.CustomTokenObtainPairSerializer",
    "AUTH_COOKIE": "refresh_token",
    "AUTH_COOKIE_SECURE": True,
    "AUTH_COOKIE_HTTP_ONLY": True,
    "AUTH_COOKIE_PATH": "/api/token/refresh/",
    "AUTH_COOKIE_SAMESITE": "None",
}

REFRESH_TOKEN_PATH = SIMPLE_JWT["AUTH_COOKIE_PATH"]
# Microsoft Azure AD (Entra ID) OAuth settings
AZURE_AD_TENANT_ID = env.str("AZURE_AD_TENANT_ID", default="")
AZURE_AD_CLIENT_ID = env.str("AZURE_AD_CLIENT_ID", default="")
AZURE_AD_CLIENT_SECRET = env.str("AZURE_AD_CLIENT_SECRET", default="")
AZURE_AD_AUTHORITY = (
    f"https://login.microsoftonline.com/{AZURE_AD_TENANT_ID}"
    if AZURE_AD_TENANT_ID
    else ""
)
AZURE_AD_SCOPES = ["User.Read", "openid", "email", "profile"]
AZURE_AD_REDIRECT_URI = env.str(
    "AZURE_AD_REDIRECT_URI",
    default="https://app.argosmultilingual.com/auth/callback",
)

# CORS Configuration
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOWED_ORIGINS = [
    "https://06f297b513a5.ngrok-free.app",
    "https://scabbed-wafer-smoking.ngrok-free.dev",
    "https://moisaq-vendor-6tf5.vercel.app",
    "https://mosaiq-lqa-vendor.argosmultilingual.com",
    "https://your-frontend-domain.com",
    "http://localhost:3000",
    "http://localhost:3001",
]
CORS_ALLOW_CREDENTIALS = True

CORS_ALLOW_HEADERS = [
    "authorization",
    "content-type",
    "content-type",
    "authorization",
    "ngrok-skip-browser-warning",
    "x-csrftoken",
    "accept",
    "origin",
]

CORS_ALLOW_METHODS = [
    "DELETE",
    "GET",
    "OPTION",
    "PATCH",
    "POST",
    "PUT",
]

# Custom user model
AUTH_USER_MODEL = "users.CustomUser"


# Celery Configuration
CELERY_BROKER_URL = env.str("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = env.str("CELERY_RESULT_BACKEND", default=REDIS_URL)
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 2 * 60 * 60  # 2 hours (37k segments can take ~15-30 min)

CELERY_WORKER_PREFETCH_MULTIPLIER = 1  # 1 = fair scheduling, don't hoard tasks
CELERY_WORKER_CONCURRENCY = 4          # 4 threads: 4 jobs run in parallel, each with async inside
CELERY_TASK_ACKS_LATE = True           # Acknowledge only after task completes (safe on crash)
CELERY_WORKER_DISABLE_RATE_LIMITS = True
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_WORKER_DIRECT = False

# Threads pool: no forking → no SSL/SMTP issues, asyncio.run() works perfectly in each thread
CELERY_WORKER_POOL = "threads"

# Increase limits — large files (200-400 MB) can take hours
CELERY_TASK_TIME_LIMIT = 6 * 60 * 60       # 6 hour hard limit
CELERY_TASK_SOFT_TIME_LIMIT = 5 * 60 * 60  # 5 hour soft limit → graceful pause/checkpoint

# Route AI-heavy tasks to dedicated "ai" queue; light tasks to "default"
CELERY_TASK_ROUTES = {
    "apps.lqa.tasks.ai_processing_task":         {"queue": "ai"},
    "apps.lqa.tasks.extract_file_headers_task":  {"queue": "default"},
    "apps.lqa.tasks.send_job_assignment_email":  {"queue": "default"},
    "apps.jobs.tasks.run_term_base_matching":     {"queue": "default"},
    "apps.jobs.tasks.cleanup_old_deleted_records": {"queue": "default"},
    "apps.contentquo.tasks.deliver_review_event": {"queue": "default"},
}

# Celery Beat Configuration
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

# AI Provider API Keys
GEMINI_API_KEY = env.str("GEMINI_API_KEY", default="")
GEMINI_MODEL = env.str("GEMINI_MODEL", default="gemini-3.1-flash-lite-preview")
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
GEMINI_DEFAULT_TIMEOUT = 300  # 5 minutes timeout for large content
GEMINI_MAX_RETRIES = env.int("GEMINI_MAX_RETRIES", default=5)
GEMINI_MAX_DELAY = env.int("GEMINI_MAX_DELAY", default=60)

# OpenAI API Configuration
OPENAI_API_KEY = env.str("OPENAI_API_KEY", default="")
OPENAI_MAX_RETRIES = env.int("OPENAI_MAX_RETRIES", default=5)
OPENAI_MAX_DELAY = env.int("OPENAI_MAX_DELAY", default=60)

# AWS Bedrock — bearer-token auth, decoupled from our own AWS_* / S3 creds.
# Bearer token is the *only* credential needed (no access/secret keys, no SigV4).
# Region is part of the endpoint address (bedrock-runtime.{region}.amazonaws.com).
# Source these from deploy secrets — NEVER commit the actual token.
AWS_BEARER_TOKEN_BEDROCK = env.str("AWS_BEARER_TOKEN_BEDROCK", default="")
BEDROCK_REGION = env.str("BEDROCK_REGION", default="us-east-1")
BEDROCK_MODEL_ID = env.str(
    "BEDROCK_MODEL_ID",
    default="us.anthropic.claude-3-5-haiku-20241022-v1:0",
)
BEDROCK_MAX_RETRIES = env.int("BEDROCK_MAX_RETRIES", default=3)
BEDROCK_DEFAULT_TIMEOUT = env.int("BEDROCK_DEFAULT_TIMEOUT", default=120)
EMAIL_BACKEND = "apps.common.email_backend.CustomSMTPEmailBackend"
EMAIL_HOST = env.str("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env.str("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env.str("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_SSL = False  # Disable SSL, use TLS instead
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
DEFAULT_FROM_EMAIL = env.str("DEFAULT_FROM_EMAIL", default="noreply@mosaiq.com")

# SSO for Microsoft
CLIENT_ID = env.str("AZURE_AD_CLIENT_ID", default="")
CLIENT_SECRET = env.str("AZURE_AD_CLIENT_SECRET", default="")
TENANT_ID = env.str("AZURE_AD_TENANT_ID", default="")
REDIRECT_URI = env("AZURE_AD_REDIRECT_URI", default="http://localhost:8000/auth/callback")
SCOPE = "openid profile email offline_access"
RESPONSE_TYPE = "code"
RESPONSE_MODE = "query"
ALLOWED_DOMAINS = env.list("ALLOWED_DOMAINS", default=[])
ENCRYPTION_KEY = env.str("ENCRYPTION_KEY")

# ── Pricing & Cost Estimation Config ─────────────────────────────────

# How often to fetch latest model pricing from LiteLLM (in minutes)
# Change this value and re-run: python manage.py setup_pricing_task
PRICING_UPDATE_INTERVAL_MINUTES = 1440  # 1440 = 24 hours, 120 = 2 hours, 2 = 2 minutes

# LiteLLM pricing data source URL
LITELLM_PRICING_URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"

# Cost estimation limits
COST_ESTIMATE_MAX_FILES = 10           # Max files per cost-estimate request
COST_ESTIMATE_MAX_FILE_SIZE_MB = 1024  # Max size per file in MB (1 GB)

# ── External API (HMAC-signed requests from external consumers) ──────
# Acceptable clock skew (seconds) between client and server timestamps
# in `X-Timestamp`. Outside this window the signature is rejected with 401.
EXTERNAL_API_HMAC_SKEW_SECONDS = env.int("EXTERNAL_API_HMAC_SKEW_SECONDS", default=300)

# ── MQM Audible outbound integration ────────────────────────────────
# Fires Celery-async lifecycle notifications to the MQM Audible partner API
# (project / job create+update+delete). Kill switch defaults OFF so the
# app can ship without the partner being ready. Tasks also self-gate on
# project_type == "mqm_books" so non-MQM projects are never notified.
MQM_AUDIBLE_INTEGRATION_ENABLED = env.bool("MQM_AUDIBLE_INTEGRATION_ENABLED", default=False)
# Partner endpoint root. Required when the integration is enabled — never
# default to a real URL here (ngrok/staging/prod is environment-specific
# and shouldn't leak into source). Set in each environment's .env.
MQM_AUDIBLE_BASE_URL = env.str("MQM_AUDIBLE_BASE_URL", default="")
MQM_AUDIBLE_API_KEY = env.str("MQM_AUDIBLE_API_KEY", default="")
MQM_AUDIBLE_TIMEOUT_SECONDS = env.int("MQM_AUDIBLE_TIMEOUT_SECONDS", default=10)

# ── MAH-v1 signing scheme (MosAIQ ↔ MQM Audible HMAC) ───────────────
# HKDF-SHA256 derived per-request key + HMAC-SHA256 over a canonical
# request, with nonce-based replay protection. See
# apps/mqm_audible_apis/MAH_V1_SPEC.md for the full spec.
MAH_V1_SKEW_SECONDS = env.int("MAH_V1_SKEW_SECONDS", default=300)
MAH_V1_NONCE_TTL_SECONDS = env.int("MAH_V1_NONCE_TTL_SECONDS", default=600)

# Credentials WE use to sign outbound calls to the partner. The partner
# issues these to us; we store them as env vars. Empty defaults mean
# "fall back to legacy Bearer auth" — handy during the transition.
MQM_AUDIBLE_OUTBOUND_KEY_ID = env.str("MQM_AUDIBLE_OUTBOUND_KEY_ID", default="")
MQM_AUDIBLE_OUTBOUND_SECRET_B64 = env.str("MQM_AUDIBLE_OUTBOUND_SECRET_B64", default="")

# ── Logging ──────────────────────────────────────────────────────────

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name} {module}.{funcName}:{lineno} — {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
        "simple": {
            "format": "[{asctime}] {levelname} — {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "simple",
        },
        "pricing_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "pricing.log"),
            "maxBytes": 5 * 1024 * 1024,  # 5 MB
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
        "cost_estimation_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "cost_estimation.log"),
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
        "celery_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "celery.log"),
            "maxBytes": 10 * 1024 * 1024,  # 10 MB
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
        "file_parsing_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "file_parsing.log"),
            "maxBytes": 5 * 1024 * 1024,  # 5 MB
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
        "tm_suppression_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "tm_suppression.log"),
            "maxBytes": 5 * 1024 * 1024,  # 5 MB
            "backupCount": 5,
            "formatter": "simple",
            "encoding": "utf-8",
        },
        "external_api_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "external_api_access.log"),
            "maxBytes": 10 * 1024 * 1024,  # 10 MB
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
    },
    "loggers": {
        "apps.ai_providers.services.pricing_service": {
            "handlers": ["console", "pricing_file"],
            "level": "INFO",
            "propagate": False,
        },
        "apps.ai_providers.tasks": {
            "handlers": ["console", "pricing_file", "celery_file"],
            "level": "INFO",
            "propagate": False,
        },
        "apps.lqa.services.cost_estimation_service": {
            "handlers": ["console", "cost_estimation_file"],
            "level": "INFO",
            "propagate": False,
        },
        # TB matching pipeline: service + Celery task share the same log
        # file so empty/malformed glossaries and skipped matches are
        # immediately diagnosable without needing DB access.
        "apps.jobs.services.term_base_matching_service": {
            "handlers": ["console", "file_parsing_file"],
            "level": "INFO",
            "propagate": False,
        },
        "apps.jobs.tasks": {
            "handlers": ["console", "file_parsing_file", "celery_file"],
            "level": "INFO",
            "propagate": False,
        },
        # v2 bulk file upload pipeline: service orchestration + generic
        # parser + shared validator/helpers all land in file_parsing.log so
        # corrupt-file rejections, accepted uploads, and batch summaries are
        # diagnosable without tailing the console.
        "apps.lqa.services.file_parser_service_v2": {
            "handlers": ["console", "file_parsing_file"],
            "level": "INFO",
            "propagate": False,
        },
        "apps.lqa.processors.v2": {
            "handlers": ["console", "file_parsing_file"],
            "level": "INFO",
            "propagate": False,
        },
        # Per-job TM suppression report. Lives in its own file so the
        # before/after error counts and per-segment rescue detail are easy
        # to scan without grepping through celery.log.
        "apps.translation_memory.report": {
            "handlers": ["tm_suppression_file"],
            "level": "INFO",
            "propagate": False,
        },
        # External API (HMAC) auth + access logging. One file per consumer is
        # overkill for v1 — single shared file, key_id is in every line.
        "apps.mqm_audible_apis.access": {
            "handlers": ["console", "external_api_file"],
            "level": "INFO",
            "propagate": False,
        },
    },
    # Root logger — catches everything not configured above. Critically,
    # this picks up Celery's own framework logs (``celery.worker``,
    # ``celery.app.trace``, redis connection messages, mingle/ready,
    # task received/succeeded, etc.) once we've told Celery to skip its
    # built-in hijack. Without this, those messages would be silently
    # dropped because Python's default root handler is WARNING+stderr.
    "root": {
        "handlers": ["console", "celery_file"],
        "level": "INFO",
    },
}
