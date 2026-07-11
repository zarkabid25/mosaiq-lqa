"""Credential provider for the Audible S3 surface.

``AUDIBLE_S3_AUTH_MODE`` selects the strategy; the S3 wrappers underneath are
identical either way:

- ``direct``      — use the base IAM creds straight (works against the test
                    bucket today).
- ``assume_role`` — base creds → ``sts:AssumeRole`` → auto-refreshing temp
                    creds (the prod / AC4 path).

The provider is cached at module level **keyed by the settings that define it**
so a single assumed session is shared across requests (no per-request
AssumeRole → no STS throttling), while ``override_settings`` in tests still
yields a fresh provider. ``ensure_ready()`` forces credential resolution and
maps AssumeRole failures to a distinct ``AssumeRoleDenied`` error.
"""

from __future__ import annotations

import threading

from botocore.client import Config
from botocore.credentials import (
    AssumeRoleCredentialFetcher,
    DeferredRefreshableCredentials,
)
from botocore.exceptions import BotoCoreError, ClientError
from botocore.session import Session as BotocoreSession
from django.conf import settings

from apps.common.aws.exceptions import AssumeRoleDenied

DIRECT = "direct"
ASSUME_ROLE = "assume_role"


class RoleCredentialProvider:
    """Builds region-bound boto/botocore clients with the configured creds."""

    def __init__(self):
        self.mode = settings.AUDIBLE_S3_AUTH_MODE
        self.region = settings.AUDIBLE_AWS_REGION
        self.endpoint_url = settings.AUDIBLE_AWS_ENDPOINT_URL
        self._session = None  # lazily built + cached botocore session

    # --- session construction ----------------------------------------- #

    def _base_session(self) -> BotocoreSession:
        sess = BotocoreSession()
        ak = settings.AUDIBLE_AWS_ACCESS_KEY_ID
        sk = settings.AUDIBLE_AWS_SECRET_ACCESS_KEY
        if ak and sk:
            sess.set_credentials(access_key=ak, secret_key=sk)
        # else: leave creds unset so botocore resolves its ambient chain
        # (AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY in the env, or an instance
        # role) — the same credentials s3_ingest already uses.
        return sess

    def _client_creator(self, base: BotocoreSession):
        """A client factory that injects region/endpoint — used by the STS
        fetcher so AssumeRole hits the right region (and LocalStack in tests).
        """
        def create(service_name, **kw):
            kw.setdefault("region_name", self.region)
            if self.endpoint_url:
                kw.setdefault("endpoint_url", self.endpoint_url)
            return base.create_client(service_name, **kw)

        return create

    def _assume_role_session(self) -> BotocoreSession:
        base = self._base_session()
        extra_args = {"RoleSessionName": settings.AUDIBLE_AWS_SESSION_NAME}
        if settings.AUDIBLE_AWS_EXTERNAL_ID:
            extra_args["ExternalId"] = settings.AUDIBLE_AWS_EXTERNAL_ID

        fetcher = AssumeRoleCredentialFetcher(
            client_creator=self._client_creator(base),
            source_credentials=base.get_credentials(),
            role_arn=settings.AUDIBLE_AWS_ROLE_ARN,
            extra_args=extra_args,
        )
        creds = DeferredRefreshableCredentials(
            method="assume-role",
            refresh_using=fetcher.fetch_credentials,
        )
        sess = BotocoreSession()
        # No public setter for a Credentials object; this is the documented
        # botocore pattern for attaching refreshable creds to a session.
        sess._credentials = creds
        return sess

    def _session_cached(self) -> BotocoreSession:
        if self._session is None:
            self._session = (
                self._assume_role_session()
                if self.mode == ASSUME_ROLE
                else self._base_session()
            )
        return self._session

    # --- clients ------------------------------------------------------- #

    def _create_client(self, service: str):
        kwargs = {"region_name": self.region}
        if self.endpoint_url:
            kwargs["endpoint_url"] = self.endpoint_url
            if service == "s3":
                kwargs["config"] = Config(s3={"addressing_style": "path"})
        return self._session_cached().create_client(service, **kwargs)

    def s3_client(self):
        return self._create_client("s3")

    def sts_client(self):
        return self._create_client("sts")

    def kms_client(self):
        return self._create_client("kms")

    # --- readiness ----------------------------------------------------- #

    def ensure_ready(self) -> None:
        """Force credential resolution. In ``direct`` mode this is a no-op
        (static keys); in ``assume_role`` mode it triggers the AssumeRole and
        maps any failure to ``AssumeRoleDenied`` (so it's distinct from an S3
        access error).
        """
        try:
            self._session_cached().get_credentials().get_frozen_credentials()
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "") if getattr(exc, "response", None) else ""
            raise AssumeRoleDenied(
                f"AssumeRole failed ({code or 'unknown'}).",
                details={"code": code, "role_arn": settings.AUDIBLE_AWS_ROLE_ARN},
            ) from exc
        except BotoCoreError as exc:
            raise AssumeRoleDenied(f"AssumeRole failed: {exc}") from exc


# --- module-level cache (one provider per distinct config) ------------- #

_lock = threading.Lock()
_cache: dict = {}


def _cache_key():
    return (
        settings.AUDIBLE_S3_AUTH_MODE,
        settings.AUDIBLE_AWS_REGION,
        settings.AUDIBLE_AWS_ROLE_ARN,
        settings.AUDIBLE_AWS_ACCESS_KEY_ID,
        settings.AUDIBLE_AWS_ENDPOINT_URL,
    )


def get_provider() -> RoleCredentialProvider:
    key = _cache_key()
    prov = _cache.get(key)
    if prov is None:
        with _lock:
            prov = _cache.get(key)
            if prov is None:
                prov = RoleCredentialProvider()
                _cache[key] = prov
    return prov


def reset_providers() -> None:
    """Clear the cache (test helper / after a runtime config change)."""
    with _lock:
        _cache.clear()
