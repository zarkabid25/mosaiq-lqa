#!/bin/sh
set -eu

echo "A: Starting backend entrypoint script"

set -a
. /run/secrets/web_env
set +a
echo "B: env sourced, starting migrations"

# # Ensure migration __init__.py files exist
# for f in \
#   /app/apps/ai_providers/migrations/__init__.py \
#   /app/apps/auth/migrations/__init__.py \
#   /app/apps/authentication/migrations/__init__.py \
#   /app/apps/clients/migrations/__init__.py \
#   /app/apps/common/migrations/__init__.py \
#   /app/apps/documents/migrations/__init__.py \
#   /app/apps/jobs/migrations/__init__.py \
#   /app/apps/languages/migrations/__init__.py \
#   /app/apps/lqa/migrations/__init__.py \
#   /app/apps/projects/migrations/__init__.py \
#   /app/apps/style_guide/migrations/__init__.py \
#   /app/apps/term_base/migrations/__init__.py \
#   /app/apps/users/migrations/__init__.py \
#   /app/apps/vendors/migrations/__init__.py
# do
#   if [ ! -f "$f" ]; then
#     mkdir -p "$(dirname "$f")"
#     : > "$f"
#     echo "Created $f"
#   fi
# done

# Run makemigrations only if no migration files (other than __init__.py) exist
# if ! find /app/apps -path "*/migrations/*.py" ! -name "__init__.py" | grep -q .; then
#   echo "🛠️ No migration files found. Running makemigrations..."
#   python3 manage.py makemigrations
# else
#   echo "✅ Migration files already exist, skipping makemigrations."
# fi

# Apply migrations (with simple retry if DB isn't ready yet)
TRIES=10
until python3 manage.py migrate --noinput || [ $TRIES -le 1 ]; do
  TRIES=$((TRIES-1))
  echo "DB not ready yet, retrying migrations in 3s... ($TRIES left)"
  sleep 3
done

# Collect static files
echo "📁 Collecting static files..."
python3 manage.py collectstatic --noinput
echo "importing languages..."
python3 manage.py import_languages
echo "importing Prompts..."
python3 manage.py load_lqa_prompts
echo "Setting up pricing periodic task..."
python3 manage.py setup_pricing_task
echo "Seeding pricing data..."
python3 -c "import os; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings'); import django; django.setup(); from apps.ai_providers.tasks import update_model_pricing_task; update_model_pricing_task()"

# Create superuser (fixed to pass password to create_superuser)
if [ -n "$APP_SUPERUSER" ] && [ -n "$APP_SUPERPASSWORD" ]; then
  echo "👤 Ensuring application superuser exists..."
  python3 <<'PY'
import os, sys, django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", os.environ.get("DJANGO_SETTINGS_MODULE", "config.settings"))
django.setup()

from django.contrib.auth import get_user_model
User = get_user_model()

email = os.environ.get("APP_SUPERUSER")
password = os.environ.get("APP_SUPERPASSWORD")

if not email or not password:
    print("⚠️ APP_SUPERUSER or APP_SUPERPASSWORD not set; skipping superuser creation.")
    sys.exit(0)

username_field = User.USERNAME_FIELD
lookup = {username_field: email}

if User.objects.filter(**lookup).exists():
    print(f"✅ Superuser '{email}' already exists; skipping creation.")
else:
    create_kwargs = {username_field: email, "password": password, "is_superuser": True, "is_staff": True}
    if "email" in {f.name for f in User._meta.fields} and username_field != "email":
        create_kwargs["email"] = email
    User.objects.create_superuser(**create_kwargs)
    print(f"🔐 Created superuser '{email}'.")
PY
else
  echo "ℹ️ APP_SUPERUSER/APP_SUPERPASSWORD not set; skipping superuser creation."
fi

# Start Gunicorn
echo "🚀 Starting Gunicorn server..."
exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8010 \
  --timeout 600 \
  --workers 3 \
  --worker-class gthread \
  --threads 3
