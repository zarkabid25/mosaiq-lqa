"""
Outbound callback signing + payload builders for ContentQuo.

M-LQA pushes ``review.completed`` / ``review.failed`` / ``review.stopped`` to
ContentQuo's ``callback_url``, signed with the **per-job** ``webhook_secret``
(the review's effective secret). The signature reuses the MAH-v1 primitives
from ``apps.mqm_audible_apis.services`` (HKDF-derived per-request key + HMAC
over a 6-field canonical request).

Verification recipe ContentQuo must implement (also in DESIGN §9.4):

    canonical = "MAH-v1\\n{METHOD}\\n{path}\\n{X-CQ-Timestamp}\\n{X-CQ-Nonce}\\n{sha256_hex(body)}"
    signing_key = HKDF-SHA256(webhook_secret, salt=<published>, info="contentquo-callback-v1.{timestamp}")
    expected = hex(HMAC-SHA256(signing_key, canonical))   # constant-time compare to X-CQ-Signature
"""
from __future__ import annotations

import time
import uuid as _uuid
from urllib.parse import urlparse

from apps.mqm_audible_apis.services import compute_signature_v1, verify_signature_v1

# Stable key_id woven into the HKDF info so ContentQuo can reproduce the
# derived key. Published in the integration guide.
CONTENTQUO_CALLBACK_KEY_ID = "contentquo-callback-v1"


def _path_and_query(url: str) -> str:
    parsed = urlparse(url)
    return parsed.path + (f"?{parsed.query}" if parsed.query else "")


def sign_callback(secret: str, *, method: str, url: str, body_bytes: bytes,
                  timestamp: str | None = None, nonce: str | None = None) -> dict:
    """Return the signed ``X-CQ-*`` headers for an outbound callback POST."""
    ts = timestamp or str(int(time.time()))
    nc = nonce or _uuid.uuid4().hex
    signature = compute_signature_v1(
        master_secret=(secret or "").encode("utf-8"),
        key_id=CONTENTQUO_CALLBACK_KEY_ID,
        timestamp=ts,
        nonce=nc,
        method=method,
        path=_path_and_query(url),
        body_bytes=body_bytes,
    )
    return {
        "X-CQ-Key-Id": CONTENTQUO_CALLBACK_KEY_ID,
        "X-CQ-Timestamp": ts,
        "X-CQ-Nonce": nc,
        "X-CQ-Signature": signature,
        "Content-Type": "application/json",
    }


def verify_callback(secret: str, *, method: str, url: str, body_bytes: bytes, headers: dict) -> bool:
    """Recompute and constant-time compare. Mirrors what ContentQuo implements."""
    try:
        return verify_signature_v1(
            master_secret=(secret or "").encode("utf-8"),
            key_id=headers.get("X-CQ-Key-Id", CONTENTQUO_CALLBACK_KEY_ID),
            timestamp=headers["X-CQ-Timestamp"],
            nonce=headers["X-CQ-Nonce"],
            method=method,
            path=_path_and_query(url),
            body_bytes=body_bytes,
            provided_signature=headers["X-CQ-Signature"],
        )
    except KeyError:
        return False


def _iso(dt):
    return dt.isoformat() if dt else None


def build_event_payload(review, event_type: str) -> dict:
    """Build the callback body for an event (DESIGN §7.6). ``finished_at`` is
    ``review.terminal_at`` (ISO-8601). All ids are strings."""
    payload = {"event": event_type, "job_id": review.uuid, "finished_at": _iso(review.terminal_at)}
    if event_type == "review.completed":
        payload["status"] = "completed"
        payload["output_file_id"] = review.output_file.uuid if review.output_file else None
    elif event_type == "review.failed":
        payload["status"] = review.last_status or "failed"
        payload["error"] = {"code": "REVIEW_FAILED", "message": "The LQA review failed."}
    else:  # review.stopped
        payload["status"] = review.last_status or "cancelled"
    return payload
