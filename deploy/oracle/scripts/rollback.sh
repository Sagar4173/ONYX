#!/usr/bin/env bash
#
# Roll the ONYX Oracle deployment back to a previous commit.
#
# Usage:
#   ./deploy/oracle/scripts/rollback.sh
#   ./deploy/oracle/scripts/rollback.sh <full-commit-sha>
#
# With no argument, the commit recorded by the last successful deploy.sh run is
# used. The repository is left in detached HEAD state; run
# `git checkout master && git pull --ff-only` before the next deploy.
#
# Rollback restores code and images, not MongoDB Atlas data or the
# backend_data volume.
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="$(cd -- "$COMPOSE_DIR/../.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"
COMPOSE_PATH="$COMPOSE_DIR/compose.yaml"
STATE_DIR="$COMPOSE_DIR/.state"

COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" --env-file "$ENV_FILE" -f "$COMPOSE_PATH")

TARGET="${1:-}"
if [ -z "$TARGET" ] && [ -f "$STATE_DIR/previous_commit" ]; then
    TARGET="$(tr -d '\r\n' < "$STATE_DIR/previous_commit")"
fi

if [ -z "$TARGET" ]; then
    echo "ERROR: no rollback target." >&2
    echo "Pass a full commit SHA, or deploy successfully at least once so a previous commit is recorded." >&2
    exit 1
fi

if ! printf '%s' "$TARGET" | grep -Eq '^[0-9a-f]{40}$'; then
    echo "ERROR: '$TARGET' is not a full 40-character commit SHA." >&2
    echo "Resolve it with: git rev-parse <ref>" >&2
    exit 1
fi

if ! git -C "$PROJECT_DIR" cat-file -e "$TARGET^{commit}" 2>/dev/null; then
    echo "ERROR: commit $TARGET is not present in this checkout." >&2
    echo "Fetch the commit first: git fetch origin" >&2
    exit 1
fi

for asset in \
    deploy/oracle/compose.yaml \
    deploy/oracle/nginx/onyx.conf \
    deploy/oracle/scripts/preflight.sh \
    deploy/oracle/scripts/smoke-test.sh; do
    if ! git -C "$PROJECT_DIR" cat-file -e "$TARGET:$asset" 2>/dev/null; then
        echo "ERROR: commit $TARGET does not contain $asset." >&2
        echo "That commit predates the Oracle deployment and cannot be rolled back to with this script." >&2
        exit 1
    fi
done

if [ -n "$(git -C "$PROJECT_DIR" status --porcelain --untracked-files=no)" ]; then
    echo "ERROR: tracked files are modified. Commit or stash them before rolling back." >&2
    git -C "$PROJECT_DIR" status --short --untracked-files=no >&2
    exit 1
fi

ORACLE_STATUS="$(git -C "$PROJECT_DIR" status --porcelain --untracked-files=all \
    -- deploy/oracle backend/scripts ':(glob)backend/**/*.py' frontend/src frontend/public)"
if [ -n "$ORACLE_STATUS" ]; then
    echo "ERROR: deployment assets or build inputs have uncommitted or untracked files." >&2
    printf '%s\n' "$ORACLE_STATUS" >&2
    echo "Commit or remove them before rolling back." >&2
    exit 1
fi

if [ ! -f "$ENV_FILE" ] || [ ! -f "$COMPOSE_DIR/backend.env" ]; then
    echo "ERROR: deploy/oracle/.env and deploy/oracle/backend.env are required." >&2
    exit 1
fi

CURRENT_COMMIT="$(git -C "$PROJECT_DIR" rev-parse HEAD)"
if [ "$CURRENT_COMMIT" = "$TARGET" ]; then
    echo "WARN: HEAD is already at $TARGET; redeploying the same commit."
fi

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR"

exec 9>"$STATE_DIR/onyx.lock"
if ! flock -n 9; then
    echo "ERROR: another deploy, rollback, or backup is running (lock: $STATE_DIR/onyx.lock)." >&2
    exit 1
fi

printf '%s\n' "$TARGET" > "$STATE_DIR/rollback_in_progress"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$STATE_DIR/rollback_started_utc"

on_exit() {
    local status=$?
    if [ "$status" -ne 0 ]; then
        echo
        echo "Rollback failed (exit $status). Containers may be partially updated."
        echo "Repository HEAD is $(git -C "$PROJECT_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)."
        echo "Inspect logs, fix forward, or rerun this script."
    fi
    exit "$status"
}
trap on_exit EXIT

wait_for_service() {
    local service="$1"
    local timeout="${2:-300}"
    local elapsed=0
    local cid=""
    local status=""

    printf 'Waiting for %s to become healthy' "$service"
    while [ "$elapsed" -lt "$timeout" ]; do
        cid="$("${COMPOSE[@]}" ps -q "$service" 2>/dev/null || true)"
        if [ -n "$cid" ]; then
            status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo unknown)"
            if [ "$status" = "healthy" ]; then
                printf ' - healthy\n'
                return 0
            fi
            if [ "$status" = "unhealthy" ] || [ "$status" = "exited" ] || [ "$status" = "dead" ]; then
                printf ' - %s\n' "$status"
                "${COMPOSE[@]}" logs --no-color --tail=100 "$service" || true
                return 1
            fi
        fi
        printf '.'
        sleep 5
        elapsed=$((elapsed + 5))
    done

    printf ' - timed out after %ss\n' "$timeout"
    "${COMPOSE[@]}" logs --no-color --tail=100 "$service" || true
    return 1
}

