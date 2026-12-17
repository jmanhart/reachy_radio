#!/usr/bin/env bash
# Build the page, copy the app to the robot, restart it. Run from anywhere.
#   ROBOT=pollen@10.0.0.119 scripts/deploy.sh   # if reachy-mini.local doesn't resolve
set -euo pipefail

ROBOT="${ROBOT:-pollen@reachy-mini.local}"
HOST="${ROBOT#*@}"
cd "$(dirname "$0")/.."

npx -y pnpm@11.10.0 -C web install --frozen-lockfile
npx -y pnpm@11.10.0 -C web build

# The robot only needs the Python package (with the built page) and the antenna service.
rsync -a --delete \
  --exclude .git --exclude web --exclude '*.egg-info' --exclude __pycache__ --exclude .venv \
  ./ "$ROBOT:~/reachy_radio/"

# Restart only if the radio is the running app, so a deploy never interrupts another app.
APPS="http://$HOST:8000/api/apps"
if curl -s -m5 "$APPS/current-app-status" | grep -q '"name":"reachy_radio"'; then
  curl -s -m10 -X POST "$APPS/stop-current-app" >/dev/null
  sleep 3
  curl -s -m10 -X POST "$APPS/start-app/reachy_radio" >/dev/null
  echo "deployed; reachy_radio restarted"
else
  echo "deployed; reachy_radio not running, so not started"
fi
