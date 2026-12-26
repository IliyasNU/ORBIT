#!/bin/sh
# One folder with the database, the uploaded files with the keys, and the settings:   ./deploy/backup.sh [folder]
# Folders older than ORBIT_KEEP_DAYS (14) are removed.
set -eu
cd "$(dirname "$0")/.."
umask 077
export MSYS_NO_PATHCONV=1 # Git Bash on Windows would turn /data into a folder of its own
all="${1:-${ORBIT_BACKUPS:-backups}}"
to="$all/orbit-$(date +%Y-%m-%d-%H%M%S)"
mkdir -p "$to"
docker compose exec -T db pg_dump -U orbit -Fc orbit > "$to/db.dump"
docker compose exec -T orbit tar czf - -C /data . > "$to/data.tgz"
[ -f .env ] && cp .env "$to/env"
test -s "$to/db.dump" && test -s "$to/data.tgz"
find "$all" -mindepth 1 -maxdepth 1 -type d -name 'orbit-*' -mtime "+${ORBIT_KEEP_DAYS:-14}" -exec rm -rf {} +
echo "$to"
