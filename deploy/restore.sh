#!/bin/sh
# Puts a backup back:            ./deploy/restore.sh backups/orbit-2027-01-20-031500
# Only tries whether it works:   ./deploy/restore.sh --check backups/orbit-2027-01-20-031500
# The first one is also the way to another computer. It refuses to overwrite accounts unless --replace is given.
set -eu
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1 # Git Bash on Windows would turn /data into a folder of its own
check="" replace="" from=""
for a in "$@"; do
  case "$a" in --check) check=1 ;; --replace) replace=1 ;; *) from="$a" ;; esac
done
[ -s "$from/db.dump" ] && [ -s "$from/data.tgz" ] || { echo "Usage: ./deploy/restore.sh [--check | --replace] folder-of-a-backup" >&2; exit 2; }

if [ -n "$check" ]; then
  # A second ORBIT next to the first one, which goes on working and is not touched.
  orbit() { ORBIT_PORT="${ORBIT_CHECK_PORT:-127.0.0.1:8001}" docker compose -p orbit-check -f docker-compose.yml "$@"; }
  trap 'orbit down -v > /dev/null 2>&1' EXIT
else
  orbit() { docker compose "$@"; }
  orbit stop orbit > /dev/null 2>&1 || :
fi
quiet() { said=$("$@" 2>&1) || { echo "$said" >&2; exit 1; }; }
sql() { orbit exec -T db psql -U orbit -Atc "$1" 2> /dev/null; }
quiet orbit up -d --wait db
if [ -z "$check$replace" ] && [ "$(sql 'select count(*) from users' || echo 0)" -gt 0 ]; then
  quiet orbit up -d --wait
  echo "There are accounts on this ORBIT already. To replace everything by the backup, add --replace." >&2
  exit 1
fi
quiet orbit exec -T db pg_restore -U orbit -d orbit --clean --if-exists --no-owner < "$from/db.dump"
quiet orbit run --rm -T --no-deps orbit tar xzf - -C /data < "$from/data.tgz"
quiet orbit up -d --wait
echo "$(sql "select 'accounts ' || (select count(*) from users) || ', tasks ' || (select count(*) from tasks) || ', events ' || (select count(*) from events) || ', pages ' || (select count(*) from pages) || ', files ' || (select count(*) from files)")"
if [ -n "$check" ]; then echo "The backup works."; else echo "Restored."; fi
