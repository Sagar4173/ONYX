#!/usr/bin/env bash
#
# Print what is live right now: host checkout, auto-deploy decision, and the
# commit the running backend reports. Answers "did my push reach production?"
#
# Usage:
#   deploy-status.sh
#   deploy-status.sh https://onyx.ajuna.website
#
# Exit codes:
#   0  the public backend reports the commit recorded as deployed
#   1  the live commit differs from the recorded one, or status is unknown
#
set -uo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="${ONYX_AUTODEPLOY_PROJECT_DIR:-$(cd -- "$COMPOSE_DIR/../.." && pwd)}"
STATE_DIR="${ONYX_AUTODEPLOY_STATE_DIR:-$COMPOSE_DIR/.state}"
DOMAIN="${1:-}"

short() {
    printf '%s' "${1:0:7}"
}

read_state() {
    local file="$STATE_DIR/$1"
    if [ -f "$file" ]; then
        tr -d '\r\n' < "$file"
    fi
}

echo "ONYX deployment status"
echo "======================"
echo

head_commit="$(git -C "$PROJECT_DIR" rev-parse HEAD 2>/dev/null || true)"
branch="$(git -C "$PROJECT_DIR" symbolic-ref -q --short HEAD 2>/dev/null || echo 'detached HEAD')"
echo "Checkout"
echo "  path     : $PROJECT_DIR"
echo "  branch   : $branch"
echo "  HEAD     : $(short "$head_commit") ${head_commit}"
echo

deployed="$(read_state deployed_commit)"
previous="$(read_state previous_commit)"
started="$(read_state deploy_started_utc)"
in_progress="$(read_state deploy_in_progress)"

echo "Auto-deploy"
if [ -f "$STATE_DIR/auto_deploy_status" ]; then
    sed 's/^/  /' "$STATE_DIR/auto_deploy_status"
else
    echo "  no status file yet (the timer has not run)"
fi
if [ -n "$in_progress" ]; then
    echo "  in progress since : $started"
fi
if [ -n "$previous" ]; then
    echo "  rollback target   : $(short "$previous")"
fi
if [ -f "$STATE_DIR/auto_deploy_failed_commit" ]; then
    echo "  failed marker     : $(short "$(read_state auto_deploy_failed_commit)") (retry with auto-deploy.sh --clear-failure)"
fi
echo

if [ -z "$DOMAIN" ]; then
    echo "Live check skipped. Pass the public URL to compare it, e.g."
    echo "  $0 https://onyx.ajuna.website"
    exit 0
fi

live_json="$(curl -fsS --max-time 20 "${DOMAIN%/}/health" 2>/dev/null || true)"
if [ -z "$live_json" ]; then
    echo "Live check"
    echo "  ${DOMAIN%/}/health is unreachable"
    exit 1
fi

live_commit=""
live_status=""
if command -v python3 >/dev/null 2>&1; then
    live_commit="$(printf '%s' "$live_json" \
        | python3 -c 'import json, sys; print(json.load(sys.stdin).get("commit", ""))' 2>/dev/null || true)"
    live_status="$(printf '%s' "$live_json" \
        | python3 -c 'import json, sys; print(json.load(sys.stdin).get("status", ""))' 2>/dev/null || true)"
fi

# Fallback for hosts without python3: take the first matching field, because a
# greedy match would pick up nested objects such as shared_state.status.
if [ -z "$live_commit" ]; then
    live_commit="$(printf '%s' "$live_json" \
        | tr -d '\n' \
        | grep -o '"commit"[[:space:]]*:[[:space:]]*"[^"]*"' \
        | head -n 1 \
        | sed 's/.*"\([^"]*\)"$/\1/')"
fi
if [ -z "$live_status" ]; then
    live_status="$(printf '%s' "$live_json" \
        | tr -d '\n' \
        | grep -o '"status"[[:space:]]*:[[:space:]]*"[^"]*"' \
        | head -n 1 \
        | sed 's/.*"\([^"]*\)"$/\1/')"
fi

echo "Live"
echo "  health   : ${live_status:-unknown}"
echo "  commit   : $(short "$live_commit") ${live_commit}"
echo

if [ -z "$deployed" ]; then
    echo "Result: no recorded deployment to compare against."
    exit 1
fi

if [ "$live_commit" = "$deployed" ]; then
    echo "Result: live commit matches the recorded deployment."
    exit 0
fi

echo "Result: MISMATCH - recorded $(short "$deployed"), live $(short "$live_commit")."
echo "        If a deploy just started, rerun in a minute. Otherwise check"
echo "        the deploy log: deploy/oracle/.state/ and 'docker compose logs backend'."
exit 1
