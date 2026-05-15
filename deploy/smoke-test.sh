#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${1:-.env}"
SERVICE="${2:-stream-1}"
TIMEOUT_SECONDS="${SMOKE_TIMEOUT_SECONDS:-45}"

cleanup() {
  docker compose down --remove-orphans >/dev/null 2>&1 || true
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "ERROR: required command not found: $1" >&2
    exit 1
  fi
}

require_cmd docker
require_cmd timeout

if [[ ! -f "$ENV_FILE" ]]; then
  echo "ERROR: env file not found: $ENV_FILE" >&2
  exit 1
fi

./deploy/validate-env.sh "$ENV_FILE"

export COMPOSE_PROJECT_NAME="video-pipeline-smoke"

trap cleanup EXIT

echo "==> Rendering compose config"
docker compose --env-file "$ENV_FILE" config >/tmp/video-pipeline-compose.rendered.yml

echo "==> Building image"
docker compose --env-file "$ENV_FILE" build

echo "==> Starting $SERVICE for smoke window (${TIMEOUT_SECONDS}s)"
docker compose --env-file "$ENV_FILE" up -d "$SERVICE"

sleep 5
docker compose ps

echo "==> Tailing logs"
if ! timeout "$TIMEOUT_SECONDS" docker compose logs -f "$SERVICE"; then
  echo "INFO: log tail reached timeout window (${TIMEOUT_SECONDS}s)"
fi

echo "==> Final service state"
docker compose ps "$SERVICE"

