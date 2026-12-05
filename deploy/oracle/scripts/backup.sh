#!/usr/bin/env bash
#
# Back up the ONYX Oracle state:
#   1. the backend_data Docker volume (knowledge.db and ML artifacts)
#   2. MongoDB Atlas through mongodump
#
# Usage:
#   ./deploy/oracle/scripts/backup.sh
#
# Backups are written to deploy/oracle/backups with mode 700. Secrets are not
# included; store .env, backend.env, and secrets/tunnel_token in a secrets
# manager.
#
# Atlas M0 has no managed backup/restore. This dump is the only portable copy,
# so copy backups off the instance as well.
#
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"
COMPOSE_PATH="$COMPOSE_DIR/compose.yaml"
BACKEND_ENV="$COMPOSE_DIR/backend.env"
BACKUP_DIR="${ONYX_BACKUP_DIR:-$COMPOSE_DIR/backups}"
RETENTION_DAYS="${ONYX_BACKUP_RETENTION_DAYS:-14}"
VOLUME_NAME="${ONYX_BACKEND_VOLUME:-onyx-oracle_backend_data}"
STATE_DIR="$COMPOSE_DIR/.state"
# Tools 8.0 can dump both MongoDB 7.0 and 8.0 Atlas clusters. Pin the exact
# patch version so a silent upstream change cannot alter backup behavior.
MONGO_TOOLS_IMAGE="${ONYX_MONGO_TOOLS_IMAGE:-mongo:8.0.34}"
BACKUP_TIMEOUT="${ONYX_BACKUP_TIMEOUT:-3600}"

COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" --env-file "$ENV_FILE" -f "$COMPOSE_PATH")

env_value() {
    local file="$1"
    local key="$2"
    grep -m1 "^${key}=" "$file" 2>/dev/null | cut -d= -f2- | tr -d '\r' || true
}

if [ ! -f "$BACKEND_ENV" ] || [ ! -f "$ENV_FILE" ]; then
    echo "ERROR: missing $ENV_FILE or $BACKEND_ENV" >&2
    exit 1
fi

if ! command -v timeout >/dev/null 2>&1; then
    echo "ERROR: 'timeout' is required (coreutils)." >&2
    exit 1
fi

if ! docker volume inspect "$VOLUME_NAME" >/dev/null 2>&1; then
    echo "ERROR: Docker volume '$VOLUME_NAME' does not exist." >&2
    echo "Deploy the stack first, or set ONYX_BACKEND_VOLUME to the correct name." >&2
    exit 1
fi

MONGODB_URI="$(env_value "$BACKEND_ENV" MONGODB_URI)"
case "$MONGODB_URI" in
    ""|*REPLACE_WITH*)
        echo "ERROR: MONGODB_URI is missing or still a placeholder in backend.env." >&2
        exit 1
        ;;
    *"<"*|*">"*)
        echo "ERROR: MONGODB_URI still contains angle-bracket placeholders." >&2
        exit 1
        ;;
esac
# Pass the URI to the tools container as an inherited variable so its value is
# not exposed on the docker CLI process list.
export MONGODB_URI

mkdir -p "$BACKUP_DIR" "$STATE_DIR"
chmod 700 "$BACKUP_DIR" "$STATE_DIR"

# Serialize with deploy.sh and rollback.sh. Without this lock a cron backup can
# stop the backend while a deploy recreates it, producing an inconsistent tar.
exec 9>"$STATE_DIR/onyx.lock"
if ! flock -n 9; then
    echo "ERROR: another deploy, rollback, or backup is running (lock: $STATE_DIR/onyx.lock)." >&2
    exit 1
fi

STAMP="$(date -u '+%Y%m%dT%H%M%SZ')"
BACKEND_ARCHIVE="backend-data-$STAMP.tar.gz"
ATLAS_ARCHIVE="atlas-$STAMP.archive.gz"
BACKEND_WAS_RUNNING=0
BACKUP_COMPLETE=0

wait_for_backend_health() {
    local timeout="${1:-180}"
    local elapsed=0
    local cid=""
    local status=""

    printf 'Waiting for backend to become healthy'
    while [ "$elapsed" -lt "$timeout" ]; do
        cid="$("${COMPOSE[@]}" ps -q backend 2>/dev/null || true)"
        if [ -n "$cid" ]; then
            status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo unknown)"
            if [ "$status" = "healthy" ]; then
                printf ' - healthy\n'
                return 0
            fi
            case "$status" in
                unhealthy|exited|dead)
                    printf ' - %s\n' "$status"
                    "${COMPOSE[@]}" logs --no-color --tail=100 backend || true
                    return 1
                    ;;
            esac
        fi
        printf '.'
        sleep 5
        elapsed=$((elapsed + 5))
    done

    printf ' - timed out after %ss\n' "$timeout"
    "${COMPOSE[@]}" logs --no-color --tail=100 backend || true
    return 1
}

