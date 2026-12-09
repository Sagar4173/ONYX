#!/usr/bin/env bash
#
# Build and deploy the ONYX stack on an Oracle Cloud host.
#
# Usage:
#   ./deploy/oracle/scripts/deploy.sh
#   ./deploy/oracle/scripts/deploy.sh --pull
#
# The script deploys the currently checked-out commit. It never runs
# `docker compose down`, so the backend data volume survives redeploys.
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="$(cd -- "$COMPOSE_DIR/../.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"
COMPOSE_PATH="$COMPOSE_DIR/compose.yaml"
STATE_DIR="$COMPOSE_DIR/.state"

PULL=0
case "${1:-}" in
    "")
        ;;
    --pull)
        PULL=1
        ;;
    *)
        echo "Usage: $0 [--pull]" >&2
        exit 1
        ;;
esac

COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" --env-file "$ENV_FILE" -f "$COMPOSE_PATH")

if [ ! -f "$ENV_FILE" ] || [ ! -f "$COMPOSE_DIR/backend.env" ]; then
    echo "ERROR: deploy/oracle/.env and deploy/oracle/backend.env are required." >&2
    echo "Copy the .example files and fill them in before deploying." >&2
    exit 1
fi

if [ -n "$(git -C "$PROJECT_DIR" status --porcelain --untracked-files=no)" ]; then
    echo "ERROR: tracked files are modified. Commit or stash them before deploying." >&2
    git -C "$PROJECT_DIR" status --short --untracked-files=no >&2
    exit 1
fi

# The recorded commit must contain exactly the assets that were built.
# Ignored runtime files (.env, backend.env, backups, .state) are excluded by
# Git, so anything reported here is an uncommitted deployment or build input.
DEPLOY_STATUS="$(git -C "$PROJECT_DIR" status --porcelain --untracked-files=all \
    -- deploy/oracle backend/scripts ':(glob)backend/**/*.py' frontend/src frontend/public)"
if [ -n "$DEPLOY_STATUS" ]; then
    echo "ERROR: deployment assets or build inputs have uncommitted or untracked files." >&2
    printf '%s\n' "$DEPLOY_STATUS" >&2
    echo "Commit the deployment assets before deploying so the recorded commit is reproducible." >&2
    exit 1
fi

if ! git -C "$PROJECT_DIR" symbolic-ref -q --short HEAD >/dev/null; then
    echo "ERROR: the checkout is in detached HEAD state." >&2
    echo "Run 'git checkout master && git pull --ff-only' before deploying." >&2
    exit 1
fi

if [ "$PULL" -eq 1 ]; then
    PULL_BEFORE="$(git -C "$PROJECT_DIR" rev-parse HEAD)"
    git -C "$PROJECT_DIR" pull --ff-only
    PULL_AFTER="$(git -C "$PROJECT_DIR" rev-parse HEAD)"
    if [ "$PULL_BEFORE" != "$PULL_AFTER" ] \
        && ! git -C "$PROJECT_DIR" diff --quiet "$PULL_BEFORE" "$PULL_AFTER" -- deploy/oracle \
        && [ "${ONYX_DEPLOY_REEXEC:-0}" != "1" ]; then
        echo "Deployment assets changed during the pull; restarting the updated script."
        ONYX_DEPLOY_REEXEC=1 exec bash "$SCRIPT_DIR/deploy.sh"
    fi
fi

bash "$SCRIPT_DIR/preflight.sh"

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR"

# Serialize deploy, rollback, and backup. A cron backup must not stop the
# backend while a deploy is recreating it.
exec 9>"$STATE_DIR/onyx.lock"
if ! flock -n 9; then
    echo "ERROR: another deploy, rollback, or backup is running (lock: $STATE_DIR/onyx.lock)." >&2
    # Exit 75 lets auto-deploy.sh distinguish a busy lock (retry later) from a
    # real deployment failure (record the commit as failed).
    exit 75
fi

CURRENT_COMMIT="$(git -C "$PROJECT_DIR" rev-parse HEAD)"
PREVIOUS_COMMIT=""
ROLLBACK_ON_FAILURE=0
if [ -f "$STATE_DIR/deployed_commit" ]; then
    PREVIOUS_COMMIT="$(tr -d '\r\n' < "$STATE_DIR/deployed_commit")"
    # Keep the older rollback target when redeploying the same commit instead
    # of recording a no-op rollback.
    if [ "$PREVIOUS_COMMIT" != "$CURRENT_COMMIT" ]; then
        printf '%s\n' "$PREVIOUS_COMMIT" > "$STATE_DIR/previous_commit"
    fi
