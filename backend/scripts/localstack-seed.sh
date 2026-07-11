#!/usr/bin/env bash
#
# LocalStack ready hook for the s3_ingest local dev profile.
#
# Runs once when LocalStack reports ready (container start), creates a
# test bucket and uploads a small set of fixture files at known prefixes
# so the FE/BE can hit a realistic listing without going to AWS.
#
# Idempotent: `mb` with `--region us-east-1` returns 0 even if the bucket
# already exists; cp overwrites.

set -euo pipefail

BUCKET="${MOSAIQ_DEV_BUCKET:-mosaiq-dev-test}"
PREFIX="${MOSAIQ_DEV_PREFIX:-q4-2026/source-files}"
FIXTURE_DIR="/etc/localstack/init/ready.d/fixtures"

echo "[localstack-seed] Creating bucket s3://${BUCKET}"
awslocal s3 mb "s3://${BUCKET}" --region us-east-1 || true

if [ -d "${FIXTURE_DIR}" ]; then
  for f in "${FIXTURE_DIR}"/*; do
    if [ -f "$f" ]; then
      name="$(basename "$f")"
      echo "[localstack-seed] Uploading ${name} -> s3://${BUCKET}/${PREFIX}/${name}"
      awslocal s3 cp "$f" "s3://${BUCKET}/${PREFIX}/${name}"
    fi
  done
else
  echo "[localstack-seed] No fixtures directory at ${FIXTURE_DIR}; skipping uploads."
fi

echo "[localstack-seed] Done."
