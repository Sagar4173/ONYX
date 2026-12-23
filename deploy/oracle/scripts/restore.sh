#!/usr/bin/env bash
#
# Restore the ONYX Oracle deployment from a backup created by backup.sh.
#
# Usage:
#   ./deploy/oracle/scripts/restore.sh backend <stamp>
#   ./deploy/oracle/scripts/restore.sh atlas <stamp>
#   ./deploy/oracle/scripts/restore.sh all <stamp>
#
# <stamp> is the timestamp in backend-data-<stamp>.tar.gz, for example
# 20261029T020000Z.
#
# Safety properties:
#   - each archive used by the selected mode is checked against
#     SHA256SUMS-<stamp> before use
#   - the backend archive is extracted into a staging volume and checked
#     before the live volume is touched
#   - a pre-restore snapshot of the live volume is written to backups/
#   - Atlas is restored with --drop while the backend is stopped
#   - a failed restore restarts the backend; set ONYX_KEEP_RESTORE_VOLUME=1
#     to retain the staging volume for inspection
#
# This is destructive. Set ONYX_RESTORE_YES=1 to skip the confirmation prompt.
#
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"
COMPOSE_PATH="$COMPOSE_DIR/compose.yaml"
BACKEND_ENV="$COMPOSE_DIR/backend.env"
BACKUP_DIR="${ONYX_BACKUP_DIR:-$COMPOSE_DIR/backups}"
STATE_DIR="$COMPOSE_DIR/.state"
VOLUME_NAME="${ONYX_BACKEND_VOLUME:-onyx-oracle_backend_data}"
MONGO_TOOLS_IMAGE="${ONYX_MONGO_TOOLS_IMAGE:-mongo:8.0.34}"
BACKUP_TIMEOUT="${ONYX_BACKUP_TIMEOUT:-3600}"
RESTORE_TIMEOUT="${ONYX_RESTORE_TIMEOUT:-7200}"

MODE="${1:-}"
STAMP="${2:-}"

usage() {
    cat >&2 <<EOF
Usage: $0 <backend|atlas|all> <stamp>

  backend  restore the backend_data volume from backend-data-<stamp>.tar.gz
  atlas    restore MongoDB Atlas from atlas-<stamp>.archive.gz
  all      restore both, with the backend stopped for the whole operation
EOF
}

case "$MODE" in
    backend|atlas|all)
        ;;
    *)
        usage
        exit 1
        ;;
esac

if [ -z "$STAMP" ] || ! printf '%s' "$STAMP" | grep -Eq '^[0-9]{8}T[0-9]{6}Z$'; then
    echo "ERROR: pass a backup stamp such as 20261029T020000Z." >&2
    usage
    exit 1
fi

if [ ! -f "$ENV_FILE" ] || [ ! -f "$BACKEND_ENV" ]; then
    echo "ERROR: missing $ENV_FILE or $BACKEND_ENV." >&2
    exit 1
fi

if ! command -v timeout >/dev/null 2>&1; then
    echo "ERROR: 'timeout' is required (coreutils)." >&2
    exit 1
fi

COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" --env-file "$ENV_FILE" -f "$COMPOSE_PATH")
BACKEND_ARCHIVE="$BACKUP_DIR/backend-data-$STAMP.tar.gz"
ATLAS_ARCHIVE="$BACKUP_DIR/atlas-$STAMP.archive.gz"
SUMS="$BACKUP_DIR/SHA256SUMS-$STAMP"
DATABASE_NAME="onyx"
MONGODB_URI=""

env_value() {
    local file="$1"
    local key="$2"
    grep -m1 "^${key}=" "$file" 2>/dev/null | cut -d= -f2- | tr -d '\r' || true
}