fi

printf '%s\n' "$CURRENT_COMMIT" > "$STATE_DIR/deploy_in_progress"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$STATE_DIR/deploy_started_utc"

on_exit() {
    local status=$?
    if [ "$status" -ne 0 ]; then
        echo
        echo "Deployment failed (exit $status)."
        if [ "$ROLLBACK_ON_FAILURE" -eq 1 ] && [ -n "$PREVIOUS_COMMIT" ] \
            && [ "${ONYX_AUTO_ROLLBACK:-1}" = "1" ]; then
            echo "Attempting automatic rollback to $PREVIOUS_COMMIT..."
            # Release the deploy lock so rollback.sh can acquire it.
            exec 9>&- 2>/dev/null || true
            if ONYX_AUTO_ROLLBACK=0 bash "$SCRIPT_DIR/rollback.sh" "$PREVIOUS_COMMIT"; then
                echo "Automatic rollback to $PREVIOUS_COMMIT succeeded."
                echo "The checkout is detached at the rollback commit; resume with:"
                echo "  cd $PROJECT_DIR && git checkout master && git pull --ff-only"
            else
                echo "Automatic rollback failed. Inspect logs and roll back manually."
            fi
        elif [ -n "$PREVIOUS_COMMIT" ]; then
            echo "Containers may be partially updated."
            echo "Previous deployment: $PREVIOUS_COMMIT"
            echo "Roll back with: bash $SCRIPT_DIR/rollback.sh"
        else
            echo "Containers may be partially updated."
            echo "This is the first deployment, so there is no rollback target yet."
            echo "Fix the failure and rerun this script."
        fi
        if [ -f "$STATE_DIR/deploy_in_progress" ]; then
            echo "The deploy marker is $STATE_DIR/deploy_in_progress."
        fi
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
echo "Deploying commit $CURRENT_COMMIT"
if [ -n "$PREVIOUS_COMMIT" ]; then
    echo "Previous successful commit: $PREVIOUS_COMMIT"
fi
echo

echo "Building images (ARM64 builds can take several minutes on A1.Flex)..."
# Baked into the backend image so /health reports the commit that is live.
export ONYX_GIT_COMMIT="$CURRENT_COMMIT"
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
    echo "ERROR: the built frontend image rejected nginx/onyx.conf." >&2
    exit 1
fi

# `--remove-orphans` must not delete a running Ollama container just because
# the optional profile was not passed on this invocation.
PROFILE_ARGS=()
OLLAMA_CID="$("${COMPOSE[@]}" --profile local-ai ps -q ollama 2>/dev/null || true)"
if [ -n "$OLLAMA_CID" ] \
    && [ "$(docker inspect -f '{{.State.Running}}' "$OLLAMA_CID" 2>/dev/null || echo false)" = "true" ]; then
    PROFILE_ARGS=(--profile local-ai)
    echo "Ollama is running; keeping the local-ai profile active."
fi

echo
echo "Starting services..."
ROLLBACK_ON_FAILURE=1
"${COMPOSE[@]}" "${PROFILE_ARGS[@]}" up -d --remove-orphans

wait_for_service backend 300

# Restart the two services that resolve Docker DNS names. If the backend was
# recreated with a new address, nginx and cloudflared must re-resolve it.
echo "Refreshing frontend and tunnel connections..."
"${COMPOSE[@]}" restart frontend cloudflared
wait_for_service frontend 180

echo
# Internal checks always run. ONYX_SKIP_PUBLIC_SMOKE only skips the public
# Cloudflare section inside smoke-test.sh.
bash "$SCRIPT_DIR/smoke-test.sh"

printf '%s\n' "$CURRENT_COMMIT" > "$STATE_DIR/deployed_commit"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$STATE_DIR/deployed_at_utc"
{
    printf 'commit=%s\n' "$CURRENT_COMMIT"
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
rm -f "$STATE_DIR/deploy_in_progress"

echo
echo "Deployment complete: $CURRENT_COMMIT"
echo "Status:  ${COMPOSE[*]} ps"
echo "Logs:    ${COMPOSE[*]} logs -f backend"
