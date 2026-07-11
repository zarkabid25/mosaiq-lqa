#!/usr/bin/env bash
#
# Start a local moto S3 server on port 4566 — pure-Python alternative to
# running LocalStack via docker. Behaves enough like real S3 that boto3
# clients pointed at AWS_S3_ENDPOINT_URL=http://localhost:4566 will work
# transparently with our app code.
#
# Requirements: moto[server] (already in requirements.txt).
#
# Usage:
#   ./scripts/start_local_s3.sh                 # foreground, Ctrl-C to stop
#   ./scripts/start_local_s3.sh --port 4567     # custom port
#
# After starting, in a separate terminal:
#   ./scripts/seed_local_s3.py
# to upload the fixtures, then:
#   export AWS_S3_ENDPOINT_URL=http://localhost:4566
#   export AWS_ACCESS_KEY_ID=test
#   export AWS_SECRET_ACCESS_KEY=test
#   export S3_INGEST_ENABLED=True
#   python manage.py runserver

set -euo pipefail

PORT="4566"
HOST="127.0.0.1"

while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="$2"; shift 2 ;;
    --host) HOST="$2"; shift 2 ;;
    *)      echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(dirname "$SCRIPT_DIR")"

# Prefer the project's virtualenv if it exists; otherwise rely on $PATH.
if [ -x "${BACKEND_DIR}/Virtualenv/bin/python" ]; then
  PYTHON="${BACKEND_DIR}/Virtualenv/bin/python"
else
  PYTHON="$(command -v python3 || command -v python)"
fi

echo "[local-s3] Starting moto S3 server at http://${HOST}:${PORT} ..."
echo "[local-s3] Stop with Ctrl-C."
exec "$PYTHON" -m moto.server -H "$HOST" -p "$PORT"
