#!/usr/bin/env bash
#
# Create the first ONYX administrator in a running Oracle deployment.
#
# Usage:
#   ./deploy/oracle/scripts/create-admin.sh \
#       --email admin@example.com \
#       --username admin \
#       --full-name "ONYX Administrator"
#
# The password is prompted by the Python helper. This script must run on the
# Oracle host with access to the Docker daemon and deploy/oracle/.env.
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"
COMPOSE_PATH="$COMPOSE_DIR/compose.yaml"

if [ ! -f "$ENV_FILE" ]; then
    echo "ERROR: missing $ENV_FILE." >&2
    exit 1
fi

COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" --env-file "$ENV_FILE" -f "$COMPOSE_PATH")

if [ -z "$("${COMPOSE[@]}" ps -q backend 2>/dev/null || true)" ]; then
    echo "ERROR: the backend container is not running; deploy the stack first." >&2
    exit 1
fi

# Do not pass a password on the command line: it would be visible in the host
# process list and shell history. The helper prompts or reads stdin. Compose
# needs -T when stdin is piped, as it is for --password-stdin automation.
EXEC_ARGS=(exec)
if [ ! -t 0 ]; then
    EXEC_ARGS+=(-T)
fi
exec "${COMPOSE[@]}" "${EXEC_ARGS[@]}" backend python scripts/create_admin.py "$@"
