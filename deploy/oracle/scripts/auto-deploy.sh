#!/usr/bin/env bash
#
# Deploy the latest commit that CI promoted to the production branch.
#
# The onyx-autodeploy.timer runs this script once a minute. Only the
# promote-production CI job writes the production branch, and it does so only
# after every CI job has passed, so a failing commit never reaches this script.
#
# Safety rules:
#   - never deploy a commit that is not on origin/master
#   - never deploy an older commit than the one already deployed
#   - never retry a commit that already failed (until --clear-failure)
#   - leave the last healthy containers running when a deploy fails
#
# Usage:
#   auto-deploy.sh
#   auto-deploy.sh --check
#   auto-deploy.sh --status
#   auto-deploy.sh --clear-failure
#
# Environment overrides (used by the tests and for non-standard installs):
#   ONYX_AUTODEPLOY_PROJECT_DIR    repository root
#   ONYX_AUTODEPLOY_STATE_DIR      runtime state directory
#   ONYX_AUTODEPLOY_REMOTE         git remote (default: origin)
#   ONYX_AUTODEPLOY_BRANCH         promoted branch (default: production)
#   ONYX_AUTODEPLOY_DEPLOY_SCRIPT  deploy script (default: ./deploy.sh)
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="${ONYX_AUTODEPLOY_PROJECT_DIR:-$(cd -- "$COMPOSE_DIR/../.." && pwd)}"
STATE_DIR="${ONYX_AUTODEPLOY_STATE_DIR:-$COMPOSE_DIR/.state}"
REMOTE="${ONYX_AUTODEPLOY_REMOTE:-origin}"
BRANCH="${ONYX_AUTODEPLOY_BRANCH:-production}"
DEPLOY_SCRIPT="${ONYX_AUTODEPLOY_DEPLOY_SCRIPT:-$SCRIPT_DIR/deploy.sh}"

LOCK_FILE="$STATE_DIR/onyx.lock"
STATUS_FILE="$STATE_DIR/auto_deploy_status"
FAILED_FILE="$STATE_DIR/auto_deploy_failed_commit"
DEPLOYED_FILE="$STATE_DIR/deployed_commit"

log() {
    printf '%s auto-deploy: %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"
}

read_file() {
    if [ -f "$1" ]; then
        tr -d '\r\n' < "$1"
    fi
}

write_status() {
    local state="$1"
    local target="${2:-}"
    local reason="${3:-}"
    local deployed=""
    local tmp=""

    deployed="$(read_file "$DEPLOYED_FILE")"
    mkdir -p "$STATE_DIR"
    tmp="$STATUS_FILE.tmp.$$"
    {
        printf 'state=%s\n' "$state"
        printf 'target=%s\n' "$target"
        printf 'deployed=%s\n' "$deployed"
        printf 'updated_at=%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
        printf 'reason=%s\n' "$reason"
    } > "$tmp"
    mv -f "$tmp" "$STATUS_FILE"
}

usage() {
    cat >&2 <<EOF
Usage: $0 [--check|--status|--clear-failure]

  (no argument)     Deploy the latest promoted commit, if one is pending.
  --check           Report the pending decision without deploying.
  --status          Print the last auto-deploy status file.
  --clear-failure   Allow a previously failed commit to be retried.
EOF
}

MODE="deploy"
case "${1:-}" in
    "")
        ;;
    --check)
        MODE="check"
        ;;
    --status)
        MODE="status"
        ;;
    --clear-failure)
        MODE="clear-failure"
        ;;
    *)
        usage
        exit 1
        ;;
esac

if [ "$MODE" = "status" ]; then
    if [ -f "$STATUS_FILE" ]; then
        cat "$STATUS_FILE"
    else
        echo "state=unknown"
    fi
    exit 0
fi

if [ "$MODE" = "clear-failure" ]; then
    rm -f "$FAILED_FILE"
    log "cleared the failed-commit marker"
    exit 0
fi

if ! git -C "$PROJECT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    log "not a git checkout: $PROJECT_DIR"
    write_status "error" "" "not-a-git-checkout"
    exit 1
fi

DIRTY="$(git -C "$PROJECT_DIR" status --porcelain --untracked-files=no)"
if [ -n "$DIRTY" ]; then
    log "tracked files are modified; refusing to deploy"
    printf '%s\n' "$DIRTY" >&2
    write_status "blocked" "" "dirty-worktree"
    exit 1
fi

if ! git -C "$PROJECT_DIR" fetch --quiet --prune "$REMOTE"; then
    log "git fetch $REMOTE failed"
    write_status "error" "" "fetch-failed"
    exit 1
fi

TARGET_REF="refs/remotes/$REMOTE/$BRANCH"
if ! git -C "$PROJECT_DIR" show-ref --verify --quiet "$TARGET_REF"; then
    log "no $REMOTE/$BRANCH branch; nothing has been promoted"
    write_status "idle" "" "no-promoted-branch"
    exit 0