echo
echo "Rolling back from $CURRENT_COMMIT to $TARGET"
git -C "$PROJECT_DIR" checkout --detach "$TARGET"
echo

# Validate the target checkout, not the checkout we are rolling back from:
# a broken current config must not block a rollback to a known-good commit.
bash "$SCRIPT_DIR/preflight.sh"

echo "Rebuilding images at the rollback commit..."
# Bake the target commit into the image so /health reports the rollback target,
# matching deploy.sh.
export ONYX_GIT_COMMIT="$TARGET"
"${COMPOSE[@]}" build

IMAGE_TAG="$(grep -m1 '^ONYX_IMAGE_TAG=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- | tr -d '\r' || true)"
if [ "${#IMAGE_TAG}" -ge 2 ]; then
    # Compose strips matching quotes from .env values; mirror that here so the
    # nginx validation runs against the same image name Compose built.
    case "$IMAGE_TAG" in
        \"*\"|\'*\') IMAGE_TAG="${IMAGE_TAG:1:${#IMAGE_TAG}-2}" ;;
    esac
fi
IMAGE_TAG="${IMAGE_TAG:-local}"
if ! docker run --rm --add-host backend:127.0.0.1 \
    -v "$COMPOSE_DIR/nginx/onyx.conf:/etc/nginx/conf.d/default.conf:ro" \
    "onyx-frontend:$IMAGE_TAG" nginx -t; then
    echo "ERROR: the rollback frontend image rejected nginx/onyx.conf." >&2
    exit 1
fi

PROFILE_ARGS=()
OLLAMA_CID="$("${COMPOSE[@]}" --profile local-ai ps -q ollama 2>/dev/null || true)"
if [ -n "$OLLAMA_CID" ] \
    && [ "$(docker inspect -f '{{.State.Running}}' "$OLLAMA_CID" 2>/dev/null || echo false)" = "true" ]; then
    PROFILE_ARGS=(--profile local-ai)
    echo "Ollama is running; keeping the local-ai profile active."
fi

"${COMPOSE[@]}" "${PROFILE_ARGS[@]}" up -d --remove-orphans

wait_for_service backend 300
"${COMPOSE[@]}" restart frontend cloudflared
wait_for_service frontend 180

# Internal checks always run. ONYX_SKIP_PUBLIC_SMOKE only skips the public
# Cloudflare section inside smoke-test.sh.
bash "$SCRIPT_DIR/smoke-test.sh"

printf '%s\n' "$TARGET" > "$STATE_DIR/deployed_commit"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$STATE_DIR/deployed_at_utc"
{
    printf 'commit=%s\n' "$TARGET"
    for asset in \
        deploy/oracle/compose.yaml \
        deploy/oracle/nginx/onyx.conf \
        deploy/oracle/backend.env.example \
        deploy/oracle/scripts/preflight.sh \
        deploy/oracle/scripts/deploy.sh \
        deploy/oracle/scripts/rollback.sh \
        deploy/oracle/scripts/smoke-test.sh \
        deploy/oracle/scripts/backup.sh \
        deploy/oracle/scripts/restore.sh \
        deploy/oracle/scripts/create-admin.sh \
        deploy/oracle/scripts/auto-deploy.sh \
        deploy/oracle/scripts/install-autodeploy.sh \
        deploy/oracle/systemd/onyx-autodeploy.service \
        deploy/oracle/systemd/onyx-autodeploy.timer \
        backend/scripts/create_admin.py \
        backend/Dockerfile \
        frontend/Dockerfile; do
        printf '%s  %s\n' \
            "$(git -C "$PROJECT_DIR" hash-object -- "$asset" 2>/dev/null || echo missing)" \
            "$asset"
    done
} > "$STATE_DIR/deployed_assets"
chmod 600 "$STATE_DIR/deployed_assets"

# A manual rollback means the commit we rolled back from must not be
# redeployed by the auto-deploy timer. A newer promoted commit clears this by
# replacing the production branch.
if [ "$CURRENT_COMMIT" != "$TARGET" ] \
    && git -C "$PROJECT_DIR" merge-base --is-ancestor "$TARGET" "$CURRENT_COMMIT" 2>/dev/null; then
    printf '%s\n' "$CURRENT_COMMIT" > "$STATE_DIR/auto_deploy_failed_commit"
fi

rm -f "$STATE_DIR/previous_commit" "$STATE_DIR/rollback_in_progress"

echo
echo "Rollback complete: $TARGET"
echo "The checkout is now detached. Resume normal deploys with:"
echo "  cd $PROJECT_DIR && git checkout master && git pull --ff-only"
