#!/usr/bin/env bash
# Start a local ODK Central from its official Docker setup, on a pinned release.
# Creates one web user with a random password, kept in central/.state (never committed).
set -euo pipefail

CENTRAL_VERSION="v2026.4.1"
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/src"
STATE="$HERE/.state"
HTTPS_PORT="${CENTRAL_HTTPS_PORT:-8443}"
HTTP_PORT="${CENTRAL_HTTP_PORT:-8080}"
EMAIL="admin@example.org"
mkdir -p "$STATE" && chmod 700 "$STATE"

if [ ! -d "$SRC/.git" ]; then
  git clone --quiet --depth 1 --branch "$CENTRAL_VERSION" https://github.com/getodk/central.git "$SRC"
  git -C "$SRC" submodule update --init --depth 1
fi
# Central asks for this file so that upgrades are deliberate. This is a new install.
touch "$SRC/files/allow-postgres14-upgrade"
cat > "$SRC/.env" <<ENV
DOMAIN=localhost
SYSADMIN_EMAIL=$EMAIL
SSL_TYPE=selfsign
HTTP_PORT=$HTTP_PORT
HTTPS_PORT=$HTTPS_PORT
ENV

compose=(docker compose --project-name "${CENTRAL_PROJECT:-odk-merl}" --project-directory "$SRC" -f "$SRC/docker-compose.yml")
if [ -n "${CENTRAL_COMPOSE_OVERRIDE:-}" ]; then compose+=(-f "$CENTRAL_COMPOSE_OVERRIDE"); fi
{ printf '%q ' "${compose[@]}"; echo; } > "$STATE/compose.cmd"

"${compose[@]}" up --detach --build

# The certificate is self-signed, so keep a copy and trust only that one.
echo "Waiting for ODK Central on https://localhost:$HTTPS_PORT (first start can take a few minutes)"
for _ in $(seq 1 150); do
  "${compose[@]}" exec -T nginx cat /etc/selfsign/live/localhost/fullchain.pem > "$STATE/cert.pem" 2>/dev/null || true
  code="$(curl --silent --noproxy '*' --insecure --output /dev/null --write-out '%{http_code}' \
    "https://localhost:$HTTPS_PORT/v1/projects" || true)"
  [ "$code" = "401" ] && break
  sleep 2
done
[ "$code" = "401" ] || { echo "Central did not start. See: make central-logs" >&2; exit 1; }

if [ ! -f "$STATE/credentials.env" ]; then
  password="$(openssl rand -hex 16)"
  printf '%s\n' "$password" | "${compose[@]}" exec -T service odk-cmd --email "$EMAIL" user-create > /dev/null 2>&1 ||
    printf '%s\n' "$password" | "${compose[@]}" exec -T service odk-cmd --email "$EMAIL" user-set-password > /dev/null  # the volumes outlived this clone
  "${compose[@]}" exec -T service odk-cmd --email "$EMAIL" user-promote > /dev/null
  umask 077
  printf 'ODK_CENTRAL_URL=https://localhost:%s\nODK_CENTRAL_USER=%s\nODK_CENTRAL_PASSWORD=%s\n' \
    "$HTTPS_PORT" "$EMAIL" "$password" > "$STATE/credentials.env"
fi
echo "ODK Central $CENTRAL_VERSION is ready at https://localhost:$HTTPS_PORT"
