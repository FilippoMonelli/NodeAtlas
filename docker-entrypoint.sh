#!/bin/sh
set -e

# Background workers (NODEATLAS_ROLE=worker: the built-in scanner, the vault sync) do not migrate: the app does. They wait until it has finished
# (no migration left to apply), then start.
if [ "${NODEATLAS_ROLE:-$LAVAGNA_ROLE}" = "worker" ]; then
  i=0
  until python manage.py migrate --check >/dev/null 2>&1; do
    i=$((i+1))
    [ "$i" -ge 60 ] && { echo "The database is not migrated yet: is the nodeatlas service running?" >&2; exit 1; }
    echo "Waiting for the app to migrate the database ($i)..." >&2
    sleep 3
  done
  exec "$@"
fi

# With Compose the database is already up (healthcheck); the loop covers restarts where the app
# starts first. It stops after ~60 s and shows the real error.
if [ -n "$DB_HOST" ]; then
  i=0
  until python manage.py migrate --noinput; do
    i=$((i+1))
    [ "$i" -ge 20 ] && { echo "Database not reachable at $DB_HOST" >&2; exit 1; }
    echo "Waiting for the database ($i)..." >&2
    sleep 3
  done
else
  python manage.py migrate --noinput
fi

# First start: create the administrator if credentials were provided and no user exists yet.
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py shell -c "
from django.contrib.auth import get_user_model
import os
User = get_user_model()
if not User.objects.exists():
    User.objects.create_superuser(os.environ['DJANGO_SUPERUSER_USERNAME'], os.environ.get('DJANGO_SUPERUSER_EMAIL', ''), os.environ['DJANGO_SUPERUSER_PASSWORD'])
    print('Created the administrator', os.environ['DJANGO_SUPERUSER_USERNAME'])
"
fi

exec "$@"
