#!/usr/bin/env python
"""Seed the local moto S3 server (no docker required).

Replaces the docker-only `localstack-seed.sh` for developers who run
moto natively via ``./scripts/start_local_s3.sh``. Uploads every file in
``backend/scripts/fixtures/`` to ``s3://mosaiq-dev-test/q4-2026/source-files/``.

Idempotent: re-running just overwrites the existing keys.

Usage:
    # In a separate terminal, with the moto server running on :4566:
    ./Virtualenv/bin/python scripts/seed_local_s3.py
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError


DEFAULT_ENDPOINT = "http://localhost:4566"
DEFAULT_BUCKET = "mosaiq-dev-test"
DEFAULT_PREFIX = "q4-2026/source-files"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--endpoint", default=os.environ.get("AWS_S3_ENDPOINT_URL", DEFAULT_ENDPOINT),
        help=f"S3 endpoint URL (default: {DEFAULT_ENDPOINT})",
    )
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    parser.add_argument(
        "--fixtures",
        default=str(Path(__file__).parent / "fixtures"),
        help="Directory of fixture files to upload.",
    )
    args = parser.parse_args()

    fixtures_dir = Path(args.fixtures)
    if not fixtures_dir.is_dir():
        print(f"[seed] fixtures dir not found: {fixtures_dir}", file=sys.stderr)
        return 1

    # The moto server (and LocalStack) accepts any credential string —
    # but boto3 still wants SOMETHING in the env / kwargs.
    s3 = boto3.client(
        "s3",
        endpoint_url=args.endpoint,
        region_name="us-east-1",
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "test"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "test"),
        config=Config(s3={"addressing_style": "path"}),
    )

    print(f"[seed] Creating bucket s3://{args.bucket} (idempotent)")
    try:
        s3.create_bucket(Bucket=args.bucket)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
            raise

    # Wipe everything under the prefix first so deleted fixtures don't
    # linger across re-seeds. moto stores state in-memory so this is
    # cheap; in real S3 it'd cost N DELETEs but we'd never run this
    # against real S3 anyway.
    paginator = s3.get_paginator("list_objects_v2")
    prefix_key = f"{args.prefix.rstrip('/')}/"
    to_delete = []
    for page in paginator.paginate(Bucket=args.bucket, Prefix=prefix_key):
        for entry in page.get("Contents", []):
            to_delete.append({"Key": entry["Key"]})
    if to_delete:
        # delete_objects caps at 1000 per call; fixtures dirs are tiny
        # so a single call is fine.
        print(f"[seed] Wiping {len(to_delete)} pre-existing key(s) under {prefix_key}")
        s3.delete_objects(Bucket=args.bucket, Delete={"Objects": to_delete})

    n_uploaded = 0
    for path in sorted(fixtures_dir.iterdir()):
        if not path.is_file():
            continue
        key = f"{args.prefix.rstrip('/')}/{path.name}"
        print(f"[seed] PUT s3://{args.bucket}/{key}  ({path.stat().st_size} bytes)")
        with path.open("rb") as fh:
            s3.put_object(Bucket=args.bucket, Key=key, Body=fh.read())
        n_uploaded += 1

    print(f"[seed] Uploaded {n_uploaded} fixtures. Endpoint: {args.endpoint}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