if [ "$MODE" = "atlas" ] || [ "$MODE" = "all" ]; then
    MONGODB_URI="$(env_value "$BACKEND_ENV" MONGODB_URI)"
    DATABASE_NAME="$(env_value "$BACKEND_ENV" DATABASE_NAME)"
    DATABASE_NAME="${DATABASE_NAME:-onyx}"
    case "$MONGODB_URI" in
        ""|*REPLACE_WITH*|*"<"*|*">"*)
            echo "ERROR: MONGODB_URI in backend.env is missing or still a placeholder." >&2
            exit 1
            ;;
    esac
    # The tools container receives these through `docker run -e`; Docker only
    # forwards variables that are exported in this shell.
    export MONGODB_URI DATABASE_NAME
fi

if [ ! -f "$SUMS" ]; then
    echo "ERROR: missing $SUMS." >&2
    echo "Only restores from a complete backup.sh run are supported." >&2
    exit 1
fi

verify_archive() {
    local name="$1"
    local file="$BACKUP_DIR/$name"
    local expected
    local actual

    if [ ! -f "$file" ]; then
        echo "ERROR: missing $file." >&2
        exit 1
    fi

    expected="$(awk -v name="$name" '{ file = $2; sub(/^\*/, "", file); if (file == name) { print $1; exit } }' "$SUMS")"
    if [ -z "$expected" ]; then
        echo "ERROR: $SUMS has no checksum for $name." >&2
        exit 1
    fi

    actual="$(sha256sum "$file" | awk '{print $1}')"
    if [ "$expected" != "$actual" ]; then
        echo "ERROR: checksum mismatch for $name." >&2
        exit 1
    fi
    echo "Checksum OK: $name"
}

echo "Verifying archives for restore mode '$MODE'..."
if [ "$MODE" = "backend" ] || [ "$MODE" = "all" ]; then
    verify_archive "backend-data-$STAMP.tar.gz"
    echo "Verifying backend archive integrity..."
    gzip -t "$BACKEND_ARCHIVE"
    tar -tzf "$BACKEND_ARCHIVE" >/dev/null
fi

if [ "$MODE" = "atlas" ] || [ "$MODE" = "all" ]; then
    verify_archive "atlas-$STAMP.archive.gz"
    echo "Verifying Atlas archive integrity..."
    gzip -t "$ATLAS_ARCHIVE"
fi

if [ "${ONYX_RESTORE_YES:-0}" != "1" ]; then
    printf 'This will overwrite live data. Type RESTORE to continue: '
    read -r confirmation
    if [ "$confirmation" != "RESTORE" ]; then
        echo "Aborted."
        exit 1
    fi
fi

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR"
exec 9>"$STATE_DIR/onyx.lock"
if ! flock -n 9; then
    echo "ERROR: another deploy, rollback, or backup is running (lock: $STATE_DIR/onyx.lock)." >&2
    exit 1
fi

BACKEND_STOPPED=0
STAGING_VOLUME=""
RESTORE_OK=0
# A per-attempt stamp keeps repeated restores from overwriting the snapshot
# taken by an earlier failed attempt.
RESTORE_STAMP="$(date -u '+%Y%m%dT%H%M%SZ')"
PRE_RESTORE_BACKEND_ARCHIVE="pre-restore-$RESTORE_STAMP.tar.gz"
PRE_RESTORE_BACKEND_SUMS="SHA256SUMS-pre-restore-$RESTORE_STAMP"
PRE_RESTORE_ATLAS_ARCHIVE="atlas-pre-restore-$RESTORE_STAMP.archive.gz"

start_backend() {
    echo "Starting backend..."
    "${COMPOSE[@]}" start backend
    BACKEND_STOPPED=0

    local elapsed=0
    local cid=""
    local status=""
    printf 'Waiting for backend to become healthy'
    while [ "$elapsed" -lt 180 ]; do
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
                    return 1
                    ;;
            esac
        fi
        printf '.'
        sleep 5
        elapsed=$((elapsed + 5))
    done
    printf ' - timed out\n'
    return 1
}

