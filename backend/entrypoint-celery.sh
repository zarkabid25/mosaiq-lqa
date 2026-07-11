#!/bin/sh
set -eu
echo "Starting backend entrypoint script"
set -a
. /run/secrets/celery_env
set +a

# Start Gunicorn
echo "🚀 Starting Celery worker..."
exec celery -A config.celery worker --pool=threads --concurrency=4 -Q ai,default --loglevel=info
