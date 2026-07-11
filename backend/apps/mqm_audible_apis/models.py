from django.contrib.auth import get_user_model
from django.db import models

from apps.clients.models import Client
from apps.common.cipher import decrypt_string, encrypt_string

User = get_user_model()


class Scopes:
    """
    Canonical list of scope strings carried by an ApiKey.

    Format: "<resource>:<action>". Keep flat — no nesting, no wildcards.
    Add new scopes here as new endpoints are exposed externally.
    """

    CLIENTS_READ = "clients:read"
    PROJECTS_READ = "projects:read"
    PROJECTS_WRITE = "projects:write"
    JOBS_READ = "jobs:read"
    LQA_READ = "lqa:read"
    CONTENTQUO_READ = "contentquo:read"
    CONTENTQUO_WRITE = "contentquo:write"

    ALL = (
        CLIENTS_READ,
        PROJECTS_READ,
        PROJECTS_WRITE,
        JOBS_READ,
        LQA_READ,
        CONTENTQUO_READ,
        CONTENTQUO_WRITE,
    )


class ApiKey(models.Model):
    """
    Credential issued to an external consumer.

    Identified publicly by `key_id` (sent in `X-API-Key`).
    Authenticated via HMAC-SHA256 signature in `X-Signature` computed with
    the decrypted secret. Mirrors the encrypted-credential pattern used by
    `AIProvider.encrypted_api_key` (see apps/ai_providers/models.py +
    apps/common/cipher.py).

    Tenancy model — three flavors of key, in increasing breadth:

      1. **Legacy / single-client** — only `client` FK is set. Key sees one
         specific client. (Original v1 model; preserved for backwards
         compatibility with keys issued before the partner-key refactor.)

      2. **Allow-list** — `clients` M2M holds an explicit list of clients.
         Key sees only those. New clients added via Django admin or by
         re-running the management command.

      3. **Wildcard** — `is_wildcard=True`. Key sees every Client in the
         system, including ones created in the future. Best for peer/partner
         systems that need to track the whole platform.

    Pick at issuance time. Use `accessible_client_ids()` / `permits(id)` to
    query — never read `client_id` directly from the model.
    """

    key_id = models.CharField(
        max_length=64,
        unique=True,
        db_index=True,
        help_text="Public identifier sent in the X-API-Key header. e.g. mqlqa_live_a8f3k2j9.",
    )
    encrypted_secret = models.TextField(
        help_text="Fernet-encrypted shared secret. Decrypted at auth time only.",
    )

    # Tenancy: pick exactly one of the three modes — single FK, M2M list, or wildcard.
    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name="api_keys",
        null=True,
        blank=True,
        help_text="LEGACY single-client mode. New keys should use `clients` (allow-list) or `is_wildcard`.",
    )
    clients = models.ManyToManyField(
        Client,
        related_name="allow_listed_api_keys",
        blank=True,
        help_text="Allow-list mode. Key sees these clients only.",
    )
    is_wildcard = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Wildcard mode. Key sees ALL clients including future ones. Use sparingly — compromise = full exposure.",
    )

    label = models.CharField(
        max_length=120,
        blank=True,
        help_text="Human-readable label for the key (e.g. 'external-project-prod').",
    )
    description = models.TextField(
        blank=True,
        default="",
        help_text="Optional free-text description (shown in the Access Token admin UI).",
    )
    scopes = models.JSONField(
        default=list,
        help_text="List of scope strings, e.g. ['projects:read','projects:write'].",
    )
    rate_limit_per_minute = models.PositiveIntegerField(
        default=60,
        help_text="Per-key rate cap. Cached counter in Redis.",
    )

    is_active = models.BooleanField(default=True, db_index=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_api_keys",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "external_api_keys"
        ordering = ["-created_at"]
        verbose_name = "API Key"
        verbose_name_plural = "API Keys"

    def __str__(self) -> str:
        if self.is_wildcard:
            scope_desc = "wildcard"
        elif self.client_id:
            scope_desc = f"client={self.client_id}"
        else:
            scope_desc = "allow-list"
        return f"{self.key_id} [{scope_desc}]"

    @property
    def secret(self) -> str | None:
        if self.encrypted_secret:
            try:
                return decrypt_string(self.encrypted_secret)
            except Exception:
                return None
        return None

    def set_secret(self, plaintext: str) -> None:
        self.encrypted_secret = encrypt_string(plaintext)

    def has_scope(self, scope: str) -> bool:
        return scope in (self.scopes or [])

    # ── Tenancy helpers ──────────────────────────────────────────────
    #
    # All callers MUST use these instead of reading `client_id` / `clients`
    # directly. The three tenancy modes look identical to the caller.

    def accessible_client_ids(self) -> set[int] | None:
        """
        Returns the set of client_ids this key is permitted to act on.

        Returns None for wildcard keys (meaning "all clients" — caller should
        treat as unbounded). Returns an empty set for a misconfigured key
        (no FK, empty M2M, not wildcard) — caller should reject the request.
        """
        if self.is_wildcard:
            return None
        ids: set[int] = set()
        if self.client_id:
            ids.add(self.client_id)
        # `clients` is M2M; this query runs once per request, fine for our
        # expected key counts (low hundreds).
        ids.update(self.clients.values_list("id", flat=True))
        return ids

    def permits(self, client_id: int | None) -> bool:
        """
        True iff this key is allowed to act on the given client_id.

        Wildcard keys permit any non-None id. Other keys check the explicit
        allow-list / FK. Passing `None` always returns False — the caller
        must always know which tenant the request is for.
        """
        if client_id is None:
            return False
        accessible = self.accessible_client_ids()
        if accessible is None:  # wildcard
            return True
        return int(client_id) in accessible

    def is_misconfigured(self) -> bool:
        """No tenancy mode set — key would either match nothing or break the auth flow."""
        return not self.is_wildcard and not self.client_id and not self.clients.exists()


class HmacNonce(models.Model):
    """Per-(key_id, nonce) row that prevents replay attacks for the MAH-v1
    auth scheme.

    Inserted at signature-verification time with ``expires_at = now() +
    MAH_V1_NONCE_TTL_SECONDS`` (default 600s, twice the skew window).

    A UNIQUE constraint on ``(key_id, nonce)`` makes the insert itself the
    replay check: if the INSERT fails with IntegrityError, the nonce was
    already seen → replay → reject. This collapses check-then-record into
    one atomic op, immune to concurrent races (see
    ``services.claim_nonce_v1``).

    Cleanup is **NOT** done per-request — that doesn't scale. Run
    ``services.cleanup_expired_nonces()`` on a schedule (Celery beat,
    daily or per-minute is fine).
    """

    key_id = models.CharField(max_length=64)
    nonce = models.CharField(max_length=64)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "mqm_audible_hmac_nonces"
        unique_together = [("key_id", "nonce")]
        indexes = [models.Index(fields=["expires_at"])]
        verbose_name = "MAH-v1 nonce"
        verbose_name_plural = "MAH-v1 nonces"

    def __str__(self) -> str:
        return f"nonce(key_id={self.key_id}, nonce={self.nonce[:8]}…)"