fi

TARGET="$(git -C "$PROJECT_DIR" rev-parse "$TARGET_REF")"

MASTER_REF="refs/remotes/$REMOTE/master"
if git -C "$PROJECT_DIR" show-ref --verify --quiet "$MASTER_REF"; then
    if ! git -C "$PROJECT_DIR" merge-base --is-ancestor "$TARGET" "$MASTER_REF"; then
        log "promoted commit $TARGET is not on $REMOTE/master; refusing to deploy"
        write_status "blocked" "$TARGET" "not-on-master"
        exit 1
    fi
fi

DEPLOYED="$(read_file "$DEPLOYED_FILE")"
FAILED="$(read_file "$FAILED_FILE")"

if [ -n "$DEPLOYED" ] && git -C "$PROJECT_DIR" cat-file -e "$DEPLOYED^{commit}" 2>/dev/null; then
    if ! git -C "$PROJECT_DIR" merge-base --is-ancestor "$DEPLOYED" "$TARGET"; then
        log "promoted commit $TARGET is not a forward update from deployed $DEPLOYED; refusing"
        write_status "blocked" "$TARGET" "not-a-forward-update"
        exit 1
    fi
fi

if [ -n "$DEPLOYED" ] && [ "$DEPLOYED" = "$TARGET" ]; then
    rm -f "$FAILED_FILE"
    log "already deployed $TARGET"
    write_status "current" "$TARGET" "already-deployed"
    exit 0
fi

if [ -n "$FAILED" ] && [ "$FAILED" = "$TARGET" ]; then
    log "commit $TARGET previously failed; waiting for a newer promotion"
    log "retry it with: $0 --clear-failure"
    write_status "skipped" "$TARGET" "previously-failed"
    exit 0
fi

CURRENT_HEAD="$(git -C "$PROJECT_DIR" rev-parse HEAD)"

if [ "$MODE" = "check" ]; then
    if [ "$CURRENT_HEAD" = "$TARGET" ]; then
        echo "state=current target=$TARGET"
    else
        echo "state=pending target=$TARGET head=$CURRENT_HEAD"
    fi
    exit 0
fi

if git -C "$PROJECT_DIR" show-ref --verify --quiet "refs/heads/$BRANCH"; then
    if ! git -C "$PROJECT_DIR" checkout --quiet "$BRANCH"; then
        log "could not check out local $BRANCH"
        write_status "blocked" "$TARGET" "checkout-failed"
        exit 1
    fi
else
    if ! git -C "$PROJECT_DIR" checkout --quiet -b "$BRANCH" --track "$REMOTE/$BRANCH"; then
        log "could not create local $BRANCH from $REMOTE/$BRANCH"
        write_status "blocked" "$TARGET" "checkout-failed"
        exit 1
    fi
fi

if ! git -C "$PROJECT_DIR" merge --ff-only --quiet "$TARGET_REF"; then
    log "local $BRANCH cannot be fast-forwarded to $TARGET"
    write_status "blocked" "$TARGET" "checkout-not-fast-forward"
    exit 1
fi

HEAD_AFTER="$(git -C "$PROJECT_DIR" rev-parse HEAD)"
if [ "$HEAD_AFTER" != "$TARGET" ]; then
    log "checkout is at $HEAD_AFTER instead of $TARGET"
    write_status "blocked" "$TARGET" "checkout-mismatch"
    exit 1
fi

# deploy.sh takes the same lock. Check it early enough to avoid reporting a
# manual deploy as a failed commit, and deploy.sh returns 75 if it loses this
# race.
mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR" 2>/dev/null || true
exec 8>>"$LOCK_FILE"
if ! flock -n 8; then
    exec 8>&-
    log "another deploy, rollback, or backup is running; will retry"
    write_status "busy" "$TARGET" "lock-held"
    exit 0
fi
exec 8>&-

DEPLOY_STARTED=0

on_exit() {
    local rc=$?
    if [ "$DEPLOY_STARTED" -eq 1 ]; then
        if [ "$rc" -eq 0 ]; then
            rm -f "$FAILED_FILE"
            write_status "deployed" "$TARGET" "success"
            log "deployed $TARGET"
        elif [ "$rc" -eq 75 ]; then
            write_status "busy" "$TARGET" "lock-held-by-another-process"
            log "another process holds the deploy lock; will retry"
            rc=0
        else
            printf '%s\n' "$TARGET" > "$FAILED_FILE"
            write_status "failed" "$TARGET" "deploy-exit-$rc"
            log "deploy failed (exit $rc); recorded $TARGET as failed"
        fi
    fi
    exit "$rc"
}
trap on_exit EXIT

DEPLOY_STARTED=1
write_status "deploying" "$TARGET" "deploy-started"
log "deploying $TARGET"
bash "$DEPLOY_SCRIPT"
