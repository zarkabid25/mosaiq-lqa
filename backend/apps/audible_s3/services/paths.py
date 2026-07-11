"""Prefix-escape validation + outbound-key construction.

The consumer supplies the inbound ``key``, and the outbound keys are derived
from it. This module guarantees every S3 access stays **strictly inside** the
configured prefixes — the highest-value security control in this app
(prevents reading/writing arbitrary bucket locations). Reject ``..``, absolute
keys, backslashes, control chars, and empty/dot path segments.
"""

from __future__ import annotations

import posixpath
from typing import Tuple

from apps.audible_s3.exceptions import S3PrefixEscape

XLF_SUFFIX = ".xlf"


def validate_within_prefix(key: str, prefix: str) -> str:
    """Return ``key`` unchanged iff it is a safe key strictly within ``prefix``.
    Raise ``S3PrefixEscape`` otherwise.
    """
    if not key or not isinstance(key, str):
        raise S3PrefixEscape("Empty S3 key.", details={"key": key})
    if key.startswith("/") or "\\" in key or any(ord(c) < 0x20 for c in key):
        raise S3PrefixEscape("Malformed S3 key.", details={"key": key})
    if any(seg in ("", ".", "..") for seg in key.split("/")):
        raise S3PrefixEscape(
            "S3 key has empty or traversal segments.", details={"key": key}
        )
    if not key.startswith(prefix):
        raise S3PrefixEscape(
            f"S3 key must be within '{prefix}'.",
            details={"key": key, "prefix": prefix},
        )
    # Defense in depth: a normalized key must be identical and still inside.
    if posixpath.normpath(key) != key:
        raise S3PrefixEscape("S3 key normalizes differently.", details={"key": key})
    return key


def split_inbound_key(key: str, inbound_prefix: str) -> Tuple[str, str]:
    """Validate then split an inbound key into ``(subfolder, filename)``.

    ``subfolder`` is the path between the prefix and the filename, with no
    leading/trailing slash (``""`` if the file sits directly under the prefix).
    """
    validate_within_prefix(key, inbound_prefix)
    rest = key[len(inbound_prefix):]
    if "/" in rest:
        subfolder, filename = rest.rsplit("/", 1)
    else:
        subfolder, filename = "", rest
    if not filename:
        raise S3PrefixEscape("S3 key has no filename.", details={"key": key})
    return subfolder, filename


def build_outbound_keys(
    *,
    subfolder: str,
    filename: str,
    outbound_prefix: str,
    errors_suffix: str,
    survey_suffix: str,
) -> dict:
    """Compute the 3 return keys under ``outbound_prefix`` + same subfolder.

    Corrected reuses the source filename verbatim (AC3); the two .xlsx use the
    filename stem + configured suffixes (OQ-8). Each key is prefix-validated.
    """
    base = outbound_prefix
    if subfolder:
        base = f"{outbound_prefix}{subfolder}/"

    stem = filename[: -len(XLF_SUFFIX)] if filename.lower().endswith(XLF_SUFFIX) else filename
    keys = {
        "corrected": f"{base}{filename}",
        "errors": f"{base}{stem}{errors_suffix}",
        "survey": f"{base}{stem}{survey_suffix}",
    }
    for k in keys.values():
        validate_within_prefix(k, outbound_prefix)
    return keys
