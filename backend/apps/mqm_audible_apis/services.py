import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone

from django.conf import settings

from apps.clients.models import Client
from apps.mqm_audible_apis.models import ApiKey


KEY_ID_PREFIX = "mqlqa_live_"
KEY_ID_RANDOM_BYTES = 6   # → 12 hex chars
SECRET_BYTES = 32         # → 44-char standard-base64 string; MAH-v1 master key


@dataclass
class IssuedCredentials:
    key_id: str
    secret: str
    scopes: list[str]
    rate_limit_per_minute: int
    label: str
    is_wildcard: bool = False
    legacy_client_id: int | None = None
    allow_list_client_ids: list[int] | None = None


def generate_key_id() -> str:
    return KEY_ID_PREFIX + secrets.token_hex(KEY_ID_RANDOM_BYTES)


def generate_secret() -> str:
    """Generate a MAH-v1-compatible master secret.

    32 random bytes, **standard** base64-encoded (NOT urlsafe). Standard
    base64 uses ``+`` and ``/``; urlsafe uses ``-`` and ``_``. Mixing the
    two corrupts decoding silently, so we pick one form globally and stick
    with it. Both Python's ``base64.b64decode`` and Node's
    ``Buffer.from(s, 'base64')`` consume this form identically.
    """
    import base64 as _b64
    return _b64.b64encode(secrets.token_bytes(SECRET_BYTES)).decode("ascii")


def issue_api_key(
    *,
    client: Client | None = None,
    clients: list[Client] | None = None,
    is_wildcard: bool = False,
    scopes: list[str],
    rate_limit_per_minute: int = 60,
    label: str = "",
    created_by=None,
) -> IssuedCredentials:
    """
    Mint a new ApiKey. Pass exactly one tenancy mode:

        client=<Client>          → legacy single-client (back-compat)
        clients=[<Client>, ...]  → allow-list
        is_wildcard=True         → sees all clients

    Returns the plaintext secret in IssuedCredentials; the caller surfaces
    it to the operator exactly once. DB stores Fernet ciphertext only.
    """
    modes_set = sum([bool(client), bool(clients), bool(is_wildcard)])
    if modes_set != 1:
        raise ValueError(
            "issue_api_key requires exactly one of: client, clients, is_wildcard."
        )

    key_id = generate_key_id()
    secret = generate_secret()

    api_key = ApiKey(
        key_id=key_id,
        client=client,
        is_wildcard=is_wildcard,
        label=label,
        scopes=list(scopes),
        rate_limit_per_minute=rate_limit_per_minute,
        created_by=created_by,
    )
    api_key.set_secret(secret)
    api_key.save()

    if clients:
        api_key.clients.set(clients)

    return IssuedCredentials(
        key_id=key_id,
        secret=secret,
        scopes=list(scopes),
        rate_limit_per_minute=rate_limit_per_minute,
        label=label,
        is_wildcard=is_wildcard,
        legacy_client_id=client.id if client else None,
        allow_list_client_ids=[c.id for c in clients] if clients else None,
    )


def build_string_to_sign(method: str, full_path: str, timestamp: str, body_bytes: bytes) -> str:
    """
    Canonical string-to-sign. Wire format MUST stay identical between client
    and server — any change here is a breaking change for every consumer.

        {METHOD_UPPER}\\n{full_path_with_querystring}\\n{timestamp}\\n{sha256_hex(body)}
    """
    body_hash = hashlib.sha256(body_bytes or b"").hexdigest()
    return f"{method.upper()}\n{full_path}\n{timestamp}\n{body_hash}"


def compute_signature(secret: str, string_to_sign: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_signature(secret: str, string_to_sign: str, provided_signature: str) -> bool:
    expected = compute_signature(secret, string_to_sign)
    return hmac.compare_digest(expected, provided_signature)


def parse_iso_timestamp(ts: str) -> datetime | None:
    """
    Accept either trailing 'Z' or '+00:00'. Returns timezone-aware UTC datetime.
    """
    if not ts:
        return None
    candidate = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def timestamp_within_skew(ts: datetime, *, now: datetime | None = None, skew_seconds: int | None = None) -> bool:
    if skew_seconds is None:
        skew_seconds = getattr(settings, "EXTERNAL_API_HMAC_SKEW_SECONDS", 300)
    now = now or datetime.now(timezone.utc)
    return abs((now - ts).total_seconds()) <= skew_seconds


# =========================================================================== #
# MAH-v1 — MosAIQ ↔ MQM Audible HMAC scheme                                   #
# =========================================================================== #
#
# Wire-compatible with the partner's Node.js implementation. Both sides MUST
# produce the same signature for the same canonical request — see test
# vectors in apps/mqm_audible_apis/MAH_V1_SPEC.md.
#
# Scheme:
#   1. Canonical request = 6 fields joined by \n:
#        mqm-audible-v1\n<METHOD>\n<PATH+QUERY>\n<TIMESTAMP>\n<NONCE>\n<sha256(body).hex()>
#   2. Derive per-request signing key via HKDF-SHA256 (RFC 5869):
#        salt = b"mqm-audible-v1"
#        info = f"{key_id}.{timestamp}.{nonce}".encode("utf-8")
#        length = 32 bytes
#   3. Signature = HMAC-SHA256(derived_key, canonical_request).hex().lower()
#
# Replay protection: timestamp ±MAH_V1_SKEW_SECONDS + per-(key, nonce)
# uniqueness check via HmacNonce table.

import base64

MAH_V1_VERSION = "mqm-audible-v1"
MAH_V1_HKDF_SALT = b"mqm-audible-v1"


def generate_nonce_v1() -> str:
    """16 random bytes, hex-encoded → 32 chars. Use for X-Nonce header."""
    return secrets.token_hex(16)


def build_canonical_request_v1(
    *,
    method: str,
    path: str,
    timestamp: str,
    nonce: str,
    body_bytes: bytes,
) -> str:
    """MAH-v1 canonical request — 6 fields joined by ``\\n``.

    ``path`` is the URL path including the query string, percent-encoded,
    leading slash, no scheme/host. ``timestamp`` is the Unix-epoch-second
    string sent in X-Timestamp.
    """
    body_hash = hashlib.sha256(body_bytes or b"").hexdigest()
    return (
        f"{MAH_V1_VERSION}\n"
        f"{method.upper()}\n"
        f"{path}\n"
        f"{timestamp}\n"
        f"{nonce}\n"
        f"{body_hash}"
    )


def derive_signing_key_v1(
    *,
    master_secret: bytes,
    key_id: str,
    timestamp: str,
    nonce: str,  # accepted for forward-compat but NOT used in info (see below)
) -> bytes:
    """HKDF-SHA256 (RFC 5869). Returns a 32-byte per-request signing key.

    Salt and info are deterministic so a different implementation
    (Node.js, Go, etc.) with the same inputs produces the same key.

    NOTE on info contents — verified against partner's Node.js implementation:
    info = ``f"{key_id}.{timestamp}"`` (NO nonce). The nonce IS still part of
    the signed canonical request (line 5 of 6), which provides per-request
    uniqueness — the derived key just doesn't depend on it. Cross-language
    test vectors in ``MAH_V1_SPEC.md`` confirm this is the wire-compatible
    shape.
    """
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=MAH_V1_HKDF_SALT,
        info=f"{key_id}.{timestamp}".encode("utf-8"),
    ).derive(master_secret)


