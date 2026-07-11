"""Parse customer-pasted bucket URLs into ``(bucket, prefix, region)``.

Three shapes accepted (the same set the FE's ``parseS3Url`` accepts):

  - ``s3://bucket/optional/prefix/``                          (no region)
  - ``https://bucket.s3.<region>.amazonaws.com/prefix/``      (virtual-hosted)
  - ``https://s3.<region>.amazonaws.com/bucket/prefix/``      (path-style)

``bucket.s3.amazonaws.com`` (region-less virtual-hosted) is accepted too —
it resolves to us-east-1, but we leave ``region=None`` so the caller can
fall back to settings.AWS_REGION or boto3's ``get_bucket_location``.

The returned ``prefix`` never has a leading slash, but keeps its trailing
slash if present in the input (so ``list_objects_v2(Prefix=...)`` does the
right thing).

Anything we cannot confidently parse raises ``InvalidBucketUrl``. We
intentionally do NOT silently fall through to a "best guess" the way the
FE does — the backend's strictness here makes the error response useful.
"""

from __future__ import annotations

import re
from typing import Optional, Tuple
from urllib.parse import urlsplit

from apps.s3_ingest.exceptions import InvalidBucketUrl


# Bucket name: 3-63 chars, lowercase a-z/0-9/dot/hyphen. Not strict to the
# full AWS rules — we let the upstream S3 ListBucket be the final arbiter.
_BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9.\-]{1,61}[a-z0-9]$")

# Virtual-hosted host: <bucket>.s3[.-]<region>.amazonaws.com or <bucket>.s3.amazonaws.com
_VHOST_RE = re.compile(
    r"^(?P<bucket>[a-z0-9][a-z0-9.\-]{1,61}[a-z0-9])\.s3"
    r"(?:[.\-](?P<region>[a-z]{2}-[a-z]+-\d))?"
    r"\.amazonaws\.com$"
)

# Path-style host: s3[.-]<region>.amazonaws.com (region required for path-style)
_PATH_STYLE_RE = re.compile(
    r"^s3(?:[.\-](?P<region>[a-z]{2}-[a-z]+-\d))?\.amazonaws\.com$"
)


def parse_bucket_url(raw: str) -> Tuple[str, str, Optional[str]]:
    """Return ``(bucket, prefix, region)``. Raise InvalidBucketUrl if malformed.

    ``prefix`` is "" or the key prefix (no leading slash). ``region`` is
    None when the URL doesn't carry one (the s3:// form, or the region-less
    virtual-hosted form).
    """
    if not raw or not raw.strip():
        raise InvalidBucketUrl("Bucket URL is empty")

    trimmed = raw.strip()

    if trimmed.startswith("s3://"):
        return _parse_s3_protocol(trimmed)
    if trimmed.startswith("http://") or trimmed.startswith("https://"):
        return _parse_https(trimmed)

    raise InvalidBucketUrl(
        f"Unrecognized URL scheme; expected s3:// or https://: {trimmed!r}"
    )


def _parse_s3_protocol(raw: str) -> Tuple[str, str, Optional[str]]:
    rest = raw[len("s3://"):]
    if not rest:
        raise InvalidBucketUrl("Missing bucket name after s3://")

    slash = rest.find("/")
    if slash == -1:
        bucket, prefix = rest, ""
    else:
        bucket, prefix = rest[:slash], rest[slash + 1:]

    _validate_bucket(bucket)
    return bucket, prefix, None


def _parse_https(raw: str) -> Tuple[str, str, Optional[str]]:
    parts = urlsplit(raw)
    host = parts.netloc.lower()
    path = parts.path.lstrip("/")

    vhost = _VHOST_RE.match(host)
    if vhost:
        bucket = vhost.group("bucket")
        region = vhost.group("region")  # None for the region-less form
        _validate_bucket(bucket)
        return bucket, path, region

    path_style = _PATH_STYLE_RE.match(host)
    if path_style:
        region = path_style.group("region")
        if not path:
            raise InvalidBucketUrl(
                "Path-style URL is missing the bucket in the path"
            )
        first_slash = path.find("/")
        if first_slash == -1:
            bucket, prefix = path, ""
        else:
            bucket, prefix = path[:first_slash], path[first_slash + 1:]
        _validate_bucket(bucket)
        return bucket, prefix, region

    raise InvalidBucketUrl(
        f"Host doesn't look like an S3 endpoint: {host!r}"
    )


def _validate_bucket(bucket: str) -> None:
    if not _BUCKET_RE.match(bucket):
        raise InvalidBucketUrl(f"Invalid bucket name: {bucket!r}")