cleanup() {
    local status=$?
    trap - EXIT
    if [ "$BACKEND_STOPPED" -eq 1 ]; then
        echo "Restarting backend after $([ "$RESTORE_OK" -eq 1 ] && echo success || echo failure)..."
        "${COMPOSE[@]}" start backend || true
    fi
    if [ -n "$STAGING_VOLUME" ] && [ "${ONYX_KEEP_RESTORE_VOLUME:-0}" != "1" ]; then
        docker volume rm "$STAGING_VOLUME" >/dev/null 2>&1 || true
    fi
    if [ -n "$STAGING_VOLUME" ] && [ "${ONYX_KEEP_RESTORE_VOLUME:-0}" = "1" ]; then
        echo "Staging volume retained: $STAGING_VOLUME" >&2
    fi
    exit "$status"
}
trap cleanup EXIT

BACKEND_CID="$("${COMPOSE[@]}" ps -q backend 2>/dev/null || true)"
if [ -z "$BACKEND_CID" ]; then
    echo "ERROR: no backend container exists; deploy the stack before restoring." >&2
    exit 1
fi

if [ "$MODE" = "backend" ] || [ "$MODE" = "all" ]; then
    STAGING_VOLUME="onyx-oracle_restore_${STAMP}_${RESTORE_STAMP}"
    docker volume rm "$STAGING_VOLUME" >/dev/null 2>&1 || true
    docker volume create "$STAGING_VOLUME" >/dev/null

    echo "Extracting backend archive into a staging volume..."
    docker run --rm -i \
        -v "$STAGING_VOLUME:/restore" \
        alpine:3.20 \
        tar -xzf - -C /restore < "$BACKEND_ARCHIVE"

    if ! docker run --rm -v "$STAGING_VOLUME:/restore:ro" alpine:3.20 \
        sh -c 'test -n "$(ls -A /restore)"'; then
        echo "ERROR: the backend archive is empty; refusing to replace live data." >&2
        exit 1
    fi
    echo "Staged backend data is non-empty."

    echo "Stopping backend..."
    if [ "$(docker inspect -f '{{.State.Running}}' "$BACKEND_CID" 2>/dev/null || echo false)" = "true" ]; then
        "${COMPOSE[@]}" stop backend
        BACKEND_STOPPED=1
    fi

    echo "Snapshotting the current backend volume..."
    if ! timeout --signal=TERM --kill-after=30s 1800 \
        docker run --rm \
        -v "$VOLUME_NAME:/data:ro" \
        alpine:3.20 \
        tar -czf - -C /data . > "$BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE"; then
        echo "ERROR: pre-restore backend snapshot failed; live data was not changed." >&2
        rm -f "$BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE"
        exit 1
    fi
    (
        cd "$BACKUP_DIR"
        sha256sum "$PRE_RESTORE_BACKEND_ARCHIVE" > "$PRE_RESTORE_BACKEND_SUMS"
    )
    chmod 600 "$BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE" \
        "$BACKUP_DIR/$PRE_RESTORE_BACKEND_SUMS"

    echo "Replacing the live backend volume from the validated staging copy..."
    if ! docker run --rm \
        -v "$VOLUME_NAME:/data" \
        -v "$STAGING_VOLUME:/restore:ro" \
        alpine:3.20 \
        sh -c 'find /data -mindepth 1 -delete && cp -a /restore/. /data/ && chown -R 10001:10001 /data'; then
        echo "ERROR: live volume replacement failed." >&2
        if ! gzip -t "$BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE"; then
            echo "ERROR: the pre-restore snapshot is not readable; backend remains stopped." >&2
            BACKEND_STOPPED=0
            exit 1
        fi
        echo "Recovering the live volume from $PRE_RESTORE_BACKEND_ARCHIVE..." >&2
        if timeout --signal=TERM --kill-after=30s 1800 \
            docker run --rm -i \
            -v "$VOLUME_NAME:/data" \
            alpine:3.20 \
            sh -c 'find /data -mindepth 1 -delete && tar -xzf - -C /data && chown -R 10001:10001 /data' \
            < "$BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE"; then
            echo "Recovered the original backend volume; the requested restore was not applied." >&2
            exit 1
        fi
        echo "ERROR: recovery from the pre-restore snapshot also failed." >&2
        echo "The backend remains stopped to avoid serving partial data." >&2
        BACKEND_STOPPED=0
        exit 1
    fi
