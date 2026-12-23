#!/usr/bin/env bash
# Stop the local ODK Central. With --wipe, also delete its volumes and the saved credentials.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$HERE/.state/compose.cmd" ] || { echo "Nothing to stop"; exit 0; }
read -r -a compose < "$HERE/.state/compose.cmd"
if [ "${1:-}" = "--wipe" ]; then
  "${compose[@]}" down --volumes
  rm -f "$HERE/.state/credentials.env" "$HERE/.state/project.json" "$HERE/.state/cert.pem"
else
  "${compose[@]}" down
fi