def compute_signature_v1(
    *,
    master_secret: bytes,
    key_id: str,
    timestamp: str,
    nonce: str,
    method: str,
    path: str,
    body_bytes: bytes,
) -> str:
    """End-to-end MAH-v1 signature: HKDF derive then HMAC over canonical.

    Returns lowercase hex (64 chars). Goes in the X-Signature header.
    """
    derived = derive_signing_key_v1(
        master_secret=master_secret,
        key_id=key_id,
        timestamp=timestamp,
        nonce=nonce,
    )
    canonical = build_canonical_request_v1(
        method=method, path=path, timestamp=timestamp,
        nonce=nonce, body_bytes=body_bytes,
    )
    return hmac.new(derived, canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_signature_v1(
    *,
    master_secret: bytes,
    key_id: str,
    timestamp: str,
    nonce: str,
    method: str,
    path: str,
    body_bytes: bytes,
    provided_signature: str,
) -> bool:
    """Constant-time verification. Returns True iff the provided signature
    matches the one we compute from the same inputs."""
    expected = compute_signature_v1(
        master_secret=master_secret, key_id=key_id, timestamp=timestamp,
        nonce=nonce, method=method, path=path, body_bytes=body_bytes,
    )
    return hmac.compare_digest(expected, provided_signature)


def timestamp_within_skew_v1(
    timestamp_str: str,
    *,
    now_epoch: int | None = None,
    skew_seconds: int | None = None,
) -> bool:
    """MAH-v1 uses Unix epoch seconds (integer string), NOT ISO-8601.

    Returns True iff abs(now - ts) ≤ skew. Caller treats False as 401.
    """
    if skew_seconds is None:
        skew_seconds = getattr(settings, "MAH_V1_SKEW_SECONDS", 300)
    try:
        ts = int(timestamp_str)
    except (TypeError, ValueError):
        return False
    if now_epoch is None:
        now_epoch = int(datetime.now(timezone.utc).timestamp())
    return abs(now_epoch - ts) <= skew_seconds


def claim_nonce_v1(*, key_id: str, nonce: str, ttl_seconds: int | None = None) -> bool:
    """Atomic replay check. Returns True iff this is the first time we've
    seen (key_id, nonce). Returns False on UNIQUE-constraint violation,
    which means the nonce was already claimed → replay → caller must 401.

    The INSERT itself is the check — no SELECT-then-INSERT race window.
    """
    from datetime import timedelta
    from django.db import IntegrityError
    from django.utils import timezone as django_tz

    from apps.mqm_audible_apis.models import HmacNonce

    if ttl_seconds is None:
        ttl_seconds = getattr(settings, "MAH_V1_NONCE_TTL_SECONDS", 600)

    expires = django_tz.now() + timedelta(seconds=ttl_seconds)
    try:
        HmacNonce.objects.create(key_id=key_id, nonce=nonce, expires_at=expires)
        return True
    except IntegrityError:
        return False


def cleanup_expired_nonces_v1() -> int:
    """Delete all expired MAH-v1 nonces. Returns count deleted.

    Call from a scheduled task (Celery beat) — do NOT call from the
    per-request verification path; that would add a write to every
    authenticated call and not scale.
    """
    from django.utils import timezone as django_tz

    from apps.mqm_audible_apis.models import HmacNonce

    deleted, _ = HmacNonce.objects.filter(expires_at__lt=django_tz.now()).delete()
    return deleted


def decode_master_secret_v1(secret_b64: str) -> bytes:
    """Decode a base64-encoded master secret. Both sides store the master
    secret in base64 form (in their secret manager / env var) and decode
    once at use time. 32 bytes (256 bits) is the minimum recommended size.
    """
    return base64.b64decode(secret_b64)