fi

if [ "$MODE" = "atlas" ] || [ "$MODE" = "all" ]; then
    if [ "$BACKEND_STOPPED" -eq 0 ]; then
        echo "Stopping backend for Atlas restore..."
        if [ "$(docker inspect -f '{{.State.Running}}' "$BACKEND_CID" 2>/dev/null || echo false)" = "true" ]; then
            "${COMPOSE[@]}" stop backend
            BACKEND_STOPPED=1
        fi
    fi

    echo "Taking a pre-restore Atlas dump..."
    if ! timeout --signal=TERM --kill-after=30s "$BACKUP_TIMEOUT" \
        docker run --rm \
        -e MONGODB_URI \
        "$MONGO_TOOLS_IMAGE" \
        sh -c 'mongodump --uri="$MONGODB_URI" --gzip --quiet --archive' \
        > "$BACKUP_DIR/$PRE_RESTORE_ATLAS_ARCHIVE"; then
        echo "ERROR: pre-restore Atlas dump failed; live data was not changed." >&2
        rm -f "$BACKUP_DIR/$PRE_RESTORE_ATLAS_ARCHIVE"
        exit 1
    fi
    chmod 600 "$BACKUP_DIR/$PRE_RESTORE_ATLAS_ARCHIVE"

    echo "Restoring Atlas database '$DATABASE_NAME'..."
    if ! timeout --signal=TERM --kill-after=30s "$RESTORE_TIMEOUT" \
        docker run --rm -i \
        -e MONGODB_URI \
        -e DATABASE_NAME \
        "$MONGO_TOOLS_IMAGE" \
        sh -c 'mongorestore --uri="$MONGODB_URI" --gzip --archive --nsInclude="${DATABASE_NAME}.*" --drop --stopOnError --quiet' \
        < "$ATLAS_ARCHIVE"; then
        echo "ERROR: mongorestore failed. The pre-restore Atlas dump is $BACKUP_DIR/$PRE_RESTORE_ATLAS_ARCHIVE." >&2
        exit 1
    fi

    if ! collection_count="$(
        docker run --rm \
            -e MONGODB_URI \
            -e DATABASE_NAME \
            "$MONGO_TOOLS_IMAGE" \
            sh -c 'mongosh "$MONGODB_URI" --quiet --eval "db.getSiblingDB(process.env.DATABASE_NAME).getCollectionNames().length"' \
            | tail -n 1 | tr -d '\r'
    )"; then
        echo "ERROR: Atlas restore verification command failed." >&2
        exit 1
    fi
    case "$collection_count" in
        ''|*[!0-9]*|0)
            echo "ERROR: Atlas restore verification failed (collection count: ${collection_count:-unknown})." >&2
            exit 1
            ;;
        *)
            echo "Atlas restore verification: $collection_count collection(s) present."
            ;;
    esac
fi

start_backend
RESTORE_OK=1

echo
echo "Restore complete from $STAMP."
if [ -f "$BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE" ] \
    || [ -f "$BACKUP_DIR/$PRE_RESTORE_ATLAS_ARCHIVE" ]; then
    echo "Pre-restore snapshots from this attempt:"
    [ ! -f "$BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE" ] \
        || echo "  $BACKUP_DIR/$PRE_RESTORE_BACKEND_ARCHIVE"
    [ ! -f "$BACKUP_DIR/$PRE_RESTORE_ATLAS_ARCHIVE" ] \
        || echo "  $BACKUP_DIR/$PRE_RESTORE_ATLAS_ARCHIVE"
fi
echo "Run the smoke test to confirm the application:"
echo "  bash $SCRIPT_DIR/smoke-test.sh"