cleanup() {
    local status=$?
    if [ "$BACKEND_WAS_RUNNING" -eq 1 ]; then
        echo "Starting backend..."
        if "${COMPOSE[@]}" start backend; then
            wait_for_backend_health 180 \
                || echo "WARNING: backend did not become healthy after the failed backup." >&2
        fi
    fi
    # Only remove partial output. A completed backup must survive a later
    # failure such as retention cleanup or a backend restart error.
    if [ "$status" -ne 0 ] && [ "$BACKUP_COMPLETE" -eq 0 ]; then
        rm -f "$BACKUP_DIR/$BACKEND_ARCHIVE" "$BACKUP_DIR/$ATLAS_ARCHIVE" \
            "$BACKUP_DIR/SHA256SUMS-$STAMP" 2>/dev/null || true
    fi
    exit "$status"
}
trap cleanup EXIT

# Fail instead of taking a snapshot of a live SQLite database if the backend
# state cannot be determined.
BACKEND_CID="$("${COMPOSE[@]}" ps -q backend)"
if [ -n "$BACKEND_CID" ]; then
    if ! backend_running="$(docker inspect -f '{{.State.Running}}' "$BACKEND_CID")"; then
        echo "ERROR: cannot inspect the backend container '$BACKEND_CID'." >&2
        exit 1
    fi
    if [ "$backend_running" = "true" ]; then
        BACKEND_WAS_RUNNING=1
        echo "Stopping backend for a consistent SQLite snapshot..."
        "${COMPOSE[@]}" stop backend
    fi
fi

# Stream archives to the host instead of writing them from inside the helper
# container. The container runs as root, so files created through a bind mount
# would be root-owned and the deploy user could not checksum or chmod them.
echo "Backing up volume $VOLUME_NAME..."
if ! timeout --signal=TERM --kill-after=30s 1800 \
    docker run --rm \
    -v "$VOLUME_NAME:/data:ro" \
    alpine:3.20 \
    tar -czf - -C /data . > "$BACKUP_DIR/$BACKEND_ARCHIVE"; then
    echo "ERROR: backend volume backup failed or exceeded 1800s." >&2
    exit 1
fi

echo "Backing up MongoDB Atlas..."
if ! timeout --signal=TERM --kill-after=30s "$BACKUP_TIMEOUT" \
    docker run --rm \
    -e MONGODB_URI \
    "$MONGO_TOOLS_IMAGE" \
    sh -c 'mongodump --uri="$MONGODB_URI" --gzip --quiet --archive' \
    > "$BACKUP_DIR/$ATLAS_ARCHIVE"; then
    echo "ERROR: mongodump failed or exceeded ${BACKUP_TIMEOUT}s." >&2
    exit 1
fi

(
    cd "$BACKUP_DIR"
    sha256sum "$BACKEND_ARCHIVE" "$ATLAS_ARCHIVE" > "SHA256SUMS-$STAMP"
)
chmod 600 "$BACKUP_DIR/$BACKEND_ARCHIVE" "$BACKUP_DIR/$ATLAS_ARCHIVE" \
    "$BACKUP_DIR/SHA256SUMS-$STAMP"
BACKUP_COMPLETE=1

if [ "$RETENTION_DAYS" -gt 0 ]; then
    find "$BACKUP_DIR" -maxdepth 1 -type f \( -name '*.tar.gz' -o -name '*.archive.gz' -o -name 'SHA256SUMS-*' \) \
        -mtime "+$RETENTION_DAYS" -delete
fi

if [ "$BACKEND_WAS_RUNNING" -eq 1 ]; then
    "${COMPOSE[@]}" start backend
    BACKEND_WAS_RUNNING=0
    if ! wait_for_backend_health 180; then
        echo "ERROR: backend did not become healthy after the backup restart." >&2
        echo "The backup archives are complete; inspect the logs and restart the backend." >&2
        exit 1
    fi
fi

echo
echo "Backup complete:"
echo "  $BACKUP_DIR/$BACKEND_ARCHIVE"
echo "  $BACKUP_DIR/$ATLAS_ARCHIVE"
echo "  $BACKUP_DIR/SHA256SUMS-$STAMP"
echo
echo "Copy these files off the instance. Verify with:"
echo "  cd $BACKUP_DIR && sha256sum -c SHA256SUMS-$STAMP"
