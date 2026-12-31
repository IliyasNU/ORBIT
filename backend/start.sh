#!/bin/sh
# Migrate, then serve. The database container may still be starting, so the first attempts are allowed to fail.
set -e
n=0
until alembic upgrade head; do
  n=$((n + 1))
  [ "$n" -ge 15 ] && echo "The database cannot be reached or migrated" >&2 && exit 1
  sleep 2
done
# Open windows keep a connection for as long as they are open, so the end does not wait for them.
exec uvicorn orbit.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${ORBIT_WORKERS:-1}" --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}" --no-server-header --timeout-graceful-shutdown 5 --log-level "${ORBIT_LOG_LEVEL:-info}"
