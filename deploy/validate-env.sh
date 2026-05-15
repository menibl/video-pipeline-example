#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${1:-.env}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "ERROR: env file not found: $ENV_FILE" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

required=("CAMERA_ID_1")

if [[ -z "${DATABASE_URL:-}" ]]; then
  required+=("DB_HOST" "DB_PORT" "DB_NAME" "DB_USER" "DB_PASSWORD")
fi

missing=()
for key in "${required[@]}"; do
  value="${!key:-}"
  if [[ -z "$value" ]]; then
    missing+=("$key")
  fi
done

if [[ ${#missing[@]} -gt 0 ]]; then
  echo "ERROR: Missing required env vars in $ENV_FILE:" >&2
  for key in "${missing[@]}"; do
    echo "  - $key" >&2
  done
  exit 2
fi

echo "OK: $ENV_FILE includes required vars for stream-1 startup"
if [[ -n "${DATABASE_URL:-}" ]]; then
  echo "Connection mode: DATABASE_URL"
else
  echo "Connection mode: DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD"
fi
