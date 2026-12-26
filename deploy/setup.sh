#!/bin/sh
# Puts ORBIT on a server with a domain and HTTPS:   ./deploy/setup.sh orbit.example.com
# Run it again after a change of the domain. The password of the database is chosen once and kept.
set -eu
cd "$(dirname "$0")/.."
domain="${1:-}"
case "$domain" in
  "" | -* | *[!A-Za-z0-9.-]*) echo "Usage: ./deploy/setup.sh orbit.example.com" >&2; exit 2 ;;
esac
docker compose version > /dev/null 2>&1 || { echo "Docker with the compose plugin is needed: https://docs.docker.com/engine/install/" >&2; exit 1; }

umask 077
password=""
[ -f .env ] && password=$(sed -n 's/^ORBIT_DB_PASSWORD=//p' .env | tail -n 1)
if [ -z "$password" ]; then
  if docker volume inspect "$(basename "$PWD" | tr '[:upper:]' '[:lower:]')_db" > /dev/null 2>&1; then
    password=orbit # there is a database already, and it was made without a .env
  else
    password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
  fi
fi
[ -f .env ] || : > .env
# Everything that somebody has added to .env, such as an AI provider, stays.
# ORBIT itself listens on this machine only, everybody else comes through Caddy: a firewall such as ufw does not cover Docker's ports.
grep -vE '^(ORBIT_DOMAIN|ORBIT_PUBLIC_URL|ORBIT_PORT|ORBIT_DB_PASSWORD|FORWARDED_ALLOW_IPS|COMPOSE_FILE)=' .env > .env.new || :
cat >> .env.new <<END
ORBIT_DOMAIN=$domain
ORBIT_PUBLIC_URL=https://$domain
ORBIT_DB_PASSWORD=$password
ORBIT_PORT=127.0.0.1:8000
FORWARDED_ALLOW_IPS=172.16.0.0/12,192.168.0.0/16
COMPOSE_FILE=docker-compose.yml:deploy/https.yml
END
mv .env.new .env

getent hosts "$domain" > /dev/null 2>&1 || echo "Note: $domain does not lead anywhere yet. The certificate is issued as soon as its DNS record points to this server."
docker compose up -d --build --wait --wait-timeout 300
echo
echo "ORBIT is running: https://$domain"
echo "Create your account there now. Until the first one exists, anybody can; afterwards sign-up is closed."
