#!/bin/sh
# =============================================================================
# TaskFlow container entrypoint
# Runs every time the web container starts, then hands over to CMD (Gunicorn).
# =============================================================================
set -e

echo "==> TaskFlow web container starting (container hostname: $(hostname))"

# 1. Wait for PostgreSQL (only when running with Docker Compose / a DB host)
if [ -n "$POSTGRES_HOST" ]; then
    echo "==> Waiting for database at ${POSTGRES_HOST}:${POSTGRES_PORT:-5432} ..."
    python manage.py wait_for_db
else
    echo "==> POSTGRES_HOST not set: using the built-in SQLite database"
fi

# 2. Create / update the database tables
echo "==> Applying database migrations"
python manage.py migrate --noinput

# 3. Create the admin account from DJANGO_SUPERUSER_* variables (only once)
python manage.py ensure_admin

# 4. Optionally load demo users and tasks (only once)
if [ "${SEED_DEMO_DATA:-false}" = "true" ]; then
    echo "==> Loading demo data"
    python manage.py seed_demo
fi

echo "==> Starting: $*"
exec "$@"
